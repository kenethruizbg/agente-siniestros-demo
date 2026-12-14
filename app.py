"""Servidor de la demo: chat a la izquierda, lo que ve el modelo a la derecha, métricas aparte.

    uv run uvicorn app:app --port 8000
"""

import json
from pathlib import Path

import anthropic

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from agente.nucleo import MODELO, Agente, Conversacion

RAIZ = Path(__file__).resolve().parent
app = FastAPI(title="Agente de siniestros")
conversaciones: dict[str, Conversacion] = {}
_agente: Agente | None = None


def agente() -> Agente:
    global _agente
    if _agente is None:
        _agente = Agente()
    return _agente


class Entrada(BaseModel):
    conversacion: str | None = None
    mensaje: str


def _vista_modelo(conv: Conversacion) -> list[dict]:
    """Lo que el modelo ha visto realmente: texto enmascarado, sin datos personales."""
    salida = []
    for m in conv.mensajes:
        c = m["content"]
        if isinstance(c, str):
            salida.append({"rol": m["role"], "texto": c})
            continue
        for b in c:
            tipo = b.get("type") if isinstance(b, dict) else getattr(b, "type", None)
            if tipo == "text" and getattr(b, "text", "").strip():
                salida.append({"rol": m["role"], "texto": b.text})
            elif tipo == "tool_use":
                salida.append({"rol": "herramienta", "texto": f"{b.name}({json.dumps(b.input, ensure_ascii=False)})"})
            elif tipo == "tool_result":
                salida.append({"rol": "resultado", "texto": b["content"]})
    return salida


@app.post("/api/chat")
def chat(e: Entrada) -> dict:
    conv = conversaciones.get(e.conversacion or "") or Conversacion()
    conversaciones[conv.id] = conv
    try:
        r = agente().turno(conv, e.mensaje)
    except anthropic.AuthenticationError as err:
        raise HTTPException(502, "La clave de Claude no es válida.") from err
    except anthropic.APIConnectionError as err:
        raise HTTPException(502, "No hay conexión con Claude.") from err
    except anthropic.APIStatusError as err:
        raise HTTPException(502, f"Claude devolvió un error {err.status_code}.") from err
    except TypeError as err:
        if "authentication" in str(err):
            raise HTTPException(
                503, "Faltan credenciales de Claude: ejecuta `ant auth login` o define ANTHROPIC_API_KEY."
            ) from err
        raise
    return {
        "conversacion": conv.id,
        "texto": r.texto,
        "intencion": r.intencion,
        "especialista": r.especialista,
        "traspasada": r.traspasada,
        "traspaso": conv.traspaso,
        "vista_modelo": _vista_modelo(conv),
        "eventos": [{"tipo": ev.tipo, **ev.detalle} for ev in conv.eventos],
        "fugas_pii": conv.fugas_pii,
        "tokens": conv.tokens_entrada + conv.tokens_salida,
    }


@app.get("/api/metricas")
def metricas() -> dict:
    f = RAIZ / "resultados" / "metricas.json"
    if not f.exists():
        return {"pendiente": True, "modelo": MODELO}
    return json.loads(f.read_text())


@app.get("/")
def inicio() -> FileResponse:
    return FileResponse(RAIZ / "static" / "index.html")

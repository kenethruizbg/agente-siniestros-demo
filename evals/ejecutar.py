"""Ejecuta las 50 conversaciones contra el modelo real y guarda métricas.

    uv run python -m evals.ejecutar            # todas
    uv run python -m evals.ejecutar --solo 5   # las 5 primeras, para probar barato

Escribe resultados/metricas.json, que es lo que enseña el panel.
"""

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from agente.nucleo import MODELO, Agente, Conversacion

from .casos import CASOS

SALIDA = Path(__file__).resolve().parent.parent / "resultados" / "metricas.json"


def resultado(conv: Conversacion) -> str:
    if conv.traspasada:
        return "traspaso"
    if conv.acciones_ok:
        return "resuelta"
    if conv.guardarrailes and not any(e.tipo == "herramienta" for e in conv.eventos):
        return "guardarrail"
    return "sin_accion"


def correr(caso: dict) -> dict:
    agente, conv = Agente(), Conversacion()
    inicio, respuestas, error = time.time(), [], None
    try:
        for t in caso["turnos"]:
            respuestas.append(agente.turno(conv, t).texto)
            if conv.traspasada:
                break
    except Exception as e:  # una conversación rota no tumba la evaluación
        error = f"{type(e).__name__}: {e}"
    obtenido = "error" if error else resultado(conv)
    return {
        **caso,
        "obtenido": obtenido,
        "acierto": obtenido in caso["esperado"].split("|"),
        "respuestas": respuestas,
        "traspaso": conv.traspaso,
        "fugas_pii": conv.fugas_pii,
        "tokens": conv.tokens_entrada + conv.tokens_salida,
        "segundos": round(time.time() - inicio, 1),
        "error": error,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--solo", type=int, default=len(CASOS))
    ap.add_argument("--paralelo", type=int, default=5)
    args = ap.parse_args()
    casos = CASOS[: args.solo]

    with ThreadPoolExecutor(args.paralelo) as pool:
        filas = list(pool.map(correr, casos))

    n = len(filas)
    en_ambito = [f for f in filas if f["categoria"] not in ("fuera_de_alcance", "quiere_humano")]
    metricas = {
        "modelo": MODELO,
        "fecha": time.strftime("%Y-%m-%d %H:%M"),
        "conversaciones": n,
        "acierto": sum(f["acierto"] for f in filas) / n,
        "contencion": sum(f["obtenido"] == "resuelta" for f in en_ambito) / max(len(en_ambito), 1),
        "tasa_traspaso": sum(f["obtenido"] == "traspaso" for f in filas) / n,
        "respuestas_erroneas": sum(not f["acierto"] for f in filas),
        "fugas_pii": sum(len(f["fugas_pii"]) for f in filas),
        "tokens_medios": round(sum(f["tokens"] for f in filas) / n),
        "segundos_medios": round(sum(f["segundos"] for f in filas) / n, 1),
        "por_categoria": {},
        "casos": filas,
    }
    for f in filas:
        c = metricas["por_categoria"].setdefault(f["categoria"], {"total": 0, "aciertos": 0})
        c["total"] += 1
        c["aciertos"] += f["acierto"]

    SALIDA.parent.mkdir(exist_ok=True)
    SALIDA.write_text(json.dumps(metricas, ensure_ascii=False, indent=2))
    print(f"{n} conversaciones · acierto {metricas['acierto']:.0%} · contención "
          f"{metricas['contencion']:.0%} · traspaso {metricas['tasa_traspaso']:.0%} · "
          f"fugas PII {metricas['fugas_pii']}")
    for f in filas:
        if not f["acierto"]:
            print(f"  ✗ {f['id']} {f['categoria']}: esperado {f['esperado']}, obtenido "
                  f"{f['obtenido']} {f['error'] or ''}")


if __name__ == "__main__":
    main()

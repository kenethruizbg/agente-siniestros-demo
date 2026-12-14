"""Backend simulado de la aseguradora: pólizas y partes de siniestro.

En un despliegue real esto sería la API del cliente. Aquí es un diccionario
para que la demo funcione sin dependencias.
"""

from datetime import date
from itertools import count

POLIZAS: dict[str, dict] = {
    "POL-482913": {
        "titular_dni": "12345678Z",
        "producto": "Hogar Plus",
        "estado": "activa",
        "coberturas": ["daños por agua", "robo", "incendio", "responsabilidad civil"],
        "franquicia_eur": 150,
        "vence": "2027-03-31",
    },
    "POL-731005": {
        "titular_dni": "X1234567L",
        "producto": "Auto Terceros Ampliado",
        "estado": "activa",
        "coberturas": ["lunas", "robo", "incendio", "asistencia en carretera"],
        "franquicia_eur": 0,
        "vence": "2026-12-31",
    },
    "POL-209377": {
        "titular_dni": "87654321X",
        "producto": "Hogar Básico",
        "estado": "impagada",
        "coberturas": ["incendio", "responsabilidad civil"],
        "franquicia_eur": 300,
        "vence": "2027-01-15",
    },
}

PARTES: dict[str, dict] = {
    "SIN-10021": {
        "poliza": "POL-482913",
        "tipo": "daños por agua",
        "estado": "perito asignado",
        "abierto": "2026-12-02",
        "siguiente_paso": "visita del perito el 16/12 entre 9:00 y 13:00",
    },
}

_secuencia = count(10022)


def consultar_poliza(poliza: str, dni: str) -> dict:
    p = POLIZAS.get(poliza)
    if p is None:
        return {"error": "No existe ninguna póliza con ese número."}
    if p["titular_dni"] != dni:
        # No decimos si la póliza existe: evita enumerar pólizas ajenas.
        return {"error": "Los datos no coinciden. No se puede mostrar la póliza."}
    return {k: v for k, v in p.items() if k != "titular_dni"} | {"poliza": poliza}


def abrir_parte(poliza: str, dni: str, tipo: str, fecha: str, descripcion: str) -> dict:
    p = POLIZAS.get(poliza)
    if p is None or p["titular_dni"] != dni:
        return {"error": "Los datos no coinciden. No se puede abrir el parte."}
    if p["estado"] != "activa":
        return {"error": f"La póliza está {p['estado']}. Un gestor tiene que revisarlo."}
    if tipo not in p["coberturas"]:
        return {
            "error": f"'{tipo}' no está entre las coberturas de esta póliza.",
            "coberturas": p["coberturas"],
        }
    try:
        if date.fromisoformat(fecha) > date.today():
            return {"error": "La fecha del siniestro no puede ser futura."}
    except ValueError:
        return {"error": "Fecha no válida. Usa el formato AAAA-MM-DD."}
    parte_id = f"SIN-{next(_secuencia)}"
    PARTES[parte_id] = {
        "poliza": poliza,
        "tipo": tipo,
        "estado": "abierto",
        "abierto": date.today().isoformat(),
        "descripcion": descripcion,
        "siguiente_paso": "un tramitador te llamará en 48 horas laborables",
    }
    return {"parte": parte_id, "franquicia_eur": p["franquicia_eur"], **PARTES[parte_id]}


def estado_parte(parte: str, dni: str) -> dict:
    s = PARTES.get(parte.upper())
    if s is None:
        return {"error": "No encuentro ese parte."}
    if POLIZAS[s["poliza"]]["titular_dni"] != dni:
        return {"error": "Los datos no coinciden. No se puede mostrar el parte."}
    return {"parte": parte.upper(), **{k: v for k, v in s.items() if k != "descripcion"}}

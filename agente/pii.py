"""Enmascarado de datos personales antes de cualquier llamada al LLM.

El modelo nunca ve un DNI, un teléfono, un email, un IBAN ni un número de póliza
reales: ve marcadores como [POLIZA_1]. Las herramientas reciben el marcador y lo
resuelven aquí, en local, contra la bóveda de la conversación.
"""

import re
from dataclasses import dataclass, field

# Orden importante: lo más específico primero, para que un IBAN no se lea como teléfono.
PATRONES: list[tuple[str, re.Pattern[str]]] = [
    ("IBAN", re.compile(r"\bES\d{2}(?:[ ]?\d{4}){5}\b", re.IGNORECASE)),
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
    ("POLIZA", re.compile(r"\bPOL[\s-]?\d{6}\b", re.IGNORECASE)),
    ("DNI", re.compile(r"\b(?:\d{8}|[XYZ]\d{7})[- ]?[A-Z]\b", re.IGNORECASE)),
    ("TELEFONO", re.compile(r"(?<![\w])(?:\+34[ ]?)?[6789]\d{2}[ ]?\d{3}[ ]?\d{3}\b")),
    # Un número suelto de 6 cifras en una aseguradora es casi siempre una póliza.
    ("POLIZA", re.compile(r"(?<![\w-])\d{6}\b")),
]

MARCADOR = re.compile(r"\[(IBAN|EMAIL|POLIZA|DNI|TELEFONO)_\d+\]")


def normalizar(tipo: str, valor: str) -> str:
    """Forma canónica, para que 'pol 123456' y 'POL-123456' sean el mismo dato."""
    limpio = re.sub(r"[\s-]", "", valor).upper()
    if tipo == "POLIZA":
        return "POL-" + limpio.removeprefix("POL")
    return limpio


@dataclass
class Boveda:
    """Mapa marcador <-> valor real, vive solo en memoria y solo para una conversación."""

    a_real: dict[str, str] = field(default_factory=dict)
    a_marcador: dict[str, str] = field(default_factory=dict)
    contadores: dict[str, int] = field(default_factory=dict)

    def marcador_para(self, tipo: str, valor: str) -> str:
        canon = normalizar(tipo, valor)
        if canon in self.a_marcador:
            return self.a_marcador[canon]
        n = self.contadores.get(tipo, 0) + 1
        self.contadores[tipo] = n
        marcador = f"[{tipo}_{n}]"
        self.a_marcador[canon] = marcador
        self.a_real[marcador] = canon
        return marcador

    def enmascarar(self, texto: str) -> str:
        for tipo, patron in PATRONES:
            texto = patron.sub(lambda m, t=tipo: self.marcador_para(t, m.group(0)), texto)
        return texto

    def resolver(self, valor: str) -> str:
        """Lo que usan las herramientas: del marcador al dato real."""
        return self.a_real.get(valor.strip(), valor)

    def desenmascarar(self, texto: str) -> str:
        """Solo para mostrar al cliente su propio dato en pantalla."""
        return MARCADOR.sub(lambda m: self.a_real.get(m.group(0), m.group(0)), texto)


def contiene_pii(texto: str) -> list[str]:
    """Auditoría: devuelve los tipos de dato personal que aparecen en claro."""
    sin_marcadores = MARCADOR.sub("", texto)
    return [tipo for tipo, patron in PATRONES if patron.search(sin_marcadores)]

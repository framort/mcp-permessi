"""Una chiave per persona.

Qui si conservano solo le impronte (SHA-256) delle chiavi, mai le chiavi.
Le chiavi dell'esempio sono finte e scritte nel README apposta per provarlo:
in un caso vero si generano a caso e si consegnano una per una.
"""

import hashlib

from .politica import Persona


def impronta(chiave: str) -> str:
    return hashlib.sha256(chiave.encode("utf-8")).hexdigest()


PERSONE = {
    impronta("chiave-finta-anna"): Persona("anna", "lettura"),
    impronta("chiave-finta-bruno"): Persona("bruno", "addetto"),
    impronta("chiave-finta-carla"): Persona("carla", "responsabile"),
}


def riconosci(chiave: str | None) -> Persona | None:
    return PERSONE.get(impronta(chiave)) if chiave else None

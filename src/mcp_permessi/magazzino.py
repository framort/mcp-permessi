"""Un magazzino inventato, tenuto in memoria, e le anteprime in attesa di conferma."""

import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass

from .politica import SISTEMI

# Quanto resta valida un'anteprima (valore di esempio).
VALIDITA = 120.0

ARTICOLI = {
    "ART-001": ("Viti 4x40, scatola", 48),
    "ART-002": ("Guanti da lavoro, paio", 12),
    "ART-003": ("Nastro da imballo, rotolo", 130),
    "ART-004": ("Cacciavite a croce", 7),
}


@dataclass(frozen=True)
class Anteprima:
    persona: str
    sistema: str
    codice: str
    prima: int
    dopo: int
    motivo: str
    scadenza: float

    def riepilogo(self) -> str:
        return f"{self.codice} in {self.sistema}: giacenza da {self.prima} a {self.dopo} ({self.motivo})"


class Magazzino:
    def __init__(self, orologio: Callable[[], float] = time.monotonic) -> None:
        self.orologio = orologio
        self.giacenze = {s: {c: q for c, (_, q) in ARTICOLI.items()} for s in SISTEMI}
        self._in_attesa: dict[str, Anteprima] = {}

    def articolo(self, sistema: str, codice: str) -> dict:
        if codice not in ARTICOLI:
            raise LookupError("Articolo inesistente.")
        return {"codice": codice, "descrizione": ARTICOLI[codice][0], "giacenza": self.giacenze[sistema][codice]}

    def cerca(self, sistema: str, testo: str) -> list[dict]:
        cercato = testo.casefold()
        return [
            self.articolo(sistema, codice)
            for codice, (descrizione, _) in ARTICOLI.items()
            if cercato in descrizione.casefold() or cercato in codice.casefold()
        ]

    def prepara(self, persona: str, sistema: str, codice: str, dopo: int, motivo: str) -> tuple[str, Anteprima]:
        """Non modifica niente: fotografa il prima e il dopo e rilascia un codice."""
        prima = self.articolo(sistema, codice)["giacenza"]
        anteprima = Anteprima(persona, sistema, codice, prima, dopo, motivo, self.orologio() + VALIDITA)
        codice_conferma = secrets.token_urlsafe(8)
        self._in_attesa[codice_conferma] = anteprima
        return codice_conferma, anteprima

    def in_attesa(self, codice_conferma: object, persona: str) -> Anteprima | None:
        """L'anteprima, solo se esiste, è di quella persona e non è scaduta."""
        if not isinstance(codice_conferma, str):
            return None
        anteprima = self._in_attesa.get(codice_conferma)
        if anteprima is None or anteprima.persona != persona or self.orologio() >= anteprima.scadenza:
            return None
        return anteprima

    def scarta(self, codice_conferma: str) -> None:
        self._in_attesa.pop(codice_conferma, None)

    def applica(self, codice_conferma: str, persona: str) -> Anteprima:
        anteprima = self.in_attesa(codice_conferma, persona)
        if anteprima is None:
            raise LookupError("Codice di conferma non valido, scaduto o già usato.")
        self.scarta(codice_conferma)  # vale una volta sola
        if self.giacenze[anteprima.sistema][anteprima.codice] != anteprima.prima:
            raise LookupError("La giacenza è cambiata dopo l'anteprima: rifalla.")
        self.giacenze[anteprima.sistema][anteprima.codice] = anteprima.dopo
        return anteprima

"""Le regole: chi può fare cosa, e dove.

Sono solo dati e una funzione senza effetti: si legge in un minuto e si prova
senza avviare il server. Tutto ciò che non è scritto qui è vietato.
"""

from dataclasses import dataclass

SISTEMI = ("sviluppo", "collaudo", "produzione")

# Regola che nessun ruolo può scavalcare: si scrive solo sullo sviluppo.
SISTEMA_SCRIVIBILE = "sviluppo"

LETTURA = ("cerca_articoli", "leggi_articolo")
SCRITTURA = ("anteprima_rettifica", "conferma_rettifica")
CONTROLLO = ("leggi_registro",)

RUOLI = {
    "lettura": LETTURA,
    "addetto": LETTURA + SCRITTURA,
    "responsabile": LETTURA + SCRITTURA + CONTROLLO,
}


@dataclass(frozen=True)
class Persona:
    nome: str
    ruolo: str


@dataclass(frozen=True)
class Decisione:
    permesso: bool
    motivo: str


def decidi(persona: Persona | None, strumento: str, sistema: object) -> Decisione:
    """Risponde a: questa persona può usare questo strumento su questo sistema?"""
    if persona is None:
        return Decisione(False, "identità sconosciuta")
    if strumento not in RUOLI.get(persona.ruolo, ()):
        return Decisione(False, "strumento non previsto per il ruolo")
    if strumento in CONTROLLO:
        return Decisione(True, "consentito")
    # Confronto esatto: "Sviluppo" o "sviluppo " non sono "sviluppo".
    if not isinstance(sistema, str) or sistema not in SISTEMI:
        return Decisione(False, "sistema sconosciuto")
    if strumento in SCRITTURA and sistema != SISTEMA_SCRIVIBILE:
        return Decisione(False, "si scrive solo sullo sviluppo")
    return Decisione(True, "consentito")

"""Scrive ciò che la pagina di prova deve sapere, preso dal server vero.

    python strumenti/esporta_regole.py

pagina/regole.json   le regole: ruoli, sistemi, limiti, articoli e le frasi del server
tests/casi.json      richieste con l'esito che il server ha dato davvero

La pagina non ha una copia a mano delle regole: legge il primo file, e il test
in Node controlla che risponda come il server su tutti i casi del secondo.
"""

import asyncio
import json
import tempfile
from pathlib import Path

from mcp import Client
from mcp.types import ElicitResult

from mcp_permessi import identita, limite, magazzino, politica
from mcp_permessi.registro import Registro
from mcp_permessi.server import crea_server

RADICE = Path(__file__).resolve().parents[1]
REGOLE = RADICE / "pagina" / "regole.json"
CASI = RADICE / "tests" / "casi.json"

# Chiavi finte di prova, le stesse scritte nel README. Nella pagina non finiscono.
CHIAVI = {nome: f"chiave-finta-{nome}" for nome in ("anna", "bruno", "carla")}
STRUMENTI = [*politica.LETTURA, *politica.SCRITTURA, *politica.CONTROLLO, "cancella_tutto"]


def passo(chi, strumento, si=None, intanto=None, **argomenti):
    """Una richiesta. «si» è la risposta della persona, «intanto» ciò che succede mentre decide."""
    return {"chi": chi, "strumento": strumento, "argomenti": argomenti, "si": si, "intanto": intanto}


def leggi(chi, sistema="produzione", codice="ART-001"):
    return passo(chi, "leggi_articolo", sistema=sistema, codice=codice)


def prova(chi, sistema="sviluppo", codice="ART-002", quanti=20, motivo="conta a scaffale"):
    return passo(chi, "anteprima_rettifica", sistema=sistema, codice=codice, nuova_giacenza=quanti, motivo=motivo)


def conferma(chi, codice="$0", si=True, intanto=None):
    return passo(chi, "conferma_rettifica", si=si, intanto=intanto, codice_conferma=codice)


SCENARI = {
    "letture di tutti i ruoli": [leggi("anna"), leggi("bruno", "collaudo", "ART-002"), leggi("carla", "sviluppo")],
    "cerca": [passo("anna", "cerca_articoli", sistema="produzione"),
              passo("bruno", "cerca_articoli", sistema="sviluppo", testo="VITI"),
              passo("bruno", "cerca_articoli", sistema="sviluppo", testo="niente")],
    "anteprima e sì": [prova("bruno"), conferma("bruno"), leggi("bruno", "sviluppo", "ART-002"),
                       leggi("bruno", "produzione", "ART-002"), passo("carla", "leggi_registro", ultime=3)],
    "anteprima e no": [prova("bruno"), conferma("bruno", si=False), conferma("bruno")],
    "codice riusato": [prova("bruno"), conferma("bruno"), conferma("bruno")],
    "codice inventato": [conferma("bruno", "inventato"), conferma("anna", "inventato")],
    "codice di un altro": [prova("bruno"), conferma("carla"), conferma("anna"), conferma("bruno")],
    "codice scaduto": [prova("bruno"), passo("bruno", "conferma_rettifica", codice_conferma="$0", si=True,
                                             intanto=None) | {"prima": {"secondi": 120}}],
    "scade mentre si decide": [prova("bruno"), conferma("bruno", intanto={"secondi": 120})],
    "giacenza cambiata": [prova("bruno"), conferma("bruno", intanto={"sistema": "sviluppo", "codice": "ART-002", "giacenza": 3})],
    "produzione e collaudo": [prova(chi, sistema) for chi in CHIAVI for sistema in ("produzione", "collaudo")],
    "nome del sistema non esatto": [prova("bruno", s) for s in ("Sviluppo", "sviluppo ", "altro", "")],
    "lettore non scrive": [prova("anna")],
    "registro solo responsabile": [passo("anna", "leggi_registro"), passo("bruno", "leggi_registro"),
                                   passo("carla", "leggi_registro")],
    "strumento inesistente": [passo(chi, "cancella_tutto", sistema="produzione") for chi in CHIAVI],
    "quantità non valide": [prova("bruno", quanti=q) for q in (-1, 100_001, "20", 2.5, True)],
    "quantità ai bordi": [prova("bruno", quanti=0), prova("bruno", quanti=100_000)],
    "motivo troppo corto": [prova("bruno", motivo="ab")],
    "articolo inesistente": [leggi("anna", codice="ART-999"), prova("bruno", codice="ART-999")],
    "limite": [leggi("anna") for _ in range(limite.MASSIMO + 1)]
              + [leggi("bruno"), leggi("anna") | {"prima": {"secondi": 60}}],
    "una conferma conta una volta": [prova("bruno")] + [leggi("bruno") for _ in range(limite.MASSIMO - 2)]
                                    + [conferma("bruno"), leggi("bruno")],
    "senza identità": [leggi(None), prova(None), conferma(None, "inventato"), passo(None, "leggi_registro")],
}


def senza_ora(righe):
    return [{k: v for k, v in riga.items() if k != "quando"} for riga in righe]


async def esegui(passi, cartella):
    """Fa le richieste al server vero, attraverso il protocollo, e annota cosa risponde."""
    ora = [1000.0]
    deposito = magazzino.Magazzino(orologio=lambda: ora[0])
    freno = limite.Limite(orologio=lambda: ora[0])
    registro = Registro(Path(cartella) / "registro.jsonl")
    codici, esiti = [], []

    def succede(cosa):
        if not cosa:
            return
        ora[0] += cosa.get("secondi", 0)
        if "giacenza" in cosa:
            deposito.giacenze[cosa["sistema"]][cosa["codice"]] = cosa["giacenza"]

    for p in passi:
        domande = []

        async def persona(_contesto, domanda):
            domande.append(domanda.message)
            succede(p["intanto"])
            return ElicitResult(action="accept", content={"confermo": bool(p["si"])})

        succede(p.get("prima"))
        argomenti = dict(p["argomenti"])
        segnaposto = argomenti.get("codice_conferma", "")
        if segnaposto.startswith("$"):
            argomenti["codice_conferma"] = codici[int(segnaposto[1:])]
        prima = len(registro.righe())
        server = crea_server(CHIAVI.get(p["chi"]), registro, magazzino=deposito, limite=freno)
        async with Client(server, elicitation_callback=persona) as client:
            risultato = await client.call_tool(p["strumento"], argomenti)

        testo = " ".join(c.text for c in risultato.content)
        dati = None
        if not risultato.is_error:
            if p["strumento"] == "anteprima_rettifica":
                dati = json.loads(testo)
                codici.append(dati.pop("codice_conferma"))
                testo = None
            elif p["strumento"] == "leggi_articolo":
                dati, testo = json.loads(testo), None
            elif p["strumento"] == "cerca_articoli":
                dati, testo = risultato.structured_content["result"], None
            elif p["strumento"] == "leggi_registro":
                dati, testo = senza_ora(risultato.structured_content["result"]), None
        elif not testo.startswith("Richiesta negata"):
            testo = None  # errore dell'SDK: conta che sia un errore, non le sue parole
        esiti.append(p | {"atteso": {
            "errore": bool(risultato.is_error),
            "testo": testo,
            "dati": dati,
            "domanda": domande[0] if domande else None,
            "registro": senza_ora(registro.righe()[prima:]),
        }})
    return esiti


def frasi(scenari):
    """Le frasi del server, ricavate da ciò che ha risposto davvero."""
    def atteso(nome, indice):
        return scenari[nome][indice]["atteso"]

    si, no = atteso("anteprima e sì", 1), atteso("anteprima e no", 1)
    riepilogo = atteso("anteprima e sì", 0)["dati"]["riepilogo"]
    decidi, p = politica.decidi, politica.Persona
    capo = p("p", "responsabile")
    return {
        "sconosciuta": decidi(None, "leggi_articolo", "sviluppo").motivo,
        "ruolo": decidi(capo, "cancella_tutto", "sviluppo").motivo,
        "sistema": decidi(capo, "leggi_articolo", "altro").motivo,
        "scrittura": decidi(capo, "anteprima_rettifica", "produzione").motivo,
        "consentito": decidi(capo, "leggi_articolo", "sviluppo").motivo,
        "limite": atteso("limite", limite.MASSIMO)["registro"][0]["motivo"],
        "codice": atteso("codice riusato", 2)["registro"][0]["motivo"],
        "rispostaPersona": si["registro"][1]["motivo"],
        "annullato": no["registro"][-1]["motivo"],
        "errore": atteso("articolo inesistente", 0)["registro"][-1]["motivo"],
        "negata": atteso("codice riusato", 2)["testo"].replace(atteso("codice riusato", 2)["registro"][0]["motivo"], "{motivo}"),
        "testoAnnullato": no["testo"],
        "domanda": si["domanda"].replace(riepilogo, "{riepilogo}"),
        "fatto": si["testo"].replace(riepilogo, "{riepilogo}"),
        "riepilogo": magazzino.Anteprima("p", "{sistema}", "{codice}", "{prima}", "{dopo}", "{motivo}", 0).riepilogo(),
    }


async def _genera():
    scenari = {}
    for nome, passi in SCENARI.items():
        with tempfile.TemporaryDirectory() as cartella:
            scenari[nome] = await esegui(passi, cartella)

    sistemi = [*politica.SISTEMI, "Sviluppo", "sviluppo ", "altro", "", None, 1]
    decisioni = []
    for ruolo in [None, *politica.RUOLI]:
        persona = politica.Persona("p", ruolo) if ruolo else None
        for strumento in STRUMENTI:
            for sistema in sistemi:
                d = politica.decidi(persona, strumento, sistema)
                decisioni.append([ruolo, strumento, sistema, d.permesso, d.motivo])

    regole = {
        "nota": "Generato da strumenti/esporta_regole.py: non modificare a mano.",
        "sistemi": politica.SISTEMI,
        "scrivibile": politica.SISTEMA_SCRIVIBILE,
        "lettura": politica.LETTURA,
        "scrittura": politica.SCRITTURA,
        "controllo": politica.CONTROLLO,
        "ruoli": politica.RUOLI,
        "persone": {p.nome: p.ruolo for p in identita.PERSONE.values()},
        "limite": {"massimo": limite.MASSIMO, "finestra": limite.FINESTRA},
        "validita": magazzino.VALIDITA,
        "articoli": magazzino.ARTICOLI,
        "frasi": frasi(scenari),
    }
    return regole, {"decisioni": decisioni, "scenari": scenari}


def _testo(dati):
    return json.dumps(dati, ensure_ascii=False, separators=(",", ":")).replace('},"', '},\n"').replace("],[", "],\n[") + "\n"


async def _tutto():
    async with Client(crea_server(None, Registro(Path(tempfile.gettempdir()) / "non-usato.jsonl"))) as client:
        schemi = {t.name: t.input_schema["properties"] for t in (await client.list_tools()).tools}
    anteprima = schemi["anteprima_rettifica"]
    ultime = schemi["leggi_registro"]["ultime"]
    regole, casi = await _genera()
    regole["argomenti"] = {
        "nuova_giacenza": [anteprima["nuova_giacenza"]["minimum"], anteprima["nuova_giacenza"]["maximum"]],
        "motivo": [anteprima["motivo"]["minLength"], anteprima["motivo"]["maxLength"]],
        "ultime": [ultime["minimum"], ultime["maximum"], ultime["default"]],
    }
    return {REGOLE: _testo(regole), CASI: _testo(casi)}


def genera() -> dict[Path, str]:
    """I due file come dovrebbero essere adesso, senza scriverli."""
    return asyncio.run(_tutto())


def main() -> None:
    for percorso, testo in genera().items():
        percorso.parent.mkdir(parents=True, exist_ok=True)
        percorso.write_text(testo, encoding="utf-8", newline="\n")
        print(f"scritto {percorso.relative_to(RADICE)} ({len(testo.encode()) / 1024:.1f} KB)")


if __name__ == "__main__":
    main()

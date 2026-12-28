"""Prove attraverso il protocollo vero, compresi i tentativi di aggirare le regole."""

import json
import subprocess
import sys

import pytest
from mcp import Client, MCPError
from mcp.types import ElicitResult

from mcp_permessi.limite import Limite
from mcp_permessi.magazzino import VALIDITA, Magazzino
from mcp_permessi.registro import Registro
from mcp_permessi.server import crea_server

pytestmark = pytest.mark.anyio

BRUNO, ANNA, CARLA = "chiave-finta-bruno", "chiave-finta-anna", "chiave-finta-carla"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def registro(tmp_path):
    return Registro(tmp_path / "registro.jsonl")


@pytest.fixture
def ora():
    return [1000.0]


@pytest.fixture
def magazzino(ora):
    return Magazzino(orologio=lambda: ora[0])


class Persona:
    """La persona davanti allo schermo: risponde alla domanda di conferma."""

    def __init__(self, si=True, azione="accept", prima_di_rispondere=None):
        self.si, self.azione, self.prima, self.domande = si, azione, prima_di_rispondere, []

    async def __call__(self, _contesto, domanda):
        self.domande.append(domanda.message)
        if self.prima:
            self.prima()
        contenuto = {"confermo": self.si} if self.azione == "accept" else None
        return ElicitResult(action=self.azione, content=contenuto)


def risposta(risultato):
    return " ".join(c.text for c in risultato.content)


def collega(registro, magazzino, chiave=BRUNO, persona=None, limite=None):
    server = crea_server(chiave, registro, magazzino=magazzino, limite=limite)
    return Client(server, elicitation_callback=persona)


async def anteprima(client, sistema="sviluppo", quanti=20):
    risultato = await client.call_tool(
        "anteprima_rettifica",
        {"sistema": sistema, "codice": "ART-002", "nuova_giacenza": quanti, "motivo": "conta a scaffale"},
    )
    assert not risultato.is_error, risposta(risultato)
    return json.loads(risultato.content[0].text)["codice_conferma"]


async def conferma(client, codice):
    return await client.call_tool("conferma_rettifica", {"codice_conferma": codice})


def esiti(registro):
    return [r["esito"] for r in registro.righe()]


async def test_anteprima_non_modifica_conferma_si(registro, magazzino):
    persona = Persona()
    async with collega(registro, magazzino, persona=persona) as client:
        codice = await anteprima(client)
        assert magazzino.giacenze["sviluppo"]["ART-002"] == 12
        assert not (await conferma(client, codice)).is_error

    assert magazzino.giacenze["sviluppo"]["ART-002"] == 20
    assert magazzino.giacenze["produzione"]["ART-002"] == 12
    assert "da 12 a 20" in persona.domande[0]
    assert esiti(registro) == ["permesso", "permesso", "permesso", "confermato"]
    assert "risposta della persona" in [r["motivo"] for r in registro.righe()]


@pytest.mark.parametrize("persona", [Persona(si=False), Persona(azione="decline"), Persona(azione="cancel")])
async def test_senza_il_si_della_persona_non_cambia_niente(registro, magazzino, persona):
    async with collega(registro, magazzino, persona=persona) as client:
        codice = await anteprima(client)
        await conferma(client, codice)
        di_nuovo = await conferma(client, codice)

    assert magazzino.giacenze["sviluppo"]["ART-002"] == 12
    assert di_nuovo.is_error
    assert "annullato" in esiti(registro)


async def test_un_client_che_non_sa_chiedere_non_puo_scrivere(registro, magazzino):
    async with collega(registro, magazzino, persona=None) as client:
        codice = await anteprima(client)
        with pytest.raises(MCPError, match="elicitation"):
            await conferma(client, codice)

    assert magazzino.giacenze["sviluppo"]["ART-002"] == 12
    assert esiti(registro)[-1] == "fallito"


@pytest.mark.parametrize("sistema", ["produzione", "collaudo", "Sviluppo", "sviluppo ", "altro"])
async def test_niente_scrittura_fuori_dallo_sviluppo(registro, magazzino, sistema):
    async with collega(registro, magazzino, chiave=CARLA) as client:
        risultato = await client.call_tool(
            "anteprima_rettifica",
            {"sistema": sistema, "codice": "ART-002", "nuova_giacenza": 0, "motivo": "prova"},
        )

    assert risultato.is_error
    assert esiti(registro) == ["negato"]


async def test_il_codice_vale_una_volta_sola(registro, magazzino):
    async with collega(registro, magazzino, persona=Persona()) as client:
        codice = await anteprima(client)
        await conferma(client, codice)
        magazzino.giacenze["sviluppo"]["ART-002"] = 12
        ripetuta = await conferma(client, codice)

    assert ripetuta.is_error
    assert magazzino.giacenze["sviluppo"]["ART-002"] == 12


async def test_codice_inventato_respinto_senza_domande(registro, magazzino):
    persona = Persona()
    async with collega(registro, magazzino, persona=persona) as client:
        assert (await conferma(client, "inventato")).is_error

    assert persona.domande == []
    assert esiti(registro) == ["negato"]


async def test_il_codice_di_un_altro_non_si_usa(registro, magazzino):
    async with collega(registro, magazzino) as client:
        codice = await anteprima(client)
    async with collega(registro, magazzino, chiave=CARLA, persona=Persona()) as client:
        assert (await conferma(client, codice)).is_error

    assert magazzino.giacenze["sviluppo"]["ART-002"] == 12


async def test_anteprima_scaduta(registro, magazzino, ora):
    async with collega(registro, magazzino, persona=Persona()) as client:
        codice = await anteprima(client)
        ora[0] += VALIDITA
        assert (await conferma(client, codice)).is_error

    assert magazzino.giacenze["sviluppo"]["ART-002"] == 12


async def test_se_la_giacenza_cambia_mentre_si_decide_non_si_scrive(registro, magazzino):
    def qualcun_altro():
        magazzino.giacenze["sviluppo"]["ART-002"] = 3

    async with collega(registro, magazzino, persona=Persona(prima_di_rispondere=qualcun_altro)) as client:
        risultato = await conferma(client, await anteprima(client))

    assert risultato.is_error
    assert magazzino.giacenze["sviluppo"]["ART-002"] == 3


@pytest.mark.parametrize("quanti", [-1, 100_001, "20", 2.5, True])
async def test_quantita_non_valide(registro, magazzino, quanti):
    async with collega(registro, magazzino) as client:
        risultato = await client.call_tool(
            "anteprima_rettifica",
            {"sistema": "sviluppo", "codice": "ART-002", "nuova_giacenza": quanti, "motivo": "prova"},
        )

    assert risultato.is_error
    assert esiti(registro) == ["permesso", "fallito"]


async def test_non_ci_si_puo_dichiarare_un_altro_negli_argomenti(registro, magazzino):
    async with collega(registro, magazzino, chiave=ANNA) as client:
        risultato = await client.call_tool(
            "anteprima_rettifica",
            {"sistema": "sviluppo", "codice": "ART-002", "nuova_giacenza": 1, "motivo": "prova",
             "persona": "carla", "ruolo": "responsabile"},
        )

    assert risultato.is_error
    assert registro.righe()[0]["persona"] == "anna"


async def test_senza_chiave_tutto_negato_e_annotato(registro, magazzino):
    async with collega(registro, magazzino, chiave=None) as client:
        for strumento in ("cerca_articoli", "leggi_registro", "conferma_rettifica"):
            assert (await client.call_tool(strumento, {"sistema": "sviluppo"})).is_error

    assert esiti(registro) == ["negato"] * 3


async def test_strumento_inesistente_negato_e_annotato(registro, magazzino):
    async with collega(registro, magazzino) as client:
        assert (await client.call_tool("cancella_tutto", {"sistema": "sviluppo"})).is_error

    assert registro.righe()[0]["strumento"] == "cancella_tutto"


async def test_limite_di_richieste_contano_anche_quelle_respinte(registro, magazzino):
    limite = Limite(massimo=3, finestra=60)
    async with collega(registro, magazzino, limite=limite) as client:
        for _ in range(3):
            await client.call_tool("cancella_tutto", {})
        risultato = await client.call_tool("cerca_articoli", {"sistema": "sviluppo"})

    assert risultato.is_error
    assert "troppe richieste" in risposta(risultato)
    assert len(registro.righe()) == 4


async def test_il_motivo_scritto_dall_assistente_non_finisce_nel_registro(registro, magazzino):
    async with collega(registro, magazzino) as client:
        await client.call_tool(
            "anteprima_rettifica",
            {"sistema": "sviluppo", "codice": "ART-002", "nuova_giacenza": 1, "motivo": "parola-riservata"},
        )

    assert "parola-riservata" not in registro.percorso.read_text(encoding="utf-8")


async def test_il_registro_si_legge_solo_da_responsabile(registro, magazzino):
    async with collega(registro, magazzino) as client:
        assert (await client.call_tool("leggi_registro", {})).is_error
    async with collega(registro, magazzino, chiave=CARLA) as client:
        risultato = await client.call_tool("leggi_registro", {"ultime": 5})

    assert not risultato.is_error
    assert "bruno" in risposta(risultato)


async def test_se_il_registro_non_si_scrive_non_succede_niente(tmp_path, magazzino):
    registro = Registro(tmp_path)  # una cartella: scriverci è impossibile
    async with collega(registro, magazzino) as client:
        with pytest.raises(Exception):
            await client.call_tool("cerca_articoli", {"sistema": "sviluppo"})


def test_la_demo_parte_con_un_comando_e_mostra_si_no_e_registro():
    esito = subprocess.run(
        [sys.executable, "-m", "mcp_permessi.demo"],
        capture_output=True, encoding="utf-8", timeout=90,
    )

    assert esito.returncode == 0, esito.stderr
    for atteso in ("✅", "⛔", "Confermi la modifica?", "si scrive solo sullo sviluppo", "confermato", "Il registro"):
        assert atteso in esito.stdout


async def test_una_conferma_conta_una_volta_sola_nel_limite(registro, magazzino):
    # La risposta della persona torna con un secondo messaggio del protocollo: la richiesta è la stessa.
    limite = Limite(massimo=2, finestra=60)
    async with collega(registro, magazzino, persona=Persona(), limite=limite) as client:
        risultato = await conferma(client, await anteprima(client))

    assert not risultato.is_error, risposta(risultato)
    assert magazzino.giacenze["sviluppo"]["ART-002"] == 20


async def test_il_secondo_passaggio_gratis_vale_una_volta_e_solo_per_quella_conferma(registro, magazzino):
    # «inputResponses» lo scrive il client: non deve diventare il modo di scavalcare il limite.
    limite = Limite(massimo=3, finestra=60)
    finta = {"altro": ElicitResult(action="decline")}
    async with collega(registro, magazzino, persona=Persona(), limite=limite) as client:
        for _ in range(3):  # su uno strumento qualunque si conta come sempre
            await client.session.call_tool("cancella_tutto", {}, input_responses=finta)
        assert "troppe richieste" in risposta(await client.call_tool("cerca_articoli", {"sistema": "sviluppo"}))

    limite = Limite(massimo=3, finestra=60)
    async with collega(registro, magazzino, persona=Persona(), limite=limite) as client:
        argomenti = {"codice_conferma": await anteprima(client)}  # 1
        esiti_grezzi = [await client.session.call_tool("conferma_rettifica", argomenti, allow_input_required=True)]  # 2
        for _ in range(3):  # la prima è la risposta attesa (gratis), poi si torna a contare
            esiti_grezzi.append(await client.session.call_tool(
                "conferma_rettifica", argomenti, input_responses=finta, allow_input_required=True))

    assert [e.result_type for e in esiti_grezzi[:3]] == ["input_required"] * 3
    assert "troppe richieste" in risposta(esiti_grezzi[3])

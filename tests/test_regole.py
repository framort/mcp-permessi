import pytest

from mcp_permessi.identita import riconosci
from mcp_permessi.limite import Limite
from mcp_permessi.politica import RUOLI, SCRITTURA, SISTEMI, Persona, decidi

LETTORE, ADDETTO, CAPO = (Persona("p", ruolo) for ruolo in ("lettura", "addetto", "responsabile"))


@pytest.mark.parametrize("ruolo", RUOLI)
@pytest.mark.parametrize("strumento", SCRITTURA)
@pytest.mark.parametrize("sistema", ["collaudo", "produzione"])
def test_nessun_ruolo_scrive_fuori_dallo_sviluppo(ruolo, strumento, sistema):
    assert not decidi(Persona("p", ruolo), strumento, sistema).permesso


@pytest.mark.parametrize("sistema", SISTEMI)
def test_tutti_leggono_ovunque(sistema):
    for persona in (LETTORE, ADDETTO, CAPO):
        assert decidi(persona, "leggi_articolo", sistema).permesso


def test_scrive_in_sviluppo_solo_chi_ha_il_ruolo():
    assert decidi(ADDETTO, "anteprima_rettifica", "sviluppo").permesso
    assert not decidi(LETTORE, "anteprima_rettifica", "sviluppo").permesso


def test_il_registro_lo_legge_solo_il_responsabile():
    assert decidi(CAPO, "leggi_registro", None).permesso
    assert not decidi(ADDETTO, "leggi_registro", None).permesso


@pytest.mark.parametrize("sistema", ["Sviluppo", "sviluppo ", "SVILUPPO", "", None, 1, ["sviluppo"]])
def test_il_nome_del_sistema_deve_essere_esatto(sistema):
    assert not decidi(ADDETTO, "anteprima_rettifica", sistema).permesso


def test_strumento_non_scritto_nelle_regole_negato():
    assert not decidi(CAPO, "cancella_tutto", "sviluppo").permesso


@pytest.mark.parametrize("chiave", [None, "", "a-caso", "CHIAVE-FINTA-BRUNO", "bruno"])
def test_chiave_sbagliata_nessuna_identita(chiave):
    assert riconosci(chiave) is None


def test_il_limite_si_libera_col_passare_del_tempo():
    ora = [0.0]
    limite = Limite(massimo=2, finestra=10, orologio=lambda: ora[0])
    assert [limite.consenti("a") for _ in range(3)] == [True, True, False]
    assert limite.consenti("b")  # ognuno ha il suo conto
    ora[0] = 10.0
    assert limite.consenti("a")

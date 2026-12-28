"""La pagina di prova usa regole esportate dal server: qui si controlla che non siano rimaste indietro."""

import importlib.util
from pathlib import Path

RADICE = Path(__file__).resolve().parents[1]


def test_le_regole_della_pagina_sono_aggiornate():
    spec = importlib.util.spec_from_file_location("esporta", RADICE / "strumenti" / "esporta_regole.py")
    esporta = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(esporta)

    for percorso, atteso in esporta.genera().items():
        assert percorso.read_text(encoding="utf-8") == atteso, (
            f"{percorso.name} non è aggiornato: python strumenti/esporta_regole.py"
        )

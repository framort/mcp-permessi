"""Il registro: una riga JSON per ogni evento, aggiunta in fondo a un file.

Si annota chi ha chiesto cosa, dove e com'è andata. I testi liberi (per esempio
il motivo di una modifica) non vengono scritti.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

# Nomi di strumenti e sistemi arrivano dal client: si accorciano prima di scriverli.
MASSIMO = 80


class Registro:
    def __init__(self, percorso: str | Path) -> None:
        self.percorso = Path(percorso)

    def annota(
        self,
        *,
        persona: str | None,
        ruolo: str | None,
        strumento: str,
        sistema: object,
        esito: str,
        motivo: str,
    ) -> None:
        riga = {
            "quando": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "persona": persona,
            "ruolo": ruolo,
            "strumento": strumento[:MASSIMO],
            "sistema": None if sistema is None else str(sistema)[:MASSIMO],
            "esito": esito,
            "motivo": motivo,
        }
        self.percorso.parent.mkdir(parents=True, exist_ok=True)
        with self.percorso.open("a", encoding="utf-8") as file:
            file.write(json.dumps(riga, ensure_ascii=False) + "\n")

    def righe(self) -> list[dict]:
        if not self.percorso.exists():
            return []
        with self.percorso.open(encoding="utf-8") as file:
            return [json.loads(riga) for riga in file]

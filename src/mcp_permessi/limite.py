"""Limite di richieste: al massimo N per persona in una finestra di tempo."""

import time
from collections import deque
from collections.abc import Callable

# Valori di esempio.
MASSIMO = 30
FINESTRA = 60.0


class Limite:
    def __init__(
        self,
        massimo: int = MASSIMO,
        finestra: float = FINESTRA,
        orologio: Callable[[], float] = time.monotonic,
    ) -> None:
        self.massimo, self.finestra, self.orologio = massimo, finestra, orologio
        self._richieste: dict[str | None, deque[float]] = {}

    def consenti(self, chi: str | None) -> bool:
        """Conta la richiesta e dice se è ancora dentro il limite."""
        adesso = self.orologio()
        recenti = self._richieste.setdefault(chi, deque())
        while recenti and adesso - recenti[0] >= self.finestra:
            recenti.popleft()
        if len(recenti) >= self.massimo:
            return False
        recenti.append(adesso)
        return True

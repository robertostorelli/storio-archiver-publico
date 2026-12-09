"""Relógio injetável: mesmas esperas do legado, mas interrompíveis e testáveis."""

from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import Protocol

from storio_archiver.core.stop import StopToken

SLICE_SECONDS = 0.5


class Clock(Protocol):
    """Contrato de relógio usado pelo fluxo e pelo monitor do P5."""

    def now(self) -> datetime:
        """Devolve a hora local atual."""
        ...

    def time(self) -> float:
        """Devolve os segundos desde a época (como time.time)."""
        ...

    def sleep(self, seconds: float, stop: StopToken | None = None) -> bool:
        """Dorme `seconds` no total; devolve False se a parada foi pedida antes do fim."""
        ...


class SystemClock:
    """Relógio real do sistema."""

    def now(self) -> datetime:
        """Devolve a hora local atual."""
        return datetime.now()

    def time(self) -> float:
        """Devolve os segundos desde a época."""
        return time.time()

    def sleep(self, seconds: float, stop: StopToken | None = None) -> bool:
        """Dorme em fatias curtas contra um prazo fixo, para responder à parada e ao Ctrl+C."""
        deadline = time.monotonic() + max(0.0, seconds)
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return True
            if stop is None:
                time.sleep(min(SLICE_SECONDS, remaining))
            elif stop.wait(min(SLICE_SECONDS, remaining)):
                return False


class FakeClock:
    """Relógio de teste: avança o tempo sem dormir e registra cada espera pedida."""

    def __init__(self, start: datetime | None = None) -> None:
        """Começa em `start` (padrão: 01/01/2026 12:00)."""
        self._now = start or datetime(2026, 1, 1, 12, 0, 0)
        self.sleeps: list[float] = []

    def now(self) -> datetime:
        """Devolve a hora simulada."""
        return self._now

    def time(self) -> float:
        """Devolve a hora simulada em segundos desde a época."""
        return self._now.timestamp()

    def advance(self, seconds: float) -> None:
        """Avança a hora simulada."""
        self._now += timedelta(seconds=seconds)

    def sleep(self, seconds: float, stop: StopToken | None = None) -> bool:
        """Registra a espera, avança o tempo e respeita um pedido de parada já feito."""
        self.sleeps.append(seconds)
        if stop is not None and stop.requested:
            return False
        self.advance(seconds)
        return True

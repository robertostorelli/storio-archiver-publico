"""Batimento do servidor: publica a hora a cada segundo para as telas mostrarem que estão ao vivo."""

from __future__ import annotations

import threading

from storio_archiver.core.clock import Clock
from storio_archiver.core.events import EventBus
from storio_archiver.core.stop import StopToken

TOPIC_TICK = "tick"
INTERVAL_SECONDS = 1.0


class Heartbeat:
    """Thread que publica o evento TICK até ser parada."""

    def __init__(self, bus: EventBus, clock: Clock) -> None:
        """Guarda o barramento e o relógio; não inicia nada."""
        self._bus = bus
        self._clock = clock
        self._stop = StopToken()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        """Inicia a thread do batimento (uma vez só)."""
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="storio-batimento", daemon=True)
            self._thread.start()

    def _run(self) -> None:
        """Publica a hora atual e espera um segundo, até a parada."""
        while not self._stop.requested:
            self._bus.publish("TICK", {"now": self._clock.now().isoformat(timespec="seconds")}, TOPIC_TICK)
            self._clock.sleep(INTERVAL_SECONDS, self._stop)

    def stop(self) -> None:
        """Para a thread e espera ela terminar."""
        self._stop.request("encerrando")
        if self._thread is not None:
            self._thread.join(2.0)
            self._thread = None

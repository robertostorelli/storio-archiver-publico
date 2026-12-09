"""PEND-03: guarda se a última leitura da planilha veio em somente leitura e avisa quando isso muda."""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

from storio_archiver.core.clock import Clock

TIME_SPEC = "seconds"


class SheetWatch:
    """Último valor visto de "planilha em somente leitura" nesta abertura do app."""

    def __init__(self, clock: Clock) -> None:
        """Começa sem nenhuma leitura conhecida."""
        self._clock = clock
        self._lock = threading.Lock()
        self._read_only: bool | None = None
        self._source = ""
        self._seen_at = ""
        self._listener: Callable[[], None] | None = None

    def set_listener(self, on_change: Callable[[], None]) -> None:
        """Guarda quem é avisado quando o valor muda."""
        with self._lock:
            self._listener = on_change

    def note(self, read_only: bool, source: str) -> None:
        """Anota o resultado de uma leitura que devolveu dados; avisa o ouvinte só se o valor mudou."""
        value = bool(read_only)
        with self._lock:
            changed = self._read_only is not value
            self._read_only = value
            self._source = str(source)
            self._seen_at = self._clock.now().isoformat(timespec=TIME_SPEC)
            listener = self._listener if changed else None
        if listener is None:
            return
        try:
            listener()
        except Exception:
            return  # o ouvinte é da tela: um erro dele não pode chegar a quem leu a planilha

    def read_only(self) -> bool | None:
        """Devolve o último valor visto; None enquanto nenhuma leitura foi feita."""
        with self._lock:
            return self._read_only

    def snapshot(self) -> dict[str, Any]:
        """Devolve o retrato: {"read_only", "source", "seen_at"}."""
        with self._lock:
            return {"read_only": self._read_only, "source": self._source, "seen_at": self._seen_at}

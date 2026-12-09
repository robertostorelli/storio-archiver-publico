"""Console da execução atual: guarda as últimas linhas de log publicadas no barramento."""

from __future__ import annotations

import threading
from collections import deque
from collections.abc import Callable
from typing import Any

from storio_archiver.core.events import TOPIC_LOG, Event, EventBus

CONSOLE_LIMIT = 2000
LOG_LINE = "LOG_LINE"
DEFAULT_LEVEL = "INFO"


class RunConsole:
    """Cópia em memória do que a caixa de log do legado mostrava, com limite de linhas."""

    def __init__(self, bus: EventBus, limit: int = CONSOLE_LIMIT) -> None:
        """Guarda o barramento e o limite; não assina nada."""
        self._bus = bus
        self._lock = threading.Lock()
        self._lines: deque[dict[str, Any]] = deque(maxlen=max(1, int(limit)))
        self._start_seq = 0
        self._cancel: Callable[[], None] | None = None

    def attach(self) -> None:
        """Assina o barramento (uma vez só) para receber as linhas de log."""
        with self._lock:
            if self._cancel is not None:
                return
            self._cancel = self._bus.subscribe(self._on_event)

    def detach(self) -> None:
        """Cancela a assinatura do barramento; sem assinatura, não faz nada."""
        with self._lock:
            cancel, self._cancel = self._cancel, None
        if cancel is not None:
            cancel()

    def clear(self) -> int:
        """Esvazia o console e devolve o seq do barramento a partir do qual as linhas valem."""
        seq = self._bus_seq()
        with self._lock:
            self._start_seq = max(self._start_seq, seq)
            kept = [line for line in self._lines if line["seq"] > self._start_seq]
            self._lines.clear()
            self._lines.extend(kept)  # uma linha publicada depois do seq lido já é da execução nova
            return self._start_seq

    def lines(self) -> list[dict[str, Any]]:
        """Devolve as linhas guardadas, da mais antiga para a mais nova: {"seq", "line", "level"}."""
        with self._lock:
            return [dict(line) for line in self._lines]

    def start_seq(self) -> int:
        """Devolve o seq a partir do qual as linhas pertencem à execução atual."""
        with self._lock:
            return self._start_seq

    def _bus_seq(self) -> int:
        """Lê o seq atual do barramento pelo cursor ("<boot>:<seq>"); zero se não der para ler."""
        try:
            return int(self._bus.cursor().rpartition(":")[2])
        except Exception:
            return 0

    def _on_event(self, event: Event) -> None:
        """Guarda a linha de log publicada (chamado na thread que grava o log; nunca levanta)."""
        try:
            if event.topic != TOPIC_LOG or event.type != LOG_LINE:
                return
            entry = {
                "seq": int(event.seq),
                "line": str(event.data.get("line", "")),
                "level": str(event.data.get("level", "") or DEFAULT_LEVEL).upper(),
            }
            with self._lock:
                if entry["seq"] > self._start_seq:
                    self._lines.append(entry)
        except Exception:
            return

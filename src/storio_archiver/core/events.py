"""Barramento de eventos: o fluxo publica; telas, log e CLI consomem por cursor."""

from __future__ import annotations

import secrets
import threading
from collections import deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

from storio_archiver.core.clock import Clock, SystemClock

TOPIC_STATE = "state"
TOPIC_LOG = "log"


@dataclass(frozen=True)
class Event:
    """Um evento publicado no barramento."""

    seq: int
    topic: str
    type: str
    data: dict[str, Any] = field(default_factory=dict)
    ts: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        """Converte o evento para um dicionário simples (JSON)."""
        return {"seq": self.seq, "topic": self.topic, "type": self.type, "data": self.data, "ts": self.ts}


class EventBus:
    """Guarda os eventos recentes por tópico e avisa os assinantes sem nunca travar quem publica."""

    def __init__(
        self, clock: Clock | None = None, capacity_state: int = 2000, capacity_log: int = 5000
    ) -> None:
        """Cria o barramento com um buffer circular por tópico."""
        self._clock = clock or SystemClock()
        self._lock = threading.Lock()
        self._seq = 0
        self._buffers: dict[str, deque[Event]] = {
            TOPIC_STATE: deque(maxlen=capacity_state),
            TOPIC_LOG: deque(maxlen=capacity_log),
        }
        self._evicted: dict[str, int] = {}
        self._subscribers: list[Callable[[Event], None]] = []
        self.boot_id = secrets.token_hex(6)
        self.dropped_errors = 0

    def publish(self, type: str, data: dict[str, Any] | None = None, topic: str = TOPIC_STATE) -> Event:
        """Publica um evento; nunca bloqueia e nunca deixa erro de assinante subir."""
        with self._lock:
            self._seq += 1
            event = Event(self._seq, topic, type, dict(data or {}), self._clock.time())
            self._append(topic, event)
            subscribers = list(self._subscribers)
        for callback in subscribers:
            self._notify(callback, event)
        return event

    def _append(self, topic: str, event: Event) -> None:
        """Guarda o evento no buffer do tópico, anotando o que saiu por falta de espaço."""
        buffer = self._buffers.setdefault(topic, deque(maxlen=2000))
        if buffer.maxlen is not None and len(buffer) == buffer.maxlen:
            self._evicted[topic] = buffer[0].seq
        buffer.append(event)

    def _notify(self, callback: Callable[[Event], None], event: Event) -> None:
        """Chama um assinante engolindo qualquer erro dele."""
        try:
            callback(event)
        except Exception:
            self.dropped_errors += 1

    def subscribe(self, callback: Callable[[Event], None]) -> Callable[[], None]:
        """Registra um assinante e devolve a função que cancela a assinatura."""
        with self._lock:
            self._subscribers.append(callback)
        return lambda: self._unsubscribe(callback)

    def _unsubscribe(self, callback: Callable[[Event], None]) -> None:
        """Remove um assinante, se ainda estiver registrado."""
        with self._lock:
            if callback in self._subscribers:
                self._subscribers.remove(callback)

    def cursor(self) -> str:
        """Devolve o cursor atual, no formato "<boot_id>:<seq>"."""
        with self._lock:
            return f"{self.boot_id}:{self._seq}"

    def since(
        self, cursor: str | None, topics: Iterable[str] | None = None, limit: int = 500
    ) -> tuple[list[Event], str, bool]:
        """Devolve os eventos depois do cursor: (eventos, novo cursor, reset)."""
        wanted = set(topics) if topics else set(self._buffers)
        after, valid = self._parse_cursor(cursor)
        with self._lock:
            pool = sorted((e for t in wanted for e in self._buffers.get(t, ())), key=lambda e: e.seq)
            reset = (not valid) or self._lost_events(after, wanted)
            events = pool if reset else [e for e in pool if e.seq > after]
            events = events[-limit:] if reset else events[:limit]
            last = events[-1].seq if events else (self._seq if reset else after)
            return events, f"{self.boot_id}:{last}", reset

    def _parse_cursor(self, cursor: str | None) -> tuple[int, bool]:
        """Lê o cursor; devolve (seq, válido). Cursor de outra execução é inválido."""
        if not cursor:
            return 0, False
        boot, _, seq = cursor.partition(":")
        if boot != self.boot_id or not seq.isdigit():
            return 0, False
        return int(seq), True

    def _lost_events(self, after: int, wanted: set[str]) -> bool:
        """Diz se algum evento depois do cursor já saiu do buffer (precisa de estado novo)."""
        return any(self._evicted.get(topic, 0) > after for topic in wanted)

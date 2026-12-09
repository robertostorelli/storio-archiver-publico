"""Eventos ao vivo por SSE: um gerador por cliente, com fila limitada e retomada pelo cursor."""

from __future__ import annotations

import asyncio
import json
import threading
from collections.abc import AsyncIterator, Callable
from typing import Any

from storio_archiver.web.runtime import BusLike, EventLike
from storio_archiver.web.state_texts import event_with_texts

RETRY_MS = 3000
HEARTBEAT_SECONDS = 15.0
QUEUE_SIZE = 256
BATCH = 500
MAX_CLIENTS = 32
COMPACT_TOPICS = ("state", "tick")
PING = ": ping\n\n"
SSE_HEADERS = {"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"}


class Closing:
    """Marca posta na fila para encerrar o gerador de um cliente."""


CLOSE = Closing()


class TooManyStreams(Exception):
    """Já existe o número máximo de conexões ao vivo abertas."""


def parse_topics(raw: str | None) -> tuple[str, ...] | None:
    """Lê "state,log" como tupla de tópicos; vazio significa todos."""
    names = tuple(sorted({name.strip() for name in (raw or "").split(",") if name.strip()}))
    return names or None


def cursor_seq(cursor: str) -> int:
    """Extrai o número de sequência de um cursor "<boot_id>:<seq>"."""
    tail = cursor.rpartition(":")[2]
    return int(tail) if tail.isdigit() else 0


def event_dict(event: EventLike) -> dict[str, Any]:
    """Devolve o evento como dicionário, com "i18n" na parte do retrato de FLOW, SCAN e SETTINGS."""
    return event_with_texts(event.to_dict())


def sse_event(boot_id: str, event: EventLike) -> str:
    """Monta a mensagem SSE de um evento, com id=<boot_id:seq>."""
    body = json.dumps(event_dict(event), ensure_ascii=False, separators=(",", ":"), default=str)
    return f"id: {boot_id}:{event.seq}\ndata: {body}\n\n"


def sse_reset(cursor: str) -> str:
    """Monta o aviso de reset: o cliente deve buscar /api/state e seguir do cursor novo."""
    return f"event: reset\ndata: {json.dumps({'cursor': cursor})}\n\n"


def compact(events: list[Any]) -> list[Any]:
    """Para o cliente atrasado: de estado e relógio só o último de cada tipo; as linhas de log, todas."""
    last = {event.type: event.seq for event in events if event.topic in COMPACT_TOPICS}
    return [event for event in events if event.topic not in COMPACT_TOPICS or last[event.type] == event.seq]


def always_alive() -> bool:
    """Resposta padrão de "a sessão ainda vale?" quando ninguém informa outra."""
    return True


class StreamClient:
    """Um cliente SSE: assina o barramento, enfileira com limite e gera as mensagens."""

    def __init__(
        self,
        hub: StreamHub,
        cursor: str | None,
        topics: tuple[str, ...] | None,
        alive: Callable[[], bool] = always_alive,
    ) -> None:
        """Guarda de onde retomar, os tópicos pedidos e como saber se a sessão ainda vale."""
        self._hub = hub
        self._bus = hub.bus
        self._topics = topics
        self._alive = alive
        self._cursor = cursor or self._bus.cursor()
        self._last_seq = 0
        self._overflow = False
        self._loop: asyncio.AbstractEventLoop | None = None
        self._queue: asyncio.Queue[Any] | None = None
        self._unsubscribe: Callable[[], None] | None = None

    def feed(self, event: EventLike) -> None:
        """Recebe um evento da thread que publica e o entrega ao laço do servidor sem bloquear."""
        if self._topics is not None and event.topic not in self._topics:
            return
        self._send_to_loop(event)

    def close(self) -> None:
        """Pede o fim do gerador (pode ser chamado de qualquer thread)."""
        self._send_to_loop(CLOSE)

    def _send_to_loop(self, item: Any) -> None:
        """Agenda a entrega no laço; se o laço já fechou, não há mais quem receba."""
        loop = self._loop
        if loop is None or loop.is_closed():
            return
        try:
            loop.call_soon_threadsafe(self._offer, item)
        except RuntimeError:
            return

    def _offer(self, item: Any) -> None:
        """Põe o item na fila; fila cheia marca o cliente como atrasado (retoma pelo cursor)."""
        queue = self._queue
        if queue is None:
            return
        if item is CLOSE:
            self._drain()
            queue.put_nowait(CLOSE)
            return
        try:
            queue.put_nowait(item)
        except asyncio.QueueFull:
            self._overflow = True

    def _drain(self) -> None:
        """Esvazia a fila (os eventos serão relidos do barramento pelo cursor)."""
        queue = self._queue
        while queue is not None and not queue.empty():
            queue.get_nowait()

    async def stream(self) -> AsyncIterator[str]:
        """Gera as mensagens SSE até o cliente desconectar, a sessão vencer ou o servidor fechar."""
        try:
            self._start()
            yield f"retry: {RETRY_MS}\n\n"
            for chunk in self._catch_up():
                yield chunk
            while True:
                item = await self._next()
                if item is CLOSE or not self._alive():
                    break
                for chunk in self._deliver(item):
                    yield chunk
        finally:
            self._stop()

    def _start(self) -> None:
        """Cria a fila no laço atual e assina o barramento."""
        self._loop = asyncio.get_running_loop()
        self._queue = asyncio.Queue(maxsize=self._hub.queue_size)
        self._unsubscribe = self._bus.subscribe(self.feed)
        self._hub.add(self)

    def _stop(self) -> None:
        """Cancela a assinatura e sai da lista de clientes (roda sempre, inclusive no cancelamento)."""
        if self._unsubscribe is not None:
            self._unsubscribe()
            self._unsubscribe = None
        self._hub.remove(self)
        self._queue = None

    async def _next(self) -> Any:
        """Espera o próximo item da fila; None quando deu o tempo do batimento."""
        if self._queue is None:
            return CLOSE
        try:
            return await asyncio.wait_for(self._queue.get(), self._hub.heartbeat)
        except TimeoutError:
            return None

    def _deliver(self, item: Any) -> list[str]:
        """Transforma um item da fila em mensagens: batimento, evento ou retomada pelo cursor."""
        if self._overflow:
            self._overflow = False
            self._drain()
            return self._catch_up(lagging=True)
        if item is None:
            return [PING]
        if item.seq <= self._last_seq:
            return []
        self._last_seq = item.seq
        self._cursor = f"{self._bus.boot_id}:{item.seq}"
        return [sse_event(self._bus.boot_id, item)]

    def _catch_up(self, lagging: bool = False) -> list[str]:
        """Lê do barramento o que veio depois do cursor; para o cliente atrasado, compacta o estado."""
        chunks: list[str] = []
        found: list[Any] = []
        while True:
            events, cursor, reset = self._bus.since(self._cursor, self._topics, limit=BATCH)
            if reset:
                chunks.extend(self._messages(found, lagging))
                chunks.append(sse_reset(cursor))
                found = []
            found.extend(events)
            self._cursor = cursor
            self._last_seq = max(self._last_seq, cursor_seq(cursor))
            if reset or len(events) < BATCH:
                chunks.extend(self._messages(found, lagging))
                return chunks

    def _messages(self, events: list[Any], lagging: bool) -> list[str]:
        """Monta as mensagens SSE de uma lista de eventos (compactada, se o cliente está atrasado)."""
        chosen = compact(events) if lagging else events
        return [sse_event(self._bus.boot_id, event) for event in chosen]


class StreamHub:
    """Conhece os clientes SSE abertos, limita a quantidade e fecha todos ao encerrar."""

    def __init__(
        self,
        bus: BusLike,
        heartbeat: float = HEARTBEAT_SECONDS,
        queue_size: int = QUEUE_SIZE,
        max_clients: int = MAX_CLIENTS,
    ) -> None:
        """Guarda o barramento e os limites usados por todos os clientes."""
        self.bus = bus
        self.heartbeat = heartbeat
        self.queue_size = queue_size
        self.max_clients = max_clients
        self._lock = threading.Lock()
        self._clients: set[StreamClient] = set()

    def open(
        self, cursor: str | None, topics: tuple[str, ...] | None, alive: Callable[[], bool] = always_alive
    ) -> StreamClient:
        """Cria um cliente novo, ou recusa se o limite de conexões já foi atingido."""
        if self.count() >= self.max_clients:
            raise TooManyStreams
        return StreamClient(self, cursor, topics, alive)

    def add(self, client: StreamClient) -> None:
        """Registra um cliente que começou a transmitir."""
        with self._lock:
            self._clients.add(client)

    def remove(self, client: StreamClient) -> None:
        """Esquece um cliente que terminou."""
        with self._lock:
            self._clients.discard(client)

    def count(self) -> int:
        """Conta os clientes transmitindo agora."""
        with self._lock:
            return len(self._clients)

    def close_all(self) -> None:
        """Pede o fim de todas as transmissões (usado ao encerrar o servidor)."""
        with self._lock:
            clients = list(self._clients)
        for client in clients:
            client.close()

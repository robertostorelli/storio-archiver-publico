"""Fila do log: o emissor só enfileira (com número de sequência) e um único gravador escreve."""

from __future__ import annotations

import copy
import logging
import queue
import threading
from logging.handlers import QueueHandler, QueueListener
from typing import Any

from storio_archiver.logs.context import current_context
from storio_archiver.logs.formatters import record_area, record_message


def name_matches(name: str, prefixes: tuple[str, ...]) -> bool:
    """Diz se o nome do logger é um dos prefixos ou está abaixo de um deles na árvore."""
    return any(name == prefix or name.startswith(prefix + ".") for prefix in prefixes)


class NameFilter(logging.Filter):
    """Deixa passar só os loggers incluídos (todos, se a lista for vazia) e barra os excluídos."""

    def __init__(self, include: tuple[str, ...] = (), exclude: tuple[str, ...] = ()) -> None:
        """Guarda os prefixos de nome aceitos e os barrados."""
        super().__init__()
        self.include = include
        self.exclude = exclude

    def filter(self, record: logging.LogRecord) -> bool:
        """Decide pelo nome do logger se o registro vai para este destino."""
        if self.exclude and name_matches(record.name, self.exclude):
            return False
        return not self.include or name_matches(record.name, self.include)


class AsyncQueueHandler(QueueHandler):
    """Entrada única da fila: copia o registro, numera em ordem de chegada e nunca espera disco."""

    def __init__(self, log_queue: queue.Queue[Any]) -> None:
        """Começa a sequência em zero; `owner` aponta para o LoggingRuntime que criou a fila."""
        super().__init__(log_queue)
        self.seq = 0
        self.emit_errors = 0
        self.owner: Any = None

    def prepare(self, record: logging.LogRecord) -> logging.LogRecord:
        """Devolve uma cópia pronta para a fila: mensagem final, traceback em texto, contexto e seq."""
        prepared = copy.copy(record)
        prepared.msg = record_message(record)
        prepared.args = None
        if record.exc_info:
            if not prepared.exc_text:
                prepared.exc_text = logging.Formatter().formatException(record.exc_info)
            exc_type = record.exc_info[0]
            prepared.exc_type = exc_type.__name__ if exc_type is not None else ""
            prepared.exc_info = None
        if not isinstance(getattr(prepared, "context", None), dict):
            prepared.context = current_context()
        prepared.area = record_area(prepared)
        self.seq += 1  # o logging chama emit() com a trava do handler: a ordem da fila é a do seq
        prepared.seq = self.seq
        return prepared

    def handleError(self, record: logging.LogRecord) -> None:
        """Conta a falha em silêncio (o padrão do logging escreveria no terminal)."""
        self.emit_errors += 1


class SafeQueueListener(QueueListener):
    """Gravador único: tira da fila e entrega aos destinos; erro de um destino não o derruba."""

    def __init__(self, log_queue: queue.Queue[Any], *handlers: logging.Handler) -> None:
        """Liga o gravador aos destinos, respeitando o nível de cada um."""
        super().__init__(log_queue, *handlers, respect_handler_level=True)
        self.emit_errors = 0
        self.finished = False
        self.abandoned = False
        self._finish_lock = threading.Lock()

    def _monitor(self) -> None:
        """Laço do gravador; se o encerramento desistiu de esperar, é ele quem conclui ao terminar."""
        try:
            super()._monitor()
        finally:
            with self._finish_lock:
                self.finished = True
                abandoned = self.abandoned
            if abandoned:
                self.finish()

    def handle(self, record: logging.LogRecord) -> None:
        """Entrega o registro a cada destino cujo nível aceita, isolando falhas."""
        for handler in self.handlers:
            if record.levelno < handler.level:
                continue
            try:
                handler.handle(record)
            except Exception:
                self.emit_errors += 1

    def stop(self, timeout: float = 10.0) -> bool:
        """Pede o fim e espera gravar o que resta na fila; devolve False se o prazo acabar antes."""
        thread = self._thread
        if thread is None:
            return True
        self.enqueue_sentinel()
        if thread is not threading.current_thread():  # pedido vindo do próprio gravador não se espera
            thread.join(timeout)
        self._thread = None
        with self._finish_lock:
            self.abandoned = not self.finished
        if self.abandoned:
            return False  # o gravador está preso em um destino: ele mesmo conclui quando soltar
        self.drain()
        return True

    def drain(self) -> None:
        """Entrega, sem a thread, o que entrou na fila depois do pedido de fim (emissor concorrente)."""
        while True:
            try:
                record = self.queue.get_nowait()
            except queue.Empty:
                return
            if record is not self._sentinel:
                self.handle(record)
            self.queue.task_done()

    def finish(self) -> None:
        """Conclui um encerramento atrasado: entrega o resto da fila e fecha os destinos."""
        self.drain()
        for handler in self.handlers:
            for action in (handler.flush, handler.close):
                try:
                    action()
                except Exception:
                    self.emit_errors += 1

    def wait_idle(self, timeout: float) -> bool:
        """Espera a fila esvaziar (tudo entregue); devolve False se o prazo acabar antes."""
        pending = self.queue
        with pending.all_tasks_done:
            return pending.all_tasks_done.wait_for(lambda: pending.unfinished_tasks == 0, timeout)

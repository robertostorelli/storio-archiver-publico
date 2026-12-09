"""Destinos do log: arquivo com rotação tolerante, tela (EventBus), terminal e filtro de segredos."""

from __future__ import annotations

import logging
import os
import sys
import time
from collections.abc import Callable
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, Protocol

from storio_archiver.core.events import TOPIC_LOG, EventBus
from storio_archiver.logs.context import current_context
from storio_archiver.logs.formatters import IngestFormatter, record_area, record_message, record_traceback
from storio_archiver.logs.levels import level_name

LOG_EVENT_TYPE = "LOG_LINE"
REDACTION_FAILED = "[texto omitido: falha ao mascarar segredos]"
PENDING_SUFFIX = ".rotating"
PLAIN_TYPES = (bool, int, float, type(None))
MAX_DEPTH = 6


def utf8_safe(text: str) -> str:
    """Troca caractere que o UTF-8 recusa (metade solta de par substituto) pelo escape visível."""
    return text.encode("utf-8", "backslashreplace").decode("utf-8")


class RedactorLike(Protocol):
    """Contrato mínimo do mascarador de segredos (config.redaction.Redactor atende)."""

    def redact(self, text: str) -> str:
        """Devolve o texto com os segredos trocados por "***"."""
        ...


class RedactingFilter(logging.Filter):
    """Mascara segredos em msg, dev, traceback, contexto e campos antes de qualquer destino."""

    def __init__(self, redactor: RedactorLike) -> None:
        """Guarda o mascarador (consultado a cada registro, então segredos novos passam a valer)."""
        super().__init__()
        self.redactor = redactor

    def filter(self, record: logging.LogRecord) -> bool:
        """Reescreve o registro já mascarado e sempre o deixa passar; nunca levanta para quem registrou."""
        try:
            self._redact(record)
        except Exception:
            self._blank(record)
        return True

    def _redact(self, record: logging.LogRecord) -> None:
        """Mascara cada parte do registro; quem veio sem contexto (terceiros) ganha o contexto aqui."""
        record.msg = self._text(record_message(record))
        record.args = None
        if getattr(record, "dev", ""):
            record.dev = self._text(record.dev)
        if record.exc_info and not record.exc_text:
            record.exc_text = logging.Formatter().formatException(record.exc_info)
        if record.exc_text:
            record.exc_text = self._text(record.exc_text)
        if record.stack_info:
            record.stack_info = self._text(record.stack_info)
        if not isinstance(getattr(record, "context", None), dict):
            record.context = current_context()  # antes da máscara: o contexto também pode ter segredo
        for name in ("context", "fields"):
            values = getattr(record, name, None)
            if isinstance(values, dict):
                setattr(record, name, {str(key): self._value(value) for key, value in values.items()})

    def _blank(self, record: logging.LogRecord) -> None:
        """Troca tudo pelo aviso de omissão quando o registro não pôde ser mascarado com segurança."""
        had_traceback = bool(record.exc_info or record.exc_text)
        record.msg, record.args = REDACTION_FAILED, None
        record.dev = REDACTION_FAILED if getattr(record, "dev", "") else ""
        record.exc_text = REDACTION_FAILED if had_traceback else None
        record.stack_info = None
        record.context, record.fields = {}, {}

    def _text(self, text: object) -> str:
        """Mascara um texto; se a conversão ou o mascarador falhar, omite em vez de arriscar vazamento."""
        try:
            return str(self.redactor.redact(str(text)))
        except Exception:
            return REDACTION_FAILED

    def _value(self, value: Any, depth: int = 0) -> Any:
        """Mascara um valor de contexto ou campo; número fica como está e estrutura funda vira texto."""
        if isinstance(value, PLAIN_TYPES):
            return value
        if depth < MAX_DEPTH and isinstance(value, dict):
            return {self._text(key): self._value(item, depth + 1) for key, item in value.items()}
        if depth < MAX_DEPTH and isinstance(value, list | tuple | set | frozenset):
            return [self._value(item, depth + 1) for item in value]
        return self._text(value)


class TolerantRotatingFileHandler(RotatingFileHandler):
    """Arquivo com rotação por tamanho; se a rotação falha, segue no mesmo arquivo sem perder linha."""

    def __init__(
        self,
        filename: str | Path,
        max_bytes: int,
        backup_count: int,
        *,
        retry_seconds: float = 60.0,
        on_failure: Callable[[str, OSError], None] | None = None,
        on_write_failure: Callable[[str, BaseException], None] | None = None,
    ) -> None:
        """Prepara o arquivo (aberto só na 1ª linha); os dois avisos recebem (caminho, erro)."""
        super().__init__(
            str(filename),
            maxBytes=max(0, int(max_bytes)),
            backupCount=max(1, int(backup_count)),
            encoding="utf-8",
            delay=True,
            errors="backslashreplace",
        )
        self.retry_seconds = retry_seconds
        self.on_failure = on_failure
        self.on_write_failure = on_write_failure
        self.rotation_failures = 0
        self.emit_errors = 0
        self._retry_at = 0.0
        self._warned = False
        self._write_warned = False
        self._write_warn_at = 0.0

    def emit(self, record: logging.LogRecord) -> None:
        """Grava a linha; se o arquivo foi apagado ou movido por fora, ele é recriado antes."""
        self._drop_stream_if_gone()
        errors_before = self.emit_errors
        super().emit(record)
        if self.emit_errors == errors_before:
            self._write_warned = False

    def _drop_stream_if_gone(self) -> None:
        """Solta o arquivo aberto quando o caminho sumiu do disco (o legado reabria a cada linha)."""
        if self.stream is None or os.path.exists(self.baseFilename):
            return
        try:
            self.stream.close()
        except OSError:
            self.emit_errors += 1
        self.stream = None  # type: ignore[assignment]

    def shouldRollover(self, record: logging.LogRecord) -> bool:
        """Diz se a linha estouraria o tamanho; depois de uma falha, espera antes de tentar de novo."""
        if self.maxBytes <= 0 or time.monotonic() < self._retry_at:
            return False
        if os.path.exists(self.baseFilename) and not os.path.isfile(self.baseFilename):
            return False
        if self.stream is None:
            self.stream = self._open()
        self.stream.seek(0, 2)
        size = self.stream.tell()
        return size > 0 and size + len(self.format(record)) + 1 >= self.maxBytes

    def doRollover(self) -> None:
        """Gira os arquivos; se falhar, a gravação continua no mesmo arquivo e o aviso sai uma vez."""
        if self.stream:
            self.stream.close()
            self.stream = None  # type: ignore[assignment]
        try:
            self._rotate_files()
        except OSError as exc:
            self._note_failure(exc)
        else:
            self._retry_at = 0.0
            self._warned = False

    def _rotate_files(self) -> None:
        """Tira o arquivo atual do caminho primeiro; só então empurra as cópias antigas."""
        base = self.baseFilename
        pending = base + PENDING_SUFFIX
        if not os.path.exists(pending):
            if not os.path.exists(base):
                return
            os.replace(base, pending)
        self._shift_backups()
        os.replace(pending, f"{base}.1")

    def _shift_backups(self) -> None:
        """Empurra as cópias (.1 → .2 …) só até a primeira vaga; sem vaga, a mais antiga é descartada."""
        base = self.baseFilename
        free = 1
        while free < self.backupCount and os.path.exists(f"{base}.{free}"):
            free += 1
        for index in range(free - 1, 0, -1):
            os.replace(f"{base}.{index}", f"{base}.{index + 1}")

    def _note_failure(self, exc: OSError) -> None:
        """Conta a falha, adia a próxima tentativa e avisa uma única vez por sequência de falhas."""
        self.rotation_failures += 1
        self._retry_at = time.monotonic() + self.retry_seconds
        if self._warned:
            return
        self._warned = True
        if self.on_failure is None:
            return
        try:
            self.on_failure(self.baseFilename, exc)
        except Exception:
            self.emit_errors += 1

    def handleError(self, record: logging.LogRecord) -> None:
        """Conta a falha sem escrever no terminal e avisa uma vez por sequência de falhas de gravação."""
        self.emit_errors += 1
        if self._write_warned or self.on_write_failure is None or time.monotonic() < self._write_warn_at:
            return
        self._write_warned = True
        self._write_warn_at = time.monotonic() + self.retry_seconds
        error = sys.exc_info()[1] or OSError("falha sem detalhe")
        try:
            self.on_write_failure(self.baseFilename, error)
        except Exception:
            self.emit_errors += 1


class EventBusHandler(logging.Handler):
    """Publica cada registro na tela: topic="log", type="LOG_LINE"."""

    def __init__(self, bus: EventBus, formatter: IngestFormatter | None = None) -> None:
        """Liga o destino ao barramento; a linha publicada usa o formato do ingest.log."""
        super().__init__()
        self.bus = bus
        self.emit_errors = 0
        self._ingest = formatter or IngestFormatter()

    def emit(self, record: logging.LogRecord) -> None:
        """Publica o registro no barramento sem nunca deixar um erro subir."""
        try:
            self.bus.publish(LOG_EVENT_TYPE, self.payload(record), topic=TOPIC_LOG)
        except Exception:
            self.handleError(record)

    def payload(self, record: logging.LogRecord) -> dict[str, Any]:
        """Monta os dados do evento: line, level, code, area, msg (e traceback, quando houver)."""
        data: dict[str, Any] = {
            "line": utf8_safe(self._ingest.format_line(record)),
            "level": level_name(record.levelno),
            "code": str(getattr(record, "code", "") or ""),
            "area": record_area(record),
            "msg": utf8_safe(record_message(record)),
        }
        traceback_text = record_traceback(record, self._ingest)
        if traceback_text:
            data["traceback"] = utf8_safe(traceback_text)
        return data

    def handleError(self, record: logging.LogRecord) -> None:
        """Conta a falha em silêncio (o padrão do logging escreveria no terminal)."""
        self.emit_errors += 1


class ConsoleHandler(logging.Handler):
    """Escreve no terminal quando o app roda com console=True (modo CLI ou servidor)."""

    def __init__(self) -> None:
        """Cria o destino do terminal; a saída é procurada a cada linha (pode ter sido trocada)."""
        super().__init__()
        self.emit_errors = 0

    def emit(self, record: logging.LogRecord) -> None:
        """Escreve a linha no terminal; sem terminal (app com janela), não faz nada."""
        # Exceção de arquitetura: este é o ÚNICO ponto fora de app/cli.py que escreve no terminal.
        # O legado imprimia cada linha do log no terminal; aqui o destino é opcional (console=True).
        stream = sys.stdout  # noqa: T20 - exceção justificada no comentário acima
        if stream is None:
            return
        try:
            text = self.format(record) + "\n"
            encoding = getattr(stream, "encoding", None) or "utf-8"
            stream.write(text.encode(encoding, "replace").decode(encoding, "replace"))
            stream.flush()
        except Exception:
            self.handleError(record)

    def handleError(self, record: logging.LogRecord) -> None:
        """Conta a falha em silêncio (terminal fechado ou redirecionado para um arquivo que sumiu)."""
        self.emit_errors += 1

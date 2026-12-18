"""Montagem do log: destinos, fila única, níveis ao vivo e encerramento com flush."""

from __future__ import annotations

import logging
import queue
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from storio_archiver.core.events import EventBus
from storio_archiver.core.paths import AppPaths, ensure_dirs
from storio_archiver.logs.api import ROOT_LOGGER, TRANSCRIPT_LOGGER, get_logger
from storio_archiver.logs.formatters import IngestFormatter, JsonlFormatter, TranscriptFormatter
from storio_archiver.logs.handlers import (
    ConsoleHandler,
    EventBusHandler,
    RedactingFilter,
    RedactorLike,
    TolerantRotatingFileHandler,
)
from storio_archiver.logs.levels import TRACE, level_from_name, level_name, register_levels
from storio_archiver.logs.queueing import AsyncQueueHandler, NameFilter, SafeQueueListener
from storio_archiver.logs.third_party import SshDropFilter

JSONL_NAME = "storio-archiver.jsonl"
TRANSCRIPT_NAME = "p5-transcricao.log"
THIRD_PARTY: tuple[str, ...] = ("paramiko", "gspread", "google", "urllib3", "uvicorn")
DEFAULT_LEVEL = "DEBUG"
SCREEN_LEVEL = "DEBUG"
CONSOLE_LEVEL = "INFO"
MEGABYTE = 1024 * 1024
LEVEL_SWITCH_WAIT = 2.0
SHUTDOWN_WAIT = 10.0


class SettingsLike(Protocol):
    """O que o log lê da configuração (config.model.Settings atende)."""

    @property
    def log_level_ingest(self) -> str:
        """Nível mínimo do ingest.log."""
        ...

    @property
    def log_level_jsonl(self) -> str:
        """Nível mínimo do arquivo JSONL."""
        ...

    @property
    def log_level_transcript(self) -> str:
        """Nível mínimo da transcrição do P5."""
        ...

    @property
    def log_max_mb(self) -> int:
        """Tamanho, em MB, a partir do qual cada arquivo de log é girado."""
        ...

    @property
    def log_backups(self) -> int:
        """Quantas cópias antigas de cada arquivo de log são mantidas."""
        ...


@dataclass
class LoggingRuntime:
    """O log montado nesta execução: destinos por nome, entrada da fila e gravador único."""

    handlers: dict[str, logging.Handler]
    queue_handler: AsyncQueueHandler
    listener: SafeQueueListener
    previous_levels: dict[str, int] = field(default_factory=dict)
    closed: bool = False

    def set_level(self, destination: str, level: str) -> None:
        """Troca na hora o nível de um destino: ingest, jsonl, transcript, console ou screen."""
        handler = self.handlers.get(destination)
        if handler is None:
            raise ValueError(f"Destino de log desconhecido ou desligado: {destination!r}.")
        number = level_from_name(level)
        before, after = level_name(handler.level), level_name(number)
        if before == after:
            return
        self.listener.wait_idle(LEVEL_SWITCH_WAIT)  # o que já estava na fila sai com o nível antigo
        handler.setLevel(number)
        self.apply_logger_levels()
        get_logger("app").info(
            f"Nível de log do destino {destination} alterado de {before} para {after}.",
            code="LOG-LEVEL-CHANGED",
            destination=destination,
            before=before,
            after=after,
        )

    def levels(self) -> dict[str, str]:
        """Devolve o nível atual de cada destino ligado."""
        return {name: level_name(handler.level) for name, handler in self.handlers.items()}

    def flush(self, timeout: float = 5.0) -> bool:
        """Espera a fila esvaziar e descarrega os arquivos; devolve False se o prazo acabar antes."""
        if self.closed:
            return True
        if not self.listener.wait_idle(timeout):
            return False  # um destino está preso (disco lento): não espera a trava dele
        for handler in self.handlers.values():
            _quiet(handler.flush)
        return True

    def shutdown(self) -> None:
        """Para o gravador depois de gravar tudo o que estava na fila e fecha os arquivos."""
        if self.closed:
            return
        self.closed = True
        for name in (ROOT_LOGGER, TRANSCRIPT_LOGGER, *THIRD_PARTY):
            logger = logging.getLogger(name)
            logger.removeHandler(self.queue_handler)
            logger.setLevel(self.previous_levels.get(name, logging.NOTSET))
        logging.getLogger(ROOT_LOGGER).propagate = True
        logging.getLogger(TRANSCRIPT_LOGGER).propagate = True
        _quiet(self.queue_handler.close)
        if not self.listener.stop(SHUTDOWN_WAIT):
            return  # gravador preso em um destino (disco travado): ele fecha os arquivos quando soltar
        for handler in self.handlers.values():
            _quiet(handler.flush)
            _quiet(handler.close)

    def attach(self) -> None:
        """Liga a entrada da fila à árvore do app, à transcrição e aos loggers de terceiros."""
        for name in (ROOT_LOGGER, TRANSCRIPT_LOGGER, *THIRD_PARTY):
            logger = logging.getLogger(name)
            self.previous_levels[name] = logger.level
            logger.addHandler(self.queue_handler)
        root = logging.getLogger(ROOT_LOGGER)
        root.propagate = False
        if not any(isinstance(handler, logging.NullHandler) for handler in root.handlers):
            root.addHandler(logging.NullHandler())
        logging.getLogger(TRANSCRIPT_LOGGER).propagate = False
        self.apply_logger_levels()

    def apply_logger_levels(self) -> None:
        """Ajusta o nível dos loggers ao destino mais detalhado, para descartar cedo o que ninguém quer."""
        app_levels = [handler.level for name, handler in self.handlers.items() if name != "transcript"]
        logging.getLogger(ROOT_LOGGER).setLevel(min(app_levels))
        logging.getLogger(TRANSCRIPT_LOGGER).setLevel(self.handlers["transcript"].level)
        third_party = logging.DEBUG if self.handlers["jsonl"].level <= TRACE else logging.WARNING
        for name in THIRD_PARTY:
            logging.getLogger(name).setLevel(third_party)


def setup_logging(
    paths: AppPaths,
    settings: SettingsLike,
    bus: EventBus | None,
    redactor: RedactorLike,
    console: bool = False,
) -> LoggingRuntime:
    """Monta todos os destinos do log; chamar de novo substitui a montagem anterior, sem duplicar."""
    register_levels()
    _shutdown_previous()
    problems: list[str] = []
    try:
        ensure_dirs(paths)
    except OSError as exc:
        problems.append(f"Não foi possível criar a pasta de logs: {type(exc).__name__}: {exc}")
    handlers = _build_handlers(paths, settings, bus, console, problems)
    log_queue: queue.Queue[logging.LogRecord] = queue.Queue()
    queue_handler = AsyncQueueHandler(log_queue)
    queue_handler.addFilter(SshDropFilter())
    queue_handler.addFilter(RedactingFilter(redactor))
    listener = SafeQueueListener(log_queue, *handlers.values())
    runtime = LoggingRuntime(handlers, queue_handler, listener)
    queue_handler.owner = runtime
    runtime.attach()
    listener.start()
    for problem in problems:
        get_logger("app").warning("Problema ao montar o log.", problem, code="LOG-SETUP-WARN")
    return runtime


def _build_handlers(
    paths: AppPaths, settings: SettingsLike, bus: EventBus | None, console: bool, problems: list[str]
) -> dict[str, logging.Handler]:
    """Cria os destinos na ordem em que o gravador os atende."""
    app_only = NameFilter(include=(ROOT_LOGGER,), exclude=(TRANSCRIPT_LOGGER,))
    handlers: dict[str, logging.Handler] = {
        "ingest": _file_handler(paths.ingest_log, settings, IngestFormatter(), app_only),
        "jsonl": _file_handler(
            paths.logs_dir / JSONL_NAME, settings, JsonlFormatter(), NameFilter(exclude=(TRANSCRIPT_LOGGER,))
        ),
        "transcript": _file_handler(
            paths.logs_dir / TRANSCRIPT_NAME,
            settings,
            TranscriptFormatter(),
            NameFilter(include=(TRANSCRIPT_LOGGER,)),
        ),
    }
    if bus is not None:
        handlers["screen"] = EventBusHandler(bus)
        handlers["screen"].addFilter(app_only)
    if console:
        handlers["console"] = ConsoleHandler()
        handlers["console"].setFormatter(IngestFormatter())
        handlers["console"].addFilter(app_only)
    wanted = {
        "ingest": getattr(settings, "log_level_ingest", DEFAULT_LEVEL),
        "jsonl": getattr(settings, "log_level_jsonl", DEFAULT_LEVEL),
        "transcript": getattr(settings, "log_level_transcript", DEFAULT_LEVEL),
        "screen": SCREEN_LEVEL,
        "console": CONSOLE_LEVEL,
    }
    for name, handler in handlers.items():
        handler.setLevel(_safe_level(name, wanted[name], problems))
    return handlers


def _file_handler(
    path: Path, settings: SettingsLike, formatter: logging.Formatter, name_filter: NameFilter
) -> TolerantRotatingFileHandler:
    """Cria um destino de arquivo com rotação por tamanho e retenção vindas da configuração."""
    max_mb = max(1, _as_int(getattr(settings, "log_max_mb", 10), 10))
    backups = max(1, _as_int(getattr(settings, "log_backups", 10), 10))
    handler = TolerantRotatingFileHandler(
        path, max_mb * MEGABYTE, backups, on_failure=warn_rotation, on_write_failure=warn_write
    )
    handler.setFormatter(formatter)
    handler.addFilter(name_filter)
    return handler


def warn_rotation(path: str, exc: OSError) -> None:
    """Avisa (uma vez por sequência de falhas) que um arquivo de log não pôde ser girado."""
    get_logger("app").warning(
        "Não foi possível girar um arquivo de log; a gravação continua no mesmo arquivo.",
        f"arquivo={path} erro={type(exc).__name__}: {exc}",
        code="LOG-ROTATE-FAIL",
    )


def warn_write(path: str, exc: BaseException) -> None:
    """Avisa pelos outros destinos (uma vez por sequência de falhas) que um arquivo não é gravado."""
    get_logger("app").warning(
        "Não foi possível gravar em um arquivo de log; as linhas deste destino estão sendo perdidas.",
        f"arquivo={path} erro={type(exc).__name__}: {exc}",
        code="LOG-WRITE-FAIL",
    )


def _safe_level(destination: str, name: object, problems: list[str]) -> int:
    """Converte o nível configurado; valor inválido vira DEBUG e entra na lista de avisos."""
    try:
        return level_from_name(str(name))
    except ValueError:
        problems.append(f"Nível inválido para o destino {destination}: {name!r}; usando {DEFAULT_LEVEL}.")
        return level_from_name(DEFAULT_LEVEL)


def _as_int(value: object, default: int) -> int:
    """Converte para inteiro; valor que não é número vira o padrão."""
    try:
        return int(value)  # type: ignore[call-overload]
    except (TypeError, ValueError):
        return default


def _quiet(action: Callable[[], object]) -> None:
    """Chama uma ação de encerramento (flush, close) sem deixar erro de disco subir."""
    try:
        action()
    except Exception:
        return


def _shutdown_previous() -> None:
    """Encerra a montagem anterior, se houver, para que um novo setup não duplique destinos."""
    root = logging.getLogger(ROOT_LOGGER)
    for handler in list(root.handlers):
        if not isinstance(handler, AsyncQueueHandler):
            continue
        owner = handler.owner
        if isinstance(owner, LoggingRuntime):
            owner.shutdown()
        root.removeHandler(handler)

"""Histórico do ingest.log para a página Log e o .zip de suporte (mascarado, sem config.ini nem chave)."""

from __future__ import annotations

import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

from storio_archiver.config.model import Settings
from storio_archiver.logs.api import get_logger
from storio_archiver.services import log_history, log_support

LOG_AREA = "services"
PAGE_SIZE = 500
FLUSH_SECONDS = 5.0
MODIFIED_FORMAT = "%Y-%m-%dT%H:%M:%S"


class PathsLike(Protocol):
    """Os caminhos do app como o serviço de log os enxerga (core.paths.AppPaths atende)."""

    logs_dir: Path
    ingest_log: Path


class StoreLike(Protocol):
    """A configuração viva (config.store.ConfigStore atende)."""

    def current(self) -> Settings:
        """Devolve o instantâneo atual da configuração."""
        ...


class ClockLike(Protocol):
    """O relógio do app (core.clock.Clock atende)."""

    def now(self) -> datetime:
        """Devolve a hora local atual."""
        ...


class RedactorLike(Protocol):
    """O mascarador de segredos (config.redaction.Redactor atende)."""

    def redact(self, text: str) -> str:
        """Devolve o texto com os segredos mascarados."""
        ...


class LoggingLike(Protocol):
    """O log montado nesta execução (logs.setup.LoggingRuntime atende)."""

    def flush(self, timeout: float = 5.0) -> bool:
        """Espera a fila esvaziar e descarrega os arquivos."""
        ...


class ServiceRuntime(Protocol):
    """O runtime do app como o serviço de log o enxerga (app.bootstrap.Runtime atende)."""

    version: str
    paths: PathsLike
    store: StoreLike
    clock: ClockLike
    redactor: RedactorLike
    logging: LoggingLike
    mode: str


def file_view(index: int, path: Path) -> dict[str, Any]:
    """Descreve um arquivo de log para a lista da página: só o nome, nunca o caminho."""
    try:
        stat = path.stat()
    except OSError:
        return {"index": index, "name": path.name, "size": 0, "modified": ""}
    modified = datetime.fromtimestamp(stat.st_mtime).strftime(MODIFIED_FORMAT)
    return {"index": index, "name": path.name, "size": int(stat.st_size), "modified": modified}


def as_index(value: object, count: int) -> int:
    """Confere o índice do arquivo: fora da lista (ou que não é número) vale 0, o arquivo atual."""
    try:
        index = int(value)  # type: ignore[call-overload]
    except (TypeError, ValueError):
        return 0
    return index if 0 <= index < count else 0


class LogService:
    """Lê o histórico do ingest.log em páginas e monta o .zip que a pessoa manda para o suporte."""

    def __init__(self, runtime: ServiceRuntime) -> None:
        """Guarda o runtime; não abre nenhum arquivo."""
        self._runtime = runtime
        self._zip_lock = threading.Lock()

    def files(self) -> list[dict[str, Any]]:
        """Lista o ingest.log (índice 0) e as cópias giradas: [{"index", "name", "size", "modified"}]."""
        paths = log_history.log_files(self._runtime.paths.ingest_log)
        return [file_view(index, path) for index, path in enumerate(paths)]

    def history(self, file_index: int = 0, level: str = "", query: str = "", page: int = 1) -> dict[str, Any]:
        """Devolve uma página de 500 linhas do arquivo escolhido, as mais novas primeiro; nunca levanta."""
        paths = log_history.log_files(self._runtime.paths.ingest_log)
        index = as_index(file_index, len(paths))
        chosen = log_history.make_filter(level, query, bool(self._runtime.store.current().debug))
        result = log_history.read_page(paths[index], chosen, page, PAGE_SIZE, self._runtime.redactor.redact)
        result.update({"file_index": index, "level": chosen.level, "query": (query or "").strip()})
        return result

    def full_text(self, file_index: int = 0) -> str:
        """Devolve o arquivo de log escolhido inteiro, mascarado (o que o botão Copiar log copia)."""
        self._runtime.logging.flush(FLUSH_SECONDS)
        paths = log_history.log_files(self._runtime.paths.ingest_log)
        path = paths[as_index(file_index, len(paths))]
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""
        return self._runtime.redactor.redact(text)

    def support_zip(self, origin: str = "") -> tuple[str, Path]:
        """Grava em disco o .zip de suporte (só o último fica) e devolve (nome sugerido, arquivo)."""
        with self._zip_lock:  # dois pedidos juntos não apagam nem sobrescrevem o zip um do outro
            return self._build_zip(origin)

    def _build_zip(self, origin: str) -> tuple[str, Path]:
        """Monta o .zip de suporte (chamar com a trava)."""
        runtime = self._runtime
        runtime.logging.flush(FLUSH_SECONDS)
        folder = runtime.paths.logs_dir / log_support.SUPPORT_DIR
        folder.mkdir(parents=True, exist_ok=True)
        log_support.clear_old(folder)
        name = log_support.zip_name(runtime.clock.now())
        redact = runtime.redactor.redact
        texts = {
            log_support.CONFIG_ENTRY: log_support.config_text(runtime.store.current().masked(), redact),
            log_support.VERSION_ENTRY: log_support.version_text(runtime.version, runtime.mode),
        }
        logs = log_support.log_entries(runtime.paths.ingest_log, runtime.paths.logs_dir)
        added = log_support.write_zip(folder / name, logs, texts, redact)
        dev = f"origem='{origin}' arquivos={len(added)} bytes={(folder / name).stat().st_size}"
        get_logger(LOG_AREA).info("Arquivo de suporte gerado.", dev, code="SVC-SUPPORT-ZIP", files=len(added))
        return name, folder / name

"""Raiz de composição: monta caminhos, configuração, eventos, log e o que mais o app usa."""

from __future__ import annotations

import logging
import os
import platform
import secrets
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from storio_archiver import __version__
from storio_archiver.app.heartbeat import Heartbeat
from storio_archiver.config.loader import load_dotenv_into
from storio_archiver.config.model import Settings
from storio_archiver.config.redaction import Redactor, add_settings_secrets, redactor_for
from storio_archiver.config.store import ConfigStore
from storio_archiver.core.clock import Clock, SystemClock
from storio_archiver.core.events import EventBus
from storio_archiver.core.paths import AppPaths, build_paths, ensure_dirs
from storio_archiver.core.stop import StopToken
from storio_archiver.logs.api import get_logger
from storio_archiver.logs.setup import LoggingRuntime, setup_logging
from storio_archiver.p5.tracker import P5Tracker


@dataclass
class Runtime:
    """Tudo o que o app montou para esta execução."""

    version: str
    paths: AppPaths
    store: ConfigStore
    bus: EventBus
    clock: Clock
    stop: StopToken
    redactor: Redactor
    logging: LoggingRuntime
    local_token: str
    mode: str
    heartbeat: Heartbeat
    env: dict[str, str]
    tracker: P5Tracker
    services: Any = None  # services.hub.Services, posto por app/wiring.py


def build_runtime(
    mode: str,
    data_dir: str | None = None,
    env: Mapping[str, str] | None = None,
    console: bool = False,
    argv: list[str] | None = None,
) -> Runtime:
    """Monta o runtime completo e registra o cabeçalho da sessão no log."""
    environ = dict(env if env is not None else os.environ)
    paths = build_paths(data_dir, environ)
    ensure_dirs(paths)
    load_dotenv_into(environ, paths)
    clock = SystemClock()
    bus = EventBus(clock)
    store, early = load_store_quietly(paths, environ)
    redactor = redactor_for(store.current())
    runtime = Runtime(
        version=__version__,
        paths=paths,
        store=store,
        bus=bus,
        clock=clock,
        stop=StopToken(),
        redactor=redactor,
        logging=setup_logging(paths, store.current(), bus, redactor, console=console),
        local_token=secrets.token_urlsafe(32),
        mode=mode,
        heartbeat=Heartbeat(bus, clock),
        env=environ,
        tracker=P5Tracker(clock),
    )
    redactor.add(runtime.local_token)
    store.subscribe(SecretsUpdater(runtime.redactor))
    log_session_header(runtime, argv or [], config_failed=early.failed())
    early.replay()
    return runtime


class EarlyRecords(logging.Handler):
    """Guarda os registros feitos antes de o log existir, para reemiti-los quando ele estiver ligado."""

    def __init__(self) -> None:
        """Começa sem nenhum registro guardado."""
        super().__init__()
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        """Guarda o registro em vez de gravá-lo."""
        self.records.append(record)

    def failed(self) -> bool:
        """Diz se algum registro guardado é de erro (a leitura do config.ini falhou)."""
        return any(record.levelno >= logging.ERROR for record in self.records)

    def replay(self) -> None:
        """Entrega os registros guardados ao log já ligado, na ordem em que foram feitos."""
        records, self.records = self.records, []
        for record in records:
            logging.getLogger(record.name).handle(record)


def load_store_quietly(paths: AppPaths, environ: Mapping[str, str]) -> tuple[ConfigStore, EarlyRecords]:
    """Lê a configuração antes de o log existir e devolve os registros dessa leitura para reemitir depois."""
    root = logging.getLogger("storio.archiver")
    early = EarlyRecords()
    level = root.level
    root.addHandler(early)
    root.setLevel(logging.DEBUG)  # sem isto o logging ainda descarta as linhas INFO da leitura
    try:
        return ConfigStore(paths, environ), early
    finally:
        root.setLevel(level)
        root.removeHandler(early)


class SecretsUpdater:
    """Mantém o mascarador em dia quando a configuração muda (senha nova entra na máscara)."""

    def __init__(self, redactor: Redactor) -> None:
        """Guarda o mascarador que será atualizado."""
        self._redactor = redactor

    def __call__(self, before: Settings, after: Settings) -> None:
        """Acrescenta os segredos da configuração nova ao mascarador."""
        add_settings_secrets(self._redactor, after)


def log_session_header(runtime: Runtime, argv: list[str], config_failed: bool = False) -> None:
    """Registra o cabeçalho da sessão: versão, sistema, pasta de dados, modo e configuração mascarada."""
    log = get_logger("app")
    settings = runtime.store.current()
    system = f"{platform.system()} {platform.release()} ({platform.machine()})"
    log.info(
        f"Storio-Archiver {runtime.version} aberto (modo: {runtime.mode}).",
        f"sistema={system}, python={platform.python_version()}, congelado={getattr(sys, 'frozen', False)}, "
        f"pasta_de_dados='{runtime.paths.data_dir}', portatil={runtime.paths.portable}, args={argv}",
        code="APP-START",
    )
    if config_failed:
        log.warning(
            "Configuração ilegível. O app está usando os valores padrão.",
            f"arquivo='{runtime.paths.config_file}'",
            code="CONFIG-UNREADABLE",
        )
    elif settings.config_exists:
        log.info(
            "Configuração lida.",
            f"arquivo='{runtime.paths.config_file}', config={settings.masked()}",
            code="CONFIG-LOADED",
        )
    else:
        log.warning(
            "Configuração não encontrada. O app está usando os valores padrão.",
            f"esperado_em='{runtime.paths.config_file}'",
            code="CONFIG-MISSING",
        )


def shutdown_runtime(runtime: Runtime) -> None:
    """Para o batimento, registra o encerramento e fecha o log com tudo gravado."""
    runtime.heartbeat.stop()
    get_logger("app").info("Storio-Archiver encerrado.", f"modo={runtime.mode}", code="APP-STOP")
    runtime.logging.shutdown()

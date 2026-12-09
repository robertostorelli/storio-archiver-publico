"""Apoio dos testes da área C do M2: runtime sintético, log falso, captura de registros e eventos."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from storio_archiver.config.redaction import Redactor, redactor_for
from storio_archiver.config.store import ConfigStore
from storio_archiver.core.clock import FakeClock
from storio_archiver.core.events import Event, EventBus
from storio_archiver.core.paths import AppPaths
from storio_archiver.logs.levels import TRACE, register_levels
from storio_archiver.p5.tracker import P5Tracker

SENHA_P5 = "senha-p5-sintetica"
SENHA_SSH = "senha-ssh-sintetica"
ID_PLANILHA = "ID-FALSO-PLANILHA-0123456789"
CONFIG = (
    "[General]\ndebug = {debug}\n\n"
    "[P5]\nip = 192.0.2.1\nuser = operador\npassword = " + SENHA_P5 + "\nvolume = /Volumes/acervo\n\n"
    "[SSH]\nuse_ssh = {ssh}\nssh_host = 192.0.2.9\nssh_user = fita\nssh_password = " + SENHA_SSH + "\n\n"
    "[GoogleSheets]\nID = " + ID_PLANILHA + "\nPage = Aba de teste\nprocessar_Logado = false\n\n"
    "[Scheduler]\nscheduler_enabled = false\nscheduler_start = 21:00\nscheduler_end = 06:00\n"
)
INICIO = datetime(2026, 11, 28, 21, 0, 5)


def make_paths(root: Path) -> AppPaths:
    """Monta os caminhos do app dentro da pasta temporária do teste."""
    return AppPaths(
        root, root / "logs", root, root / "config.ini", root / "ingest.log", root / ".lock", False
    )


def write_config(root: Path, debug: bool = False, ssh: bool = False, extra: str = "") -> Path:
    """Grava um config.ini sintético e devolve o caminho dele."""
    text = CONFIG.format(debug=str(debug).lower(), ssh=str(ssh).lower()) + extra
    path = root / "config.ini"
    path.write_bytes(text.encode("utf-8"))
    return path


class FakeLogging:
    """Log falso do runtime: guarda os níveis por destino e anota trocas e descargas."""

    def __init__(self) -> None:
        """Começa com os quatro destinos em DEBUG."""
        self.current = {"ingest": "DEBUG", "jsonl": "DEBUG", "transcript": "DEBUG", "screen": "DEBUG"}
        self.changes: list[tuple[str, str]] = []
        self.flushes: list[float] = []

    def levels(self) -> dict[str, str]:
        """Devolve o nível de cada destino."""
        return dict(self.current)

    def set_level(self, destination: str, level: str) -> None:
        """Troca o nível e anota a troca; destino desconhecido levanta, como o log real."""
        if destination not in self.current:
            raise ValueError(destination)
        self.changes.append((destination, level))
        self.current[destination] = level

    def flush(self, timeout: float = 5.0) -> bool:
        """Anota o prazo pedido e diz que descarregou."""
        self.flushes.append(timeout)
        return True


@dataclass
class FakeRuntime:
    """Runtime sintético com os campos que os serviços da área C leem."""

    paths: AppPaths
    store: ConfigStore
    clock: FakeClock
    bus: EventBus
    redactor: Redactor
    tracker: P5Tracker
    logging: FakeLogging = field(default_factory=FakeLogging)
    mode: str = "window"
    version: str = "0.0.0-teste"
    env: dict[str, str] = field(default_factory=dict)


def make_runtime(root: Path, *, config: bool = True, mode: str = "window", **options: Any) -> FakeRuntime:
    """Monta o runtime: ConfigStore real sobre um config.ini sintético (ou sem ele) e relógio falso."""
    if config:
        write_config(root, **options)
    paths = make_paths(root)
    clock = FakeClock(INICIO)
    store = ConfigStore(paths, {})
    return FakeRuntime(
        paths, store, clock, EventBus(clock), redactor_for(store.current()), P5Tracker(clock), mode=mode
    )


class Records(logging.Handler):
    """Guarda os registros de log feitos durante um teste."""

    def __init__(self) -> None:
        """Começa vazio e aceita todos os níveis."""
        super().__init__(level=TRACE)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        """Guarda o registro."""
        self.records.append(record)

    def messages(self, code: str = "") -> list[str]:
        """Devolve as mensagens (só as do código dado, se houver)."""
        return [r.getMessage() for r in self.records if not code or getattr(r, "code", "") == code]

    def codes(self) -> list[str]:
        """Devolve os códigos registrados, na ordem."""
        return [getattr(r, "code", "") for r in self.records if getattr(r, "code", "")]

    def of(self, code: str) -> list[logging.LogRecord]:
        """Devolve os registros de um código."""
        return [r for r in self.records if getattr(r, "code", "") == code]

    def everything(self) -> str:
        """Junta tudo o que foi registrado (mensagem, detalhe e traceback) para procurar segredos."""
        parts: list[str] = []
        for record in self.records:
            parts.extend([record.getMessage(), str(getattr(record, "dev", "")), str(record.exc_info or "")])
        return "\n".join(parts)


@contextmanager
def captured_logs() -> Iterator[Records]:
    """Liga um coletor ao logger do app durante o bloco e devolve o que foi registrado."""
    register_levels()
    logger = logging.getLogger("storio.archiver")
    handler = Records()
    before = logger.level
    logger.addHandler(handler)
    logger.setLevel(TRACE)
    try:
        yield handler
    finally:
        logger.removeHandler(handler)
        logger.setLevel(before)


class Published:
    """Assina o barramento e guarda os eventos publicados."""

    def __init__(self, bus: EventBus) -> None:
        """Começa a guardar tudo o que for publicado a partir de agora."""
        self.events: list[Event] = []
        self.cancel = bus.subscribe(self.events.append)

    def settings(self) -> list[dict[str, Any]]:
        """Devolve o retrato de cada evento SETTINGS, na ordem."""
        return [event.data["settings"] for event in self.events if event.type == "SETTINGS"]

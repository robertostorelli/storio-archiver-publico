"""Formato do que os serviços recebem do app (runtime, fábricas e trava de suspensão), visto por Protocol."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any, Protocol

from storio_archiver.archive.deps import FlowDeps
from storio_archiver.config.model import Settings
from storio_archiver.config.redaction import Redactor
from storio_archiver.config.store import ConfigStore
from storio_archiver.core.clock import Clock
from storio_archiver.core.events import EventBus
from storio_archiver.core.paths import AppPaths
from storio_archiver.core.stop import StopToken
from storio_archiver.logs.setup import LoggingRuntime
from storio_archiver.p5.client import P5Client
from storio_archiver.p5.tracker import P5Tracker
from storio_archiver.scanner.service import FolderScanner
from storio_archiver.sheets.client import SheetClient

ScanCallback = Callable[[int, int], None]


class ServiceRuntime(Protocol):
    """O runtime do app como os serviços o enxergam (app.bootstrap.Runtime atende)."""

    version: str
    paths: AppPaths
    store: ConfigStore
    bus: EventBus
    clock: Clock
    stop: StopToken  # a parada do FLUXO (a mesma que vai no FlowDeps)
    redactor: Redactor
    logging: LoggingRuntime
    mode: str  # "window" | "server" | "cli"
    env: Mapping[str, str]
    tracker: P5Tracker


class FactoriesLike(Protocol):
    """As fábricas do app como os serviços as enxergam (app.factories.AppFactories atende)."""

    def reader_factory(self, settings: Settings) -> SheetClient:
        """Cria o leitor da planilha com a configuração dada."""
        ...

    def writer_factory(self, p5_config: dict[str, Any], dry_run: bool) -> P5Client:
        """Cria um cliente P5 novo."""
        ...

    def local_info(
        self, path_str: str, dry_run: bool, scan_callback: ScanCallback | None = None
    ) -> tuple[bool, int, int, str]:
        """Lê a pasta local: (ok, bytes, arquivos, mensagem)."""
        ...

    def flow_deps(self) -> FlowDeps:
        """Monta as dependências do fluxo de gravação."""
        ...

    def scanner(self, writer: P5Client | None, dry_run: bool) -> FolderScanner:
        """Cria a varredura com o cliente P5 dado."""
        ...

    def non_interactive(self) -> FactoriesLike:
        """Devolve as mesmas fábricas sem permissão para abrir o OAuth no navegador."""
        ...


class AwakeLike(Protocol):
    """Quem mantém o computador acordado durante o fluxo (core.awake.AwakeGuard atende)."""

    def acquire(self, reason: str) -> bool:
        """Pede para o sistema não suspender; devolve False se não conseguiu."""
        ...

    def release(self) -> None:
        """Devolve o pedido feito em acquire."""
        ...

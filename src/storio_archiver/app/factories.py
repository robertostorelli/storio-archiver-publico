"""Fábricas reais do app, a partir do runtime: leitor da planilha, cliente P5, leitura local e varredura.

A linha de comando usa estas fábricas agora e a interface vai usá-las no M2. Tudo o que conversa com o P5
recebe o MESMO rastreador (`P5Tracker`), como no legado, em que ele era global: sem isso o Monitor P5 não
enxerga o fluxo e a varredura juntos.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import Any

from storio_archiver.app.bootstrap import Runtime
from storio_archiver.archive import factories as archive_factories
from storio_archiver.archive.deps import FlowDeps
from storio_archiver.config.model import Settings
from storio_archiver.logs.api import get_logger
from storio_archiver.p5.client import P5Client
from storio_archiver.p5.tracker import P5Tracker
from storio_archiver.scanner.deps import ScanDeps
from storio_archiver.scanner.service import FolderScanner
from storio_archiver.sheets.client import SheetClient

LOG_AREA = "app"
ScanCallback = Callable[[int, int], None]


@dataclass(frozen=True)
class AppFactories:
    """Fábricas ligadas a um runtime: um só rastreador P5 e um só ambiente para tudo o que for criado."""

    runtime: Runtime
    tracker: P5Tracker
    env: Mapping[str, str]
    allow_interactive: bool = True

    def reader_factory(self, settings: Settings) -> SheetClient:
        """Cria o leitor da planilha com ID, aba e credenciais da configuração dada (como o legado)."""
        reader = archive_factories.make_reader(
            settings, env=self.env, clock=self.runtime.clock, allow_interactive=self.allow_interactive
        )
        dev = f"aba='{settings.spreadsheet_page}', interativo={self.allow_interactive}"
        get_logger(LOG_AREA).debug("Leitor da planilha criado.", dev, code="APP-FACTORY-READER")
        return reader

    def writer_factory(self, p5_config: dict[str, Any], dry_run: bool) -> P5Client:
        """Cria um cliente P5 novo com as dependências reais e o rastreador compartilhado."""
        writer = archive_factories.make_writer(
            p5_config, dry_run, clock=self.runtime.clock, tracker=self.tracker, env=self.env
        )
        dev = f"dry_run={dry_run}, use_ssh={p5_config.get('use_ssh')}, rastreador={id(self.tracker):#x}"
        get_logger(LOG_AREA).debug("Cliente P5 criado.", dev, code="APP-FACTORY-WRITER")
        return writer

    def local_info(
        self, path_str: str, dry_run: bool, scan_callback: ScanCallback | None = None
    ) -> tuple[bool, int, int, str]:
        """Lê a pasta local (tamanho e arquivos) com o relógio do runtime e o mapa de unidades atual."""
        path_map = self.runtime.store.current().path_map
        read = archive_factories.local_info(self.runtime.clock, path_map)
        return read(path_str, dry_run, scan_callback)

    def flow_deps(self) -> FlowDeps:
        """Monta o FlowDeps real do fluxo de gravação (configuração viva, relógio, parada e fábricas)."""
        runtime = self.runtime
        deps = archive_factories.build_flow_deps(
            runtime.store,
            runtime.clock,
            runtime.stop,
            self.tracker,
            self.env,
            config_path=runtime.paths.config_file,
            allow_interactive=self.allow_interactive,
        )
        dev = f"config='{runtime.paths.config_file}', rastreador={id(self.tracker):#x}"
        get_logger(LOG_AREA).debug("Dependências do fluxo montadas.", dev, code="APP-FACTORY-FLOW")
        return deps

    def scanner(self, writer: P5Client | None, dry_run: bool) -> FolderScanner:
        """Cria a varredura com o cliente P5 dado, o relógio, o rastreador e o mapa de unidades."""
        settings = self.runtime.store.current()
        deps = ScanDeps(
            clock=self.runtime.clock,
            tracker=self.tracker,
            path_map=settings.path_map,
            volume=settings.p5_volume,
        )
        dev = f"dry_run={dry_run}, com_cliente={writer is not None}, unidades={len(settings.path_map)}"
        get_logger(LOG_AREA).debug("Varredura criada.", dev, code="APP-FACTORY-SCANNER")
        return FolderScanner(writer=writer, dry_run=dry_run, deps=deps)

    def non_interactive(self) -> AppFactories:
        """Devolve as mesmas fábricas (rastreador, ambiente e runtime) sem permissão para abrir o OAuth."""
        return replace(self, allow_interactive=False)


def runtime_env(runtime: Runtime) -> Mapping[str, str]:
    """Devolve o ambiente do runtime: o do processo mais o .env da pasta de dados (sem sobrescrever)."""
    return runtime.env


def runtime_tracker(runtime: Runtime) -> P5Tracker:
    """Devolve o rastreador P5 do runtime: um só por execução, visto pelo fluxo e pela varredura."""
    return runtime.tracker


def build_factories(
    runtime: Runtime,
    *,
    tracker: P5Tracker | None = None,
    env: Mapping[str, str] | None = None,
    allow_interactive: bool = True,
) -> AppFactories:
    """Monta as fábricas do app UMA vez por execução (quem monta guarda e reaproveita o resultado)."""
    made = AppFactories(
        runtime=runtime,
        tracker=tracker if tracker is not None else runtime_tracker(runtime),
        env=env if env is not None else runtime_env(runtime),
        allow_interactive=allow_interactive,
    )
    dev = f"modo={runtime.mode}, rastreador={id(made.tracker):#x}, interativo={allow_interactive}"
    get_logger(LOG_AREA).debug("Fábricas do app montadas.", dev, code="APP-FACTORIES")
    return made


def build_flow_deps(runtime: Runtime, made: AppFactories | None = None) -> FlowDeps:
    """Monta o FlowDeps real a partir do runtime (com as fábricas dadas ou com fábricas novas)."""
    return (made if made is not None else build_factories(runtime)).flow_deps()


def build_scanner(
    runtime: Runtime, writer: P5Client | None, dry_run: bool, made: AppFactories | None = None
) -> FolderScanner:
    """Cria a varredura a partir do runtime (com as fábricas dadas ou com fábricas novas)."""
    return (made if made is not None else build_factories(runtime)).scanner(writer, dry_run)

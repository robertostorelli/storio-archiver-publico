"""Fábricas reais do fluxo: leitor da planilha, cliente P5 e leitura local, prontos para o FlowDeps."""

from __future__ import annotations

from collections.abc import Mapping
from functools import partial
from pathlib import Path
from typing import Any

from storio_archiver.archive.deps import FlowDeps, LocalInfo, ReaderFactory, WriterFactory
from storio_archiver.archive.local_scan import get_local_folder_info
from storio_archiver.config.model import Settings
from storio_archiver.config.store import ConfigStore
from storio_archiver.core.clock import Clock
from storio_archiver.core.stop import StopToken
from storio_archiver.p5.client import P5Client, P5Deps
from storio_archiver.p5.tracker import P5Tracker
from storio_archiver.sheets.client import SheetClient, SheetDeps


def make_reader(
    settings: Settings, *, env: Mapping[str, str], clock: Clock, allow_interactive: bool = True
) -> SheetClient:
    """Cria o leitor da planilha como o legado (ID, aba e credenciais lidos da configuração na hora)."""
    deps = SheetDeps(env=env, clock=clock, allow_interactive=allow_interactive)
    return SheetClient(
        settings.spreadsheet_id, settings.spreadsheet_page, settings.google_creds_path, deps=deps
    )


def make_writer(
    p5_config: dict[str, Any], dry_run: bool, *, clock: Clock, tracker: P5Tracker, env: Mapping[str, str]
) -> P5Client:
    """Cria o cliente P5 do ciclo com o rastreador COMPARTILHADO (o mesmo que o Monitor P5 lê)."""
    return P5Client(p5_config, dry_run, deps=P5Deps(clock=clock, tracker=tracker, env=env))


def reader_factory(env: Mapping[str, str], clock: Clock, allow_interactive: bool = True) -> ReaderFactory:
    """Devolve a fábrica de leitores da planilha para o FlowDeps."""
    return partial(make_reader, env=env, clock=clock, allow_interactive=allow_interactive)


def writer_factory(clock: Clock, tracker: P5Tracker, env: Mapping[str, str]) -> WriterFactory:
    """Devolve a fábrica de clientes P5 para o FlowDeps (um cliente novo por ciclo, mesmo rastreador)."""
    return partial(make_writer, clock=clock, tracker=tracker, env=env)


def local_info(clock: Clock, path_map: Mapping[str, str] | None = None) -> LocalInfo:
    """Devolve a leitura local para o FlowDeps, já com o relógio e o mapa de unidades."""
    return partial(get_local_folder_info, clock=clock, path_map=path_map)


def build_flow_deps(
    store: ConfigStore,
    clock: Clock,
    stop: StopToken,
    tracker: P5Tracker,
    env: Mapping[str, str],
    config_path: str | Path | None = None,
    allow_interactive: bool = True,
) -> FlowDeps:
    """Monta o FlowDeps real: configuração viva, relógio, parada e as três fábricas acima."""
    return FlowDeps(
        store=store,
        clock=clock,
        stop=stop,
        reader_factory=reader_factory(env, clock, allow_interactive),
        writer_factory=writer_factory(clock, tracker, env),
        local_info=local_info(clock, store.current().path_map),
        config_path=config_path,
    )

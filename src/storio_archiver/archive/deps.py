"""Dependências injetáveis do fluxo de gravação: configuração viva, relógio, parada e fábricas."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from storio_archiver.config.model import Settings
from storio_archiver.config.store import ConfigStore
from storio_archiver.core.clock import Clock
from storio_archiver.core.stop import StopToken
from storio_archiver.p5.client import P5Client
from storio_archiver.sheets.client import SheetClient

ReaderFactory = Callable[[Settings], SheetClient]
WriterFactory = Callable[[dict[str, Any], bool], P5Client]
LocalInfo = Callable[..., tuple[bool, int, int, str]]


@dataclass
class FlowDeps:
    """Tudo o que o fluxo usa do mundo de fora; cada ciclo pede um leitor e um cliente P5 novos."""

    store: ConfigStore  # lido AO VIVO (store.current()) nos mesmos pontos em que o legado lê config.*
    clock: Clock
    stop: StopToken
    reader_factory: ReaderFactory
    writer_factory: WriterFactory
    local_info: LocalInfo  # chamado como get_local_folder_info(caminho, dry_run, scan_callback)
    config_path: str | Path | None = None  # o config.ini em uso (vai para o log, como config.CONFIG_INI_PATH)


def config_path_text(deps: FlowDeps) -> str:
    """Devolve o caminho do config.ini para o log; sem o campo, usa o que a configuração viva conhece."""
    if deps.config_path is not None:
        return str(deps.config_path)
    public = getattr(deps.store, "config_file", None)
    if public is not None:
        return str(public)
    # O ConfigStore ainda não publica o caminho; sem isto a linha herdada do legado perderia o valor.
    paths = getattr(deps.store, "_paths", None)
    return str(getattr(paths, "config_file", ""))

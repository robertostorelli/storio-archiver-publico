"""Dependências injetáveis da varredura: relógio, rastreador, mapa de unidades, disco e pool de threads."""

from __future__ import annotations

import concurrent.futures
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from storio_archiver.core.clock import Clock, SystemClock
from storio_archiver.core.winpath import to_local
from storio_archiver.p5.pathmap import DEFAULT_VOLUME
from storio_archiver.p5.tracker import P5Tracker


@dataclass
class ScanDeps:
    """Tudo o que a varredura usa do mundo de fora; os padrões são os reais."""

    clock: Clock = field(default_factory=SystemClock)
    tracker: P5Tracker = None  # type: ignore[assignment]  # só vale sem writer; None vira um rastreador novo
    path_map: Mapping[str, str] = field(default_factory=dict)  # {"Y:": "/Volumes/x"}; ignorado no Windows
    volume: str = DEFAULT_VOLUME  # config.P5_VOLUME do legado: só usado quando não há writer
    os_name: str = os.name
    path_factory: Callable[[str], Path] = Path  # listagem de raiz e categoria (exists, is_dir, iterdir)
    isdir: Callable[[str], bool] = os.path.isdir  # medição de tamanho
    scandir: Callable[[str], Any] = os.scandir
    executor_factory: Callable[..., Any] = concurrent.futures.ThreadPoolExecutor
    from_timestamp: Callable[[float], datetime] = datetime.fromtimestamp  # btime do P5 na hora local

    def __post_init__(self) -> None:
        """Cria o rastreador com o relógio injetado quando nenhum foi informado."""
        if self.tracker is None:
            self.tracker = P5Tracker(self.clock)

    def local(self, path: str) -> str:
        """Devolve o caminho usado para acessar o disco (o próprio no Windows; fora dele, com o mapa)."""
        return to_local(path, self.path_map, self.os_name)

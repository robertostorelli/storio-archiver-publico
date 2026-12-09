"""Dependências injetáveis do cliente P5: relógio, rastreador, ambiente, processo, SSH e encoding."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from storio_archiver.core.clock import Clock, SystemClock
from storio_archiver.p5.tracker import P5Tracker


def _process_env() -> Mapping[str, str]:
    """Devolve o ambiente do processo (lido na hora, como o os.getenv do legado)."""
    return os.environ


@dataclass
class P5Deps:
    """Tudo o que o cliente P5 usa do mundo de fora; os padrões são os reais."""

    clock: Clock = field(default_factory=SystemClock)
    tracker: P5Tracker = None  # type: ignore[assignment]  # None vira um rastreador novo com o mesmo relógio
    env: Mapping[str, str] = field(default_factory=_process_env)
    runner: Callable[..., Any] = subprocess.run
    ssh_module: Any = None  # None = "import paramiko" a cada conexão nova, como o legado
    exists: Callable[[str], bool] = os.path.exists
    os_name: str = os.name
    encoding: str | None = None  # None = o padrão do Python (do sistema, ou UTF-8 no modo UTF-8)

    def __post_init__(self) -> None:
        """Cria o rastreador com o relógio injetado quando nenhum foi informado."""
        if self.tracker is None:
            self.tracker = P5Tracker(self.clock)

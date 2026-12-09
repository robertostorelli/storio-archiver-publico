"""Contexto comum das operações do P5: o que cada uma recebe do cliente, sem conhecer o cliente."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from storio_archiver.core.clock import Clock
from storio_archiver.p5.journal import P5Log
from storio_archiver.p5.states import LTOJobState
from storio_archiver.p5.tracker import P5Tracker


@dataclass(frozen=True)
class OpContext:
    """Dependências de uma operação: configuração, simulação, relógio, rastreador, log e envio."""

    config: Mapping[str, Any]
    dry_run: bool
    clock: Clock
    tracker: P5Tracker
    log: P5Log
    run: Callable[[list[str]], tuple[bool, str]]
    set_job_state: Callable[[LTOJobState], None]

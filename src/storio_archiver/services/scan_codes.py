"""Códigos devolvidos pelo serviço de varredura e as duas tabelas de despacho dele (eventos e seletores)."""

from __future__ import annotations

import functools
from collections.abc import Callable
from typing import Any

from storio_archiver.scanner import runner, summary
from storio_archiver.services import scan_state
from storio_archiver.services.scan_state import ScanState

OK = "ok"
BUSY = "busy"
STALE = "stale"
EMPTY = "empty"
INVALID = "invalid"
STARTED = "started"
NO_CONFIG = "no_config"
NONE_SELECTED = "none_selected"

Record = dict[str, Any]
# Evento do scanner -> mudança de estado (gui.py:1078-1109).
SCAN_EVENTS: dict[str, Callable[[ScanState, dict[str, Any]], None]] = {
    runner.EVENT_PROGRESS: scan_state.apply_progress,
    runner.EVENT_COMPLETE: scan_state.apply_complete,
    runner.EVENT_ERROR: scan_state.apply_error,
}
# Seletor em grupo -> função da tela do legado (gui.py:646-668).
SELECTORS: dict[str, Callable[[list[Record]], None]] = {
    "unlogged_p5": summary.select_unlogged_p5,
    "not_in_sheet": summary.select_not_in_sheet,
    "all": functools.partial(summary.set_all_selected, selected=True),
    "none": functools.partial(summary.set_all_selected, selected=False),
}

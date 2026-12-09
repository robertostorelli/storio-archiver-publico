"""Fluxo de gravação do Storio-Archiver (Planilha -> P5 -> fita) e o agendador, como no legado."""

from __future__ import annotations

from storio_archiver.archive.deps import FlowDeps
from storio_archiver.archive.flow import run_backup_flow
from storio_archiver.archive.local_scan import get_local_folder_info
from storio_archiver.archive.schedule import is_within_schedule

__all__ = ["FlowDeps", "get_local_folder_info", "is_within_schedule", "run_backup_flow"]

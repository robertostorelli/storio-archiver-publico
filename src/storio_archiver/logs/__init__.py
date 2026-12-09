"""Log do Storio-Archiver: ingest.log no formato do legado, JSONL, transcrição do P5, tela e terminal."""

from __future__ import annotations

from storio_archiver.logs.api import AppLogger, get_logger
from storio_archiver.logs.codes import describe
from storio_archiver.logs.context import current_context, log_context
from storio_archiver.logs.formatters import INGEST_LINE_RE
from storio_archiver.logs.levels import SUCCESS, TRACE
from storio_archiver.logs.setup import LoggingRuntime, setup_logging
from storio_archiver.logs.timing import timed

__all__ = [
    "INGEST_LINE_RE",
    "SUCCESS",
    "TRACE",
    "AppLogger",
    "LoggingRuntime",
    "current_context",
    "describe",
    "get_logger",
    "log_context",
    "setup_logging",
    "timed",
]

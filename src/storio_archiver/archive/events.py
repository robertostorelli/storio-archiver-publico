"""Eventos do fluxo de gravação: nomes e construtores dos payloads, iguais aos do legado (main.py)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

LOG = "LOG"
START = "START"
START_ITEM = "START_ITEM"
SCANNING = "SCANNING"
JOB_SUBMITTED = "JOB_SUBMITTED"
JOB_PROGRESS = "JOB_PROGRESS"
ITEM_COMPLETE = "ITEM_COMPLETE"
WAITING_SCHEDULE = "WAITING_SCHEDULE"
FINISHED = "FINISHED"
EVENT_TYPES: tuple[str, ...] = (
    LOG,
    START,
    START_ITEM,
    SCANNING,
    JOB_SUBMITTED,
    JOB_PROGRESS,
    ITEM_COMPLETE,
    WAITING_SCHEDULE,
    FINISHED,
)

# As cinco variantes de WAITING_SCHEDULE além da espera simples da janela (que não leva flag).
FLAG_CONNECTION_ERROR = "connection_error"
FLAG_SHEET_ERROR = "sheet_error"
FLAG_IDLE_WAITING = "idle_waiting"
FLAG_CYCLE_COMPLETE = "cycle_complete"
FLAG_PAUSED_IN_LOOP = "paused_in_loop"
WAITING_FLAGS: tuple[str, ...] = (
    FLAG_CONNECTION_ERROR,
    FLAG_SHEET_ERROR,
    FLAG_IDLE_WAITING,
    FLAG_CYCLE_COMPLETE,
    FLAG_PAUSED_IN_LOOP,
)

# Valores de "status" do evento FINISHED; "stopped" é o único novo (parada pedida).
STATUS_SUCCESS = "success"
STATUS_NO_WORK = "no_work"
STATUS_CRITICAL_ERROR = "critical_error"
STATUS_STOPPED = "stopped"
FINISHED_STATUSES: tuple[str, ...] = (STATUS_SUCCESS, STATUS_NO_WORK, STATUS_CRITICAL_ERROR, STATUS_STOPPED)

NOW_FORMAT = "%H:%M:%S"
# Chave extra de JOB_SUBMITTED, presente só quando o P5 deduziu o Job ID por regex (pendência 2 do plano).
KEY_JOB_ID_INFERRED = "job_id_inferred"

EventCallback = Callable[[str, dict], None]


def log_payload(msg: str, level: str, complex_msg: str) -> dict[str, Any]:
    """Monta o payload de LOG: {msg, level, complex} (main.py:108)."""
    return {"msg": msg, "level": level, "complex": complex_msg}


def waiting_payload(start: str, end: str, now: datetime, flag: str | None = None) -> dict[str, Any]:
    """Monta o payload de WAITING_SCHEDULE: {start, end, now, active: False} e a flag da variante."""
    payload: dict[str, Any] = {"start": start, "end": end, "now": now.strftime(NOW_FORMAT), "active": False}
    if flag is not None:
        payload[flag] = True
    return payload


def start_payload(total_items: int) -> dict[str, Any]:
    """Monta o payload de START: {total_items} (main.py:258)."""
    return {"total_items": total_items}


def start_item_payload(index: int, total: int, path: str) -> dict[str, Any]:
    """Monta o payload de START_ITEM: {index, total, path} (main.py:278)."""
    return {"index": index, "total": total, "path": path}


def scanning_payload(files: int, size: int) -> dict[str, Any]:
    """Monta o payload de SCANNING: {files, size} (main.py:313)."""
    return {"files": files, "size": size}


def job_submitted_payload(job_id: str, inferred: bool = False) -> dict[str, Any]:
    """Monta o payload de JOB_SUBMITTED: {job_id}; com Job ID deduzido, acrescenta job_id_inferred."""
    payload: dict[str, Any] = {"job_id": job_id}
    if inferred:
        payload[KEY_JOB_ID_INFERRED] = True
    return payload


def item_complete_payload(index: int, path: str, status: str) -> dict[str, Any]:
    """Monta o payload de ITEM_COMPLETE: {index, path, status} (main.py:290, 306, 321 e 373)."""
    return {"index": index, "path": path, "status": status}


def finished_payload(success_count: int, error_count: int, status: str) -> dict[str, Any]:
    """Monta o payload de FINISHED: {success_count, error_count, status} (main.py:199 e 398)."""
    return {"success_count": success_count, "error_count": error_count, "status": status}

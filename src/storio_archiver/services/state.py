"""Estado do fluxo de gravação: um instantâneo imutável, trocado por inteiro a cada evento."""

from __future__ import annotations

from dataclasses import dataclass, fields, replace
from datetime import datetime
from typing import Any

from storio_archiver.services import flow_reducers
from storio_archiver.services.flow_texts import (
    ETA_IDLE,
    LEVEL_ALERT,
    LEVEL_ERROR,
    LEVEL_INFO,
    LEVEL_OK,
    LEVEL_STOPPED,
    OVERALL_IDLE,
    PHASE_IDLE,
    PHASE_PREPARING,
    PHASE_RUNNING,
    PHASE_WAITING,
    SIZE_IDLE,
    SPEED_IDLE,
    STATUS_IDLE,
    STEP_CONNECTION,
    STEPS,
    TITLE_IDLE,
    WAIT_IDLE,
    WAIT_OUTSIDE,
    WAIT_PAUSED,
    WAIT_RETRY,
)

__all__ = [
    "LEVEL_ALERT",
    "LEVEL_ERROR",
    "LEVEL_INFO",
    "LEVEL_OK",
    "LEVEL_STOPPED",
    "PHASE_IDLE",
    "PHASE_PREPARING",
    "PHASE_RUNNING",
    "PHASE_WAITING",
    "STEPS",
    "WAIT_IDLE",
    "WAIT_OUTSIDE",
    "WAIT_PAUSED",
    "WAIT_RETRY",
    "FlowState",
    "begin_run",
    "end_run",
    "flow_to_dict",
    "reduce_flow",
]

TIME_SPEC = "seconds"


@dataclass(frozen=True)
class FlowState:
    """Tudo o que a tela mostra do fluxo; os textos são os da tela do legado (gui.py)."""

    active: bool = False  # a marca "há fluxo": do início aceito até a thread terminar
    phase: str = PHASE_IDLE
    mode: str = ""  # "" | "live" | "dryrun" | "dryrun_sheet"
    mode_label: str = ""
    run_no: int = 0  # sobe 1 a cada início aceito nesta abertura do app
    auto_started: bool = False
    started_at: str = ""  # ISO local, com segundos
    stop_requested: bool = False
    stop_text: str = ""
    item_active: bool = False  # entre START_ITEM e ITEM_COMPLETE
    total_items: int = 0
    item_index: int = 0
    item_path: str = ""
    item_title: str = TITLE_IDLE
    status_text: str = STATUS_IDLE
    step: str = ""
    step_failed: str = ""
    item_pct: float = 0.0
    overall_done: int = 0
    overall_pct: int = 0
    overall_text: str = OVERALL_IDLE
    size_bytes: int = 0
    file_count: int = 0
    size_text: str = SIZE_IDLE
    speed_mb: float = 0.0
    speed_text: str = SPEED_IDLE
    eta_seconds: float = 0.0
    eta_text: str = ETA_IDLE
    elapsed_seconds: float = 0.0
    job_id: str = ""
    job_id_inferred: bool = False  # PEND-02, item atual
    inferred_jobs: tuple[dict[str, Any], ...] = ()  # PEND-02, a execução toda
    inferred_text: str = ""
    success_count: int = 0
    error_count: int = 0
    alert_count: int = 0  # itens "Concluido com Alerta" (só para a cor do resultado)
    last_item_status: str = ""
    tape_wait: dict[str, Any] | None = None  # {"pool", "drive", "volume", "minutes"}: o P5 pede fita
    waiting: dict[str, Any] | None = None  # {"variant", "start", "end", "now", "text"}
    result: dict[str, Any] | None = None  # fica até ser dispensado


def begin_run(state: FlowState, mode: str, mode_label: str, auto: bool, now: datetime) -> FlowState:
    """Marca o início aceito e zera contadores e rótulos, como a tela do legado (gui.py:921-942)."""
    return replace(
        FlowState(),
        active=True,
        phase=PHASE_PREPARING,
        mode=mode,
        mode_label=mode_label,
        run_no=state.run_no + 1,
        auto_started=auto,
        started_at=now.isoformat(timespec=TIME_SPEC),
        item_title=state.item_title,  # o legado não mexia no título nem na frase de estado ao iniciar
        status_text=state.status_text,
        step=STEP_CONNECTION,
    )


def reduce_flow(
    state: FlowState, event_type: str, data: dict[str, Any], *, processar_logado: bool, now: datetime
) -> FlowState:
    """Aplica um evento do fluxo ao estado (função pura); evento estranho ou payload ruim não muda nada."""
    handler = flow_reducers.HANDLERS.get(event_type) if isinstance(event_type, str) else None
    if handler is None or not isinstance(data, dict):
        return state
    try:
        changed = handler(state, data, processar_logado, now)
    except (ArithmeticError, AttributeError, LookupError, TypeError, ValueError):
        return state  # payload com tipo inesperado: o evento é ignorado, como um `get` com padrão
    return replace(changed, active=state.active)  # só begin_run e end_run mexem na marca


def end_run(state: FlowState) -> FlowState:
    """A thread do fluxo terminou: solta a marca e deixa a fase em ocioso."""
    return replace(
        state,
        active=False,
        phase=PHASE_IDLE,
        item_active=False,
        waiting=None,
        stop_requested=False,
        stop_text="",
    )


def flow_to_dict(state: FlowState) -> dict[str, Any]:
    """Devolve o retrato do fluxo pronto para JSON: os campos do estado e a chave `busy` (a marca)."""
    data: dict[str, Any] = {item.name: getattr(state, item.name) for item in fields(state)}
    data["inferred_jobs"] = [dict(job) for job in state.inferred_jobs]
    data["waiting"] = dict(state.waiting) if state.waiting is not None else None
    data["result"] = dict(state.result) if state.result is not None else None
    data["busy"] = state.active
    return data

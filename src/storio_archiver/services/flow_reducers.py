"""Uma função por evento do fluxo: o que a tela do legado fazia com cada um (gui.py:977-1075)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from typing import TYPE_CHECKING, Any

from storio_archiver.core.formatting import format_eta, format_gb
from storio_archiver.core.winpath import win_name
from storio_archiver.services import flow_texts as texts

if TYPE_CHECKING:
    from storio_archiver.services.state import FlowState

Handler = Callable[["FlowState", dict[str, Any], bool, datetime], "FlowState"]
TIME_SPEC = "seconds"


def percent(done: int, total: int) -> int:
    """Calcula a porcentagem inteira do geral; com total zero devolve 0 (o legado dividia por zero)."""
    return int((done / total) * 100) if total else 0


def overall_text(done: int, total: int, pct: int) -> str:
    """Monta o texto do progresso geral, ex.: "1 / 2 (50%)"."""
    return texts.OVERALL_TEXT.format(done=done, total=total, pct=pct)


def step_of_log(message: object) -> str:
    """Descobre o passo pelo começo da mensagem do evento LOG; vazio se não for uma das cinco."""
    if not isinstance(message, str):
        return ""
    for prefix, step in texts.LOG_STEPS:
        if message.startswith(prefix):
            return step
    return ""


def on_log(state: FlowState, data: dict[str, Any], processar_logado: bool, now: datetime) -> FlowState:
    """LOG: só move o passo; a conexão de um ciclo novo depois da espera volta a fase para "preparando"."""
    step = step_of_log(data.get("msg", ""))
    if not step:
        return state
    if step == texts.STEP_CONNECTION and state.phase == texts.PHASE_WAITING:
        return replace(state, step=step, phase=texts.PHASE_PREPARING, waiting=None)
    return replace(state, step=step)


def on_start(state: FlowState, data: dict[str, Any], processar_logado: bool, now: datetime) -> FlowState:
    """START: guarda o total do lote e zera o progresso geral (gui.py:983-985)."""
    total = int(data.get("total_items", 0))
    return replace(
        state,
        total_items=total,
        overall_done=0,
        overall_pct=0,
        overall_text=overall_text(0, total, 0),
        phase=texts.PHASE_RUNNING,
        waiting=None,
        step=texts.STEP_SHEET,
    )


def on_start_item(state: FlowState, data: dict[str, Any], processar_logado: bool, now: datetime) -> FlowState:
    """START_ITEM: título, frase e progresso geral do item que começa (gui.py:987-995)."""
    index = int(data.get("index", 0))
    path = str(data.get("path", ""))
    total = state.total_items  # o do START, como o legado; o total do payload não é usado
    pct = percent(index - 1, total)
    return replace(
        state,
        item_index=index,
        item_path=path,
        item_active=True,
        item_title=texts.TITLE_ITEM.format(name=win_name(path)),
        status_text=texts.STATUS_ITEM.format(index=index, total=total),
        item_pct=0.0,
        overall_done=index - 1,
        overall_pct=pct,
        overall_text=overall_text(index - 1, total, pct),
        job_id="",
        job_id_inferred=False,
        step=texts.STEP_SHEET,
        step_failed="",
    )


def on_scanning(state: FlowState, data: dict[str, Any], processar_logado: bool, now: datetime) -> FlowState:
    """SCANNING: tamanho e quantidade de arquivos da leitura local (gui.py:997-1002)."""
    files = int(data.get("files", 0))
    size = int(data.get("size", 0))
    return replace(
        state,
        file_count=files,
        size_bytes=size,
        size_text=texts.SIZE_TEXT.format(size=format_gb(size), files=files),
        status_text=texts.STATUS_SCANNING.format(files=files),
        step=texts.STEP_LOCAL,
    )


def inferred_text(jobs: tuple[dict[str, Any], ...]) -> str:
    """Monta uma linha por Job ID deduzido: "Item 2: PASTA (job 123)"."""
    lines = [
        texts.INFERRED_LINE.format(index=job["index"], name=win_name(job["path"]), job_id=job["job_id"])
        for job in jobs
    ]
    return "\n".join(lines)


def on_job_submitted(
    state: FlowState, data: dict[str, Any], processar_logado: bool, now: datetime
) -> FlowState:
    """JOB_SUBMITTED: Job ID na frase de estado (gui.py:1004-1006) e o aviso de Job ID deduzido (PEND-02)."""
    job_id = str(data.get("job_id", ""))
    inferred = bool(data.get("job_id_inferred"))
    jobs = state.inferred_jobs
    if inferred:
        jobs = (*jobs, {"index": state.item_index, "path": state.item_path, "job_id": job_id})
    return replace(
        state,
        job_id=job_id,
        status_text=texts.STATUS_JOB.format(job_id=job_id),
        job_id_inferred=inferred,
        inferred_jobs=jobs,
        inferred_text=inferred_text(jobs),
        step=texts.STEP_RECORDING,
    )


def on_job_progress(
    state: FlowState, data: dict[str, Any], processar_logado: bool, now: datetime
) -> FlowState:
    """JOB_PROGRESS: barra do item, velocidade e tempo restante (gui.py:1008-1017)."""
    pct = data.get("pct", 0)
    elapsed = data.get("elapsed", 0)
    eta = data.get("eta", 0)
    speed = data.get("speed", 0.0)
    new = replace(
        state,
        item_pct=float(pct),
        elapsed_seconds=float(elapsed),
        eta_seconds=float(eta),
        speed_mb=float(speed),
        speed_text=texts.SPEED_TEXT.format(speed=speed),
        eta_text=format_eta(eta),
        status_text=texts.STATUS_PROGRESS.format(pct=pct, elapsed=elapsed),
        step=texts.STEP_RECORDING,
        tape_wait=None,
    )
    tape = data.get("tape_wait")
    return with_tape_wait(new, tape) if isinstance(tape, dict) else new


def with_tape_wait(state: FlowState, tape: dict[str, Any]) -> FlowState:
    """Troca velocidade, tempo restante e frase do item pelo aviso de que o P5 está parado."""
    fields = {key: str(tape.get(key, "?")) for key in ("kind", "pool", "drive", "volume", "minutes")}
    drive = fields["kind"] == "drive"
    status = texts.STATUS_DRIVE_BUSY if drive else texts.STATUS_TAPE_WAIT
    return replace(
        state,
        tape_wait=fields,
        speed_mb=0.0,
        speed_text=texts.SPEED_DRIVE_BUSY if drive else texts.SPEED_TAPE_WAIT,
        eta_text=texts.ETA_DRIVE_BUSY if drive else texts.ETA_TAPE_WAIT.format(pool=fields["pool"]),
        status_text=status.format(**fields),
    )


def on_item_complete(
    state: FlowState, data: dict[str, Any], processar_logado: bool, now: datetime
) -> FlowState:
    """ITEM_COMPLETE: conta sucesso ou erro como a tela do legado e fecha o item (gui.py:1019-1034)."""
    index = int(data.get("index", 0))
    status = data.get("status", "")
    total = state.total_items
    ok = status in texts.ITEM_OK_STATUSES
    pct = percent(index, total)
    return replace(
        state,
        item_pct=100.0,
        tape_wait=None,
        speed_text=texts.SPEED_IDLE,
        speed_mb=0.0,
        eta_text=texts.ETA_DONE,
        success_count=state.success_count + (1 if ok else 0),
        alert_count=state.alert_count + (1 if status == texts.ITEM_ALERT_STATUS else 0),
        error_count=state.error_count + (0 if ok else 1),  # item pulado também conta aqui (PEND-36)
        step_failed=state.step_failed if ok else state.step,
        overall_done=index,
        overall_pct=pct,
        overall_text=overall_text(index, total, pct),
        last_item_status=str(status),
        item_active=False,
        step=texts.STEP_DONE,
    )


def wait_variant(data: dict[str, Any]) -> str:
    """Escolhe a variante da espera na ordem dos `if` do legado (gui.py:1047-1054)."""
    if data.get("paused_in_loop", False):
        return texts.WAIT_PAUSED
    if data.get("idle_waiting", False) or data.get("cycle_complete", False):
        return texts.WAIT_IDLE
    if data.get("connection_error", False) or data.get("sheet_error", False):
        return texts.WAIT_RETRY
    return texts.WAIT_OUTSIDE


def on_waiting(state: FlowState, data: dict[str, Any], processar_logado: bool, now: datetime) -> FlowState:
    """WAITING_SCHEDULE: a espera do agendador, com o texto da variante (gui.py:1036-1056)."""
    start = data.get("start", texts.WAIT_START_DEFAULT)
    end = data.get("end", texts.WAIT_END_DEFAULT)
    now_text = data.get("now", "")
    variant = wait_variant(data)
    text = texts.WAIT_TEXTS[variant].format(start=start, end=end, now=now_text)
    waiting = {"variant": variant, "start": str(start), "end": str(end), "now": str(now_text), "text": text}
    return replace(
        state,
        phase=texts.PHASE_WAITING,
        item_title=texts.TITLE_SCHEDULER,
        speed_text=texts.SPEED_WAITING,
        eta_text=texts.ETA_WAITING.format(start=start),
        waiting=waiting,
        status_text=text,
    )


def result_texts(state: FlowState, status: object, processar_logado: bool) -> tuple[str, str, str]:
    """Devolve (nível, título, texto com os campos por preencher) do resultado final (gui.py:1062-1072)."""
    if status == texts.RESULT_SUCCESS:
        level = texts.LEVEL_ALERT if state.alert_count > 0 else texts.LEVEL_OK
        return level, texts.TITLE_SUCCESS, texts.TEXT_SUCCESS
    if status == texts.RESULT_NO_WORK:
        desc = texts.STATUS_DESC_LOGADO if processar_logado else texts.STATUS_DESC_DEFAULT
        return texts.LEVEL_INFO, texts.TITLE_NO_WORK, texts.TEXT_NO_WORK.replace("{status_desc}", desc)
    if status == texts.RESULT_STOPPED:
        return texts.LEVEL_STOPPED, texts.TITLE_STOPPED, texts.TEXT_STOPPED
    return texts.LEVEL_ERROR, texts.TITLE_CRITICAL, texts.TEXT_CRITICAL


def on_finished(state: FlowState, data: dict[str, Any], processar_logado: bool, now: datetime) -> FlowState:
    """FINISHED: guarda o resultado final (o "diálogo" do legado) e volta os rótulos (gui.py:1058-1075)."""
    status = data.get("status", "")
    success = data.get("success_count", 0)
    errors = data.get("error_count", 0)
    level, title, template = result_texts(state, status, processar_logado)
    result = {
        "status": str(status),
        "level": level,
        "title": title,
        "text": template.format(success=success, errors=errors),
        "success_count": success,
        "error_count": errors,
        "finished_at": now.isoformat(timespec=TIME_SPEC),
        "mode": state.mode,
    }
    failed = state.step if status == texts.RESULT_CRITICAL and state.step else state.step_failed
    return replace(
        state,
        phase=texts.PHASE_IDLE,
        item_active=False,
        stop_requested=False,
        stop_text="",
        waiting=None,
        status_text=texts.STATUS_FINISHED,
        item_title=texts.TITLE_IDLE,
        result=result,
        step_failed=failed,
    )


HANDLERS: dict[str, Handler] = {
    "LOG": on_log,
    "START": on_start,
    "START_ITEM": on_start_item,
    "SCANNING": on_scanning,
    "JOB_SUBMITTED": on_job_submitted,
    "JOB_PROGRESS": on_job_progress,
    "ITEM_COMPLETE": on_item_complete,
    "WAITING_SCHEDULE": on_waiting,
    "FINISHED": on_finished,
}

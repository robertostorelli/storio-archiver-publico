"""Agendador do fluxo: a checagem da janela de horário e a espera de 5 em 5 segundos pela abertura."""

from __future__ import annotations

from datetime import datetime
from datetime import time as dt_time

from storio_archiver.archive.context import FlowRun
from storio_archiver.archive.flowlog import SCHEDULER_AREA, inherited
from storio_archiver.logs.api import get_logger

WAIT_POLL_SECONDS = 5
CLOCK_FORMAT = "%H:%M:%S"
VALIDATION_ERROR_MSG = "Erro na validação do horário, liberando execução."
RULE_OVERNIGHT = "cruza a meia-noite"
RULE_SAME_DAY = "mesmo dia"
RULE_ALWAYS = "início igual ao fim (sempre ativa)"
CODE_CHECK = "SCHED-CHECK"
CODE_CHECK_ERROR = "SCHED-CHECK-ERROR"
CODE_DISABLED = "SCHED-DISABLED"
CODE_RESUME = "SCHED-RESUME"
CODE_TICK = "SCHED-TICK"
CODE_WAITING = "SCHED-WAITING"


def window_rule(start: dt_time, end: dt_time, current: dt_time) -> tuple[bool, str]:
    """Aplica a regra da janela (main.py:90-95) e devolve (ativa, nome da regra usada)."""
    if start > end:
        return current >= start or current <= end, RULE_OVERNIGHT
    if start < end:
        return start <= current <= end, RULE_SAME_DAY
    return True, RULE_ALWAYS


def is_within_schedule(start_str: str, end_str: str, now: datetime) -> tuple[bool, str]:
    """Diz se `now` está dentro da janela HH:MM; horário inválido libera a execução, como no legado."""
    logger = get_logger(SCHEDULER_AREA)
    try:
        current = now.time()
        sh, sm = [int(x) for x in start_str.strip().split(":")]
        eh, em = [int(x) for x in end_str.strip().split(":")]
        active, rule = window_rule(dt_time(sh, sm), dt_time(eh, em), current)
        message = (
            f"Horário atual ({current.strftime(CLOCK_FORMAT)}) - Janela configurada: {start_str} às {end_str}"
        )
    except Exception as e:
        dev = f"exception={str(e)}"
        inherited(logger, "debug", "Erro ao verificar horário do agendador", dev, code=CODE_CHECK_ERROR)
        return True, VALIDATION_ERROR_MSG
    dev = (
        f"regra={rule}, ativa={active}, agora={current.strftime(CLOCK_FORMAT)}, janela={start_str}-{end_str}"
    )
    logger.trace("Janela do agendador conferida.", dev, code=CODE_CHECK, active=active, rule=rule)
    return active, message


def wait_for_window(run: FlowRun) -> bool:
    """Espera a janela abrir (main.py:117-134); devolve False se a parada foi pedida durante a espera."""
    if not run.scheduler_on():
        return True
    waiting_logged = False
    ticks = 0
    while run.settings().scheduler_enabled:
        if run.stop_requested():
            return False
        settings = run.settings()
        now = run.deps.clock.now()
        active, sched_msg = is_within_schedule(settings.scheduler_start, settings.scheduler_end, now)
        if active:
            if waiting_logged:
                msg = "Horário de agendamento alcançado! Retomando execução."
                run.log.legacy(msg, sched_msg, "success", code=CODE_RESUME, ticks=ticks)
            return True
        if not waiting_logged:
            _log_waiting(run, sched_msg)
            waiting_logged = True
        ticks += 1
        run.log.extra("trace", "Batida do agendador: fora da janela.", sched_msg, code=CODE_TICK, tick=ticks)
        run.emit_waiting()
        if not run.sleep(WAIT_POLL_SECONDS):
            return False
    dev = f"batidas={ticks}, aviso_de_espera_registrado={waiting_logged}"
    run.log.extra("debug", "Agendador desligado durante a espera: fluxo liberado.", dev, code=CODE_DISABLED)
    return True


def _log_waiting(run: FlowRun, sched_msg: str) -> None:
    """Registra, uma vez por espera, que o fluxo está fora da janela (lendo o horário de novo)."""
    settings = run.settings()
    window = f"{settings.scheduler_start} às {settings.scheduler_end}"
    msg = f"Agendador ativo: Fora do horário de gravação ({window}). Aguardando início..."
    run.set_state("aguardando_janela")
    run.log.legacy(msg, sched_msg, "info", code=CODE_WAITING)

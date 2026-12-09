"""Fins de ciclo do fluxo: os ramos "agendador ativo: espera 5 minutos / senão: encerra" e a parada."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from storio_archiver.archive import events
from storio_archiver.archive.context import CycleState, FlowRun, LogLine, Step
from storio_archiver.config.model import Settings

RETRY_SECONDS = 300
STOP_AT_RETRY = "na espera de 5 minutos"


@dataclass(frozen=True)
class Branch:
    """Um dos ramos "agendador ativo: espera 300 s e recomeça / senão: encerra" do legado."""

    flag: str
    waiting: Callable[[Settings], LogLine]
    ending: LogLine | None
    status: str


def finish_stopped(run: FlowRun, success_count: int, error_count: int, where: str) -> None:
    """Encerra por pedido de parada: registra, emite FINISHED "stopped" com as contagens do ciclo."""
    run.set_state("parado")
    msg = f"Parada solicitada: fluxo encerrado {where}. Sucesso: {success_count} | Erro: {error_count}"
    dev = f"stop_reason='{run.deps.stop.reason}', success={success_count}, error={error_count}"
    run.log.notice(msg, dev, "warning", code="FLOW-STOPPED")
    payload = events.finished_payload(success_count, error_count, events.STATUS_STOPPED)
    run.emit(events.FINISHED, payload)


def retry_or_finish(run: FlowRun, branch: Branch, success_count: int = 0, error_count: int = 0) -> Step:
    """Com agendador ativo, avisa, espera 300 s e recomeça; sem ele, encerra com FINISHED."""
    settings = run.settings()
    if settings.scheduler_enabled and not run.ignore_schedule:
        line = branch.waiting(settings)
        run.log.legacy(line.msg, line.dev, line.level, code=line.code)
        run.emit_waiting(branch.flag)
        run.set_state("aguardando_5_minutos")
        dev = f"segundos={RETRY_SECONDS}, motivo={branch.flag}"
        run.log.extra("debug", "Espera de 5 minutos iniciada.", dev, code="FLOW-WAIT-RETRY")
        if not run.sleep(RETRY_SECONDS):
            finish_stopped(run, success_count, error_count, STOP_AT_RETRY)
            return Step.END
        return Step.NEXT_CYCLE
    if branch.ending is not None:
        run.log.legacy(branch.ending.msg, branch.ending.dev, branch.ending.level, code=branch.ending.code)
    run.set_state("finalizado")
    run.emit(events.FINISHED, events.finished_payload(success_count, error_count, branch.status))
    return Step.END


def connection_branch(run: FlowRun, cycle: CycleState) -> Branch:
    """Monta o ramo da falha de conexão; o p5_config vai para o log com as senhas mascaradas."""
    dev = f"p5_config={run.log.masker.p5_config(cycle.p5_config)}"
    retry = "Falha ao conectar ao servidor Archiware P5. Agendador ativo: tentando novamente em 5 minutos..."
    waiting = LogLine(retry, dev, "warning", "FLOW-CONN-FAIL-RETRY")
    end = "Falha ao conectar ao servidor Archiware P5. Encerrando programa."
    ending = LogLine(end, dev, "error", "FLOW-CONN-FAIL-END")
    return Branch(events.FLAG_CONNECTION_ERROR, lambda _s: waiting, ending, events.STATUS_CRITICAL_ERROR)


def sheet_branch(df_is_none: bool) -> Branch:
    """Monta o ramo da planilha ilegível ou inválida (main.py:208-223)."""
    dev = f"df_is_none={df_is_none}"
    retry = (
        "Planilha sem dados válidos ou falha na leitura. Agendador ativo: tentando novamente em 5 minutos..."
    )
    waiting = LogLine(retry, dev, "warning", "FLOW-SHEET-INVALID-RETRY")
    end = "Planilha sem dados válidos ou ilegível. Encerrando programa."
    ending = LogLine(end, dev, "error", "FLOW-SHEET-INVALID-END")
    return Branch(events.FLAG_SHEET_ERROR, lambda _s: waiting, ending, events.STATUS_CRITICAL_ERROR)


def idle_branch() -> Branch:
    """Monta o ramo da fila vazia (main.py:241-256)."""
    retry = (
        "Nenhum arquivo pendente na planilha neste momento. Agendador ativo: aguardando antes de "
        "verificar novamente na janela atual ou no próximo ciclo..."
    )
    waiting = LogLine(retry, "total_todo=0, waiting", "info", "FLOW-IDLE-RETRY")
    ending = LogLine("Nenhum arquivo para processar. Finalizando.", "total_todo=0", "success", "FLOW-NO-WORK")
    return Branch(events.FLAG_IDLE_WAITING, lambda _s: waiting, ending, events.STATUS_NO_WORK)


def cycle_wait_line(settings: Settings) -> LogLine:
    """Monta o aviso de lote concluído com o agendador ativo, com a janela lida naquele instante."""
    msg = (
        "Agendador operacional permanente ATIVO: O lote foi concluído. Aguardando para a próxima "
        f"verificação na janela ({settings.scheduler_start}-{settings.scheduler_end}) ou próximo ciclo."
    )
    return LogLine(msg, "scheduler_continue=True", "info", "SCHED-CYCLE-WAIT")

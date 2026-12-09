"""Fluxo principal de gravação Planilha -> P5 -> fita: o laço de ciclos de main.run_backup_flow."""

from __future__ import annotations

from storio_archiver.archive.context import FlowRun, new_run
from storio_archiver.archive.cycle import run_cycle
from storio_archiver.archive.deps import FlowDeps
from storio_archiver.archive.events import EventCallback
from storio_archiver.logs.context import log_context

__all__ = ["FlowDeps", "mode_label", "run_backup_flow"]

MODE_LIVE = "PRODUÇÃO/LIVE"
MODE_DRYRUN = "SIMULAÇÃO/DRYRUN (Seguro)"
MODE_DRYRUN_SHEET = "SIMULAÇÃO NA PLANILHA / DRYRUN-SHEET"


def mode_label(dry_run: bool, sheet_write: bool) -> str:
    """Devolve o nome do modo como o legado escreve no primeiro log (main.py:110-112)."""
    if not dry_run:
        return MODE_LIVE
    return MODE_DRYRUN_SHEET if sheet_write else MODE_DRYRUN


def run_backup_flow(
    dry_run: bool,
    event_callback: EventCallback,
    sheet_write: bool = False,
    ignore_schedule: bool = False,
    *,
    deps: FlowDeps,
) -> None:
    """Executa o fluxo de gravação e emite os eventos para o callback, como o legado (mais a parada)."""
    run = new_run(dry_run, event_callback, sheet_write, ignore_schedule, deps)
    # O contexto do log é aberto aqui dentro porque o fluxo roda em thread própria (thread nova vem sem ele).
    with log_context(run_id=run.run_id, cycle=None, item=None, row=None, path=None, job_id=None):
        with run.log.timed("Fluxo de gravação", code="FLOW-RUN", dry_run=dry_run, sheet_write=sheet_write):
            _run_cycles(run)


def _run_cycles(run: FlowRun) -> None:
    """Registra o início e repete os ciclos até um deles encerrar o fluxo (o `while True` do legado)."""
    mode_str = mode_label(run.dry_run, run.sheet_write)
    dev = f"dry_run={run.dry_run}, sheet_write={run.sheet_write}, ignore_schedule={run.ignore_schedule}"
    msg = f"Iniciando fluxo de gravação Planilha -> LTO (Modo: {mode_str})"
    run.log.legacy(msg, dev, "info", code="FLOW-START")
    cycle_number = 0
    again = True
    while again:
        cycle_number += 1
        with log_context(cycle=cycle_number):
            with run.log.timed("Ciclo do fluxo", code="FLOW-CYCLE", cycle=cycle_number):
                again = run_cycle(run)

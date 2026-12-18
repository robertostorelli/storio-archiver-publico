"""Monitor do job no P5: consulta a cada 5 s até um estado final e lê a conclusão (lto_writer.py:554)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from storio_archiver.p5.ops import tape_wait
from storio_archiver.p5.ops.base import OpContext
from storio_archiver.p5.ops.completion import STATUS_OK, STATUS_UNKNOWN, check_completion
from storio_archiver.p5.ops.telemetry import Sample, base_duration, compute_sample, simulated_eta
from storio_archiver.p5.states import LTOJobState
from storio_archiver.p5.tcl.parsers import MonitorReading, parse_monitor_output
from storio_archiver.p5.tcl.scripts import monitor_commands

POLL_SECONDS = 5
SIMULATION_STEP_SECONDS = 0.5
MAX_UNKNOWN_RETRIES = 36  # 36 x 5 s: tolerância enquanto o P5 monta a fita; o erro sai no 37º ciclo
LOG_EVERY_SECONDS = 15
LOG_WINDOW_SECONDS = 5
REPORT_SAMPLE = 120
DONE_STATUSES: tuple[str, ...] = ("completed", "finished")
STOPPED_STATUSES: tuple[str, ...] = ("canceled", "terminated", "stopped")
RUNNING_STATUSES: tuple[str, ...] = ("running", "started")
WAITING_STATUSES: tuple[str, ...] = ("waiting", "pending", "scheduled", "queued", "hold")
KEEP_POLLING = "continuar"
JOB_ENDED = "terminou"
GAVE_UP = "desistiu"

ProgressCallback = Callable[[dict[str, Any]], None]


@dataclass
class MonitorRun:
    """Parâmetros do monitor e o que ele lembra de um ciclo para o outro."""

    job_id: str
    total_bytes: int
    file_count: int
    write_speed_mb: float
    overhead_per_file: float
    progress_callback: ProgressCallback | None
    start_time: float
    last_kb: int | None = None
    last_kb_time: float | None = None
    unknown_retries: int = 0
    cycles: int = 0
    tape: tape_wait.TapeWaitState = field(default_factory=tape_wait.TapeWaitState)


def monitor_job(
    ctx: OpContext,
    job_id: str,
    total_bytes: int,
    file_count: int,
    write_speed_mb: float,
    overhead_per_file: float,
    progress_callback: ProgressCallback | None = None,
) -> tuple[bool, str]:
    """Acompanha o job até o fim e devolve (sucesso, status final que vai para a planilha)."""
    ctx.set_job_state(LTOJobState.MONITORING)
    start_time = ctx.clock.time()
    run = MonitorRun(
        job_id, total_bytes, file_count, write_speed_mb, overhead_per_file, progress_callback, start_time
    )
    if ctx.dry_run:
        return _simulate(ctx, run)
    dev = f"total_bytes={total_bytes}, files={file_count}"
    ctx.log.inherited("info", f"Monitorando Job P5 {job_id} em tempo real", dev, code="P5-MON-START")
    while True:
        outcome = _poll_once(ctx, run)
        if outcome == JOB_ENDED:
            break
        if outcome == GAVE_UP:
            return False, STATUS_UNKNOWN
        ctx.clock.sleep(POLL_SECONDS)
    return check_completion(ctx, job_id)


def _simulate(ctx: OpContext, run: MonitorRun) -> tuple[bool, str]:
    """Gravação simulada: 11 passos de 10 % com 0,5 s entre eles, sem falar com o P5."""
    msg = f"Iniciando gravação simulada do Job {run.job_id}"
    ctx.log.inherited("info", msg, "dry_run=True", code="P5-MON-SIM-START")
    for pct in range(0, 101, 10):
        elapsed = ctx.clock.time() - run.start_time
        est_total = base_duration(run.total_bytes, run.file_count, run.write_speed_mb, run.overhead_per_file)
        eta = simulated_eta(est_total, pct)
        msg = f"Progresso: [{pct}%] | Decorrido: {int(elapsed)}s | Falta: {int(eta)}s"
        ctx.log.inherited("info", msg, f"speed={run.write_speed_mb}MB/s", code="P5-MON-SIM-PROGRESS")
        if run.progress_callback:
            speed = run.write_speed_mb if 0 < pct < 100 else 0.0
            run.progress_callback(_payload(run.job_id, "running", pct, int(elapsed), int(eta), speed))
        ctx.clock.sleep(SIMULATION_STEP_SECONDS)
    msg = "Gravação Simulada Concluída com Sucesso"
    ctx.log.inherited("success", msg, f"job_id={run.job_id}", code="P5-MON-SIM-DONE")
    ctx.set_job_state(LTOJobState.COMPLETED)
    return True, STATUS_OK


def _payload(job_id: str, status: str, pct: int, elapsed: int, eta: int, speed: float) -> dict[str, Any]:
    """Monta o dicionário de progresso com as mesmas chaves, na mesma ordem do legado."""
    return {"job_id": job_id, "status": status, "pct": pct, "elapsed": elapsed, "eta": eta, "speed": speed}


def _poll_once(ctx: OpContext, run: MonitorRun) -> str:
    """Faz um ciclo: consulta, contas, aviso à tela e ao rastreador e decisão pelo status."""
    run.cycles += 1
    success_mon, out_mon = ctx.run(monitor_commands(run.job_id))
    if not success_mon:
        msg = f"Falha ao ler telemetria do Job {run.job_id}. Tentando novamente em 5s..."
        ctx.log.inherited("warning", msg, f"raw_error={out_mon}", code="P5-MON-TELEMETRY-FAIL")
        return KEEP_POLLING
    reading = parse_monitor_output(out_mon)
    now = ctx.clock.time()
    elapsed = now - run.start_time
    base = base_duration(run.total_bytes, run.file_count, run.write_speed_mb, run.overhead_per_file)
    sample = compute_sample(
        out_mon,
        reading.report_text,
        reading.status,
        reading.current_kb,
        run.last_kb,
        run.last_kb_time,
        now,
        elapsed,
        run.total_bytes,
        base,
    )
    _track_tape(ctx, run, reading, now)
    if reading.current_kb > 0:
        run.last_kb = reading.current_kb
        run.last_kb_time = now
    _log_cycle(ctx, run, reading, sample)
    _notify(ctx, run, reading.status, sample, tape_wait.payload(run.tape, now))
    return _decide(ctx, run, reading, sample)


def _track_tape(ctx: OpContext, run: MonitorRun, reading: MonitorReading, now: float) -> None:
    """Acompanha a espera por fita ou drive no P5; job encerrado encerra a espera."""
    if reading.status in DONE_STATUSES or reading.status in STOPPED_STATUSES:
        tape_wait.finish(ctx, run.tape, run.job_id, now)
        return
    tape_wait.track(ctx, run.tape, run.job_id, tape_wait.read_report(reading.report_text), now)


def _log_cycle(ctx: OpContext, run: MonitorRun, reading: MonitorReading, sample: Sample) -> None:
    """Registra de onde saíram status, velocidade, percentual e tempo restante deste ciclo."""
    dev = f"origem={reading.source}, linha={reading.line[:REPORT_SAMPLE]!r}"
    ctx.log.extra("trace", "Linha de telemetria interpretada.", dev, code="P5-MON-PARSE", cycle=run.cycles)
    dev = (
        f"ciclo={run.cycles}, status={reading.status}, kb={reading.current_kb}, "
        f"arquivos={reading.current_files}, velocidade={sample.speed_mb:.3f} MB/s ({sample.speed_source}), "
        f"bytes={sample.current_bytes} ({sample.bytes_source}), pct={sample.pct} ({sample.pct_source}), "
        f"eta={sample.eta}s ({sample.eta_source}), decorrido={sample.elapsed:.1f}s"
    )
    ctx.log.extra("debug", "Telemetria do job calculada.", dev, code="P5-MON-CYCLE", cycle=run.cycles)


def _notify(
    ctx: OpContext, run: MonitorRun, status: str, sample: Sample, tape: dict[str, Any] | None
) -> None:
    """Entrega o progresso à tela (se houver quem ouça) e depois ao rastreador, como o legado."""
    if run.progress_callback:
        data = _payload(run.job_id, status, sample.pct, int(sample.elapsed), sample.eta, sample.speed_mb)
        if tape is not None:
            data["tape_wait"] = tape  # novo: só aparece quando o P5 está pedindo fita
        run.progress_callback(data)
    ctx.tracker.update_job(run.job_id, status, sample.pct, sample.speed_mb)


def _decide(ctx: OpContext, run: MonitorRun, reading: MonitorReading, sample: Sample) -> str:
    """Decide pelo status: fim, cancelado, gravando, na fila, desconhecido ou nenhum dos casos."""
    status, job_id, elapsed = reading.status, run.job_id, int(sample.elapsed)
    report = f"report={reading.report_text[:REPORT_SAMPLE]}"
    if status in DONE_STATUSES:
        msg = f"Job P5 {job_id} atingiu estado terminal de conclusão: {status.upper()}"
        ctx.log.inherited("info", msg, f"elapsed={elapsed}s", code="P5-MON-DONE")
        return JOB_ENDED
    if status in STOPPED_STATUSES:
        msg = f"Job P5 {job_id} foi finalizado ou cancelado no P5: {status.upper()}"
        ctx.log.inherited("warning", msg, f"elapsed={elapsed}s", code="P5-MON-STOPPED")
        return JOB_ENDED
    if status in RUNNING_STATUSES:
        run.unknown_retries = 0
        if elapsed % LOG_EVERY_SECONDS < LOG_WINDOW_SECONDS:
            msg = (
                f"Gravando Job {job_id}: {sample.pct}% | Velocidade: {sample.speed_mb:.1f} MB/s | "
                f"Decorrido: {elapsed}s | Falta: ~{int(sample.eta)}s"
            )
            ctx.log.inherited("info", msg, report, code="P5-MON-RUNNING")
    elif status in WAITING_STATUSES or "stream" in reading.report_text.lower():
        run.unknown_retries = 0
        msg = f"Job P5 {job_id} na fila / aguardando fita e stream no P5... (Decorrido: {elapsed}s)"
        ctx.log.inherited("info", msg, report, code="P5-MON-WAITING")
    elif status == "unknown":
        return _count_unknown(ctx, run, elapsed)
    return KEEP_POLLING


def _count_unknown(ctx: OpContext, run: MonitorRun, elapsed: int) -> str:
    """Conta mais um ciclo "unknown"; acima de 36 seguidos, marca erro e desiste."""
    run.unknown_retries += 1
    if run.unknown_retries <= MAX_UNKNOWN_RETRIES:
        msg = (
            f"Job P5 {run.job_id} em inicialização no P5 ({run.unknown_retries}/{MAX_UNKNOWN_RETRIES}). "
            "Aguardando daemon..."
        )
        ctx.log.inherited("info", msg, f"elapsed={elapsed}s", code="P5-MON-UNKNOWN")
        return KEEP_POLLING
    msg = f"Job {run.job_id} permaneceu em estado UNKNOWN por mais de {MAX_UNKNOWN_RETRIES * 5}s no P5."
    ctx.log.inherited("error", msg, f"job_id={run.job_id}", code="P5-MON-UNKNOWN-LIMIT")
    ctx.set_job_state(LTOJobState.ERROR)
    return GAVE_UP

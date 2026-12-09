"""Submissão do arquivamento de uma pasta e leitura do Job ID (lto_writer.py:503)."""

from __future__ import annotations

from typing import NamedTuple

from storio_archiver.p5.ops.base import OpContext
from storio_archiver.p5.states import LTOJobState
from storio_archiver.p5.tcl.parsers import parse_job_id
from storio_archiver.p5.tcl.scripts import archive_commands, archive_folder_name

MOCK_JOB_ID = "99999"
_JOBID_FALLBACK = "Job ID deduzido por regex: a resposta da submissão não terminou em um número limpo."


class SubmitResult(NamedTuple):
    """Resultado da submissão: (sucesso, Job ID ou erro) e se o Job ID foi deduzido por regex."""

    success: bool
    value: str
    inferred: bool


def archive_folder(ctx: OpContext, plan_id: str, client_name: str, p5_path: str) -> SubmitResult:
    """Cria a seleção, inclui a pasta, submete e devolve o Job ID lido da resposta."""
    ctx.set_job_state(LTOJobState.SUBMITTING)
    if ctx.dry_run:
        msg = f"Submetendo gravação da pasta '{p5_path}' no plano {plan_id} (Simulado)"
        ctx.log.inherited("info", msg, f"mock_job={MOCK_JOB_ID}", code="P5-SUBMIT-SIMULATED")
        return SubmitResult(True, MOCK_JOB_ID, False)
    folder_name = archive_folder_name(p5_path)
    ctx.tracker.set_action(f"Submetendo arquivamento da pasta '{folder_name}' no Plano {plan_id}")
    success, stdout = ctx.run(archive_commands(plan_id, client_name, p5_path))
    if not success:
        msg = "Falha ao enviar comando de submissão de job ao nsdchat."
        ctx.log.inherited("error", msg, f"raw_output={stdout}", code="P5-SUBMIT-FAIL")
        return SubmitResult(False, f"Falha na comunicação com o nsdchat: {stdout}", False)
    return _read_job_id(ctx, stdout, folder_name, p5_path)


def _read_job_id(ctx: OpContext, stdout: str, folder_name: str, p5_path: str) -> SubmitResult:
    """Interpreta a resposta do submit e registra de qual linha saiu o Job ID e por quê."""
    parsed = parse_job_id(stdout)
    dev = f"motivo={parsed.reason}, linha={parsed.line!r}, job_id={parsed.job_id!r}"
    ctx.log.extra("debug", "Leitura do Job ID na resposta do submit.", dev, code="P5-SUBMIT-PARSE")
    origin = f"folder={folder_name}, path={p5_path}"
    if parsed.job_id and not parsed.inferred:
        msg = f"Job de arquivamento submetido com sucesso no P5. ID: {parsed.job_id}"
        ctx.log.inherited("success", msg, origin, code="P5-SUBMIT-OK", job_id=parsed.job_id)
        return SubmitResult(True, parsed.job_id, False)
    if parsed.job_id:
        msg = f"Job de arquivamento identificado com sucesso no P5. ID: {parsed.job_id}"
        ctx.log.inherited("success", msg, origin, code="P5-SUBMIT-OK-INFERRED", job_id=parsed.job_id)
        dev = f"job_id={parsed.job_id}, linha={parsed.line!r}, raw_stdout={stdout}"
        ctx.log.extra("warning", _JOBID_FALLBACK, dev, code="P5-SUBMIT-JOBID-FALLBACK", job_id=parsed.job_id)
        return SubmitResult(True, parsed.job_id, True)
    ctx.log.inherited(
        "error", "Job P5 não retornou ID válido.", f"raw_stdout={stdout}", code="P5-SUBMIT-NO-JOBID"
    )
    return SubmitResult(False, f"O Job não pôde ser iniciado. Detalhes: {stdout}", False)

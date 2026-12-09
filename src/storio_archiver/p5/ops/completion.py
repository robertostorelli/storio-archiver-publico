"""Consulta do código de conclusão do job e o mapa para o status final (lto_writer.py:754)."""

from __future__ import annotations

from storio_archiver.p5.ops.base import OpContext
from storio_archiver.p5.states import LTOJobState
from storio_archiver.p5.tcl.parsers import parse_completion
from storio_archiver.p5.tcl.scripts import completion_commands

STATUS_OK = "Concluido"
STATUS_WARNING = "Concluido com Alerta"
STATUS_ERROR = "Erro"
STATUS_UNKNOWN = "Estado não identificado"
FAILURE_CODES: tuple[str, ...] = ("exception", "failure")


def check_completion(ctx: OpContext, job_id: str) -> tuple[bool, str]:
    """Pergunta o código de conclusão e devolve (sucesso, texto que vai para a planilha)."""
    msg = f"Verificando código de conclusão do Job {job_id}..."
    ctx.log.inherited("info", msg, f"job_id={job_id}", code="P5-COMPLETION-CHECK")
    success_comp, out_comp = ctx.run(completion_commands(job_id))
    if not success_comp:
        msg = f"Falha ao consultar código de conclusão do Job {job_id}."
        ctx.log.inherited("error", msg, f"raw_output={out_comp}", code="P5-COMPLETION-QUERY-FAIL")
        ctx.set_job_state(LTOJobState.ERROR)
        return False, STATUS_UNKNOWN
    parsed = parse_completion(out_comp)
    completion_code = parsed.code
    dev = f"codigo={completion_code!r}, linha_util_encontrada={parsed.found}"
    ctx.log.extra("debug", "Código de conclusão lido da última linha útil.", dev, code="P5-COMPLETION-PARSE")
    msg = f"Código de conclusão do Job {job_id}: {completion_code.upper()}"
    ctx.log.inherited("info", msg, f"completion_raw={out_comp}", code="P5-COMPLETION-CODE")
    return _final_status(ctx, job_id, completion_code)


def _final_status(ctx: OpContext, job_id: str, completion_code: str) -> tuple[bool, str]:
    """Aplica o mapa success/warning/exception/failure/outro do legado e troca o estado do job."""
    if completion_code == "success":
        ctx.set_job_state(LTOJobState.COMPLETED)
        msg = f"Job {job_id} concluído com sucesso total."
        ctx.log.inherited("success", msg, f"job_id={job_id}", code="P5-COMPLETION-SUCCESS")
        return True, STATUS_OK
    if completion_code == "warning":
        ctx.set_job_state(LTOJobState.COMPLETED)
        msg = f"Job {job_id} concluído com Alertas (warning)."
        ctx.log.inherited("warning", msg, f"job_id={job_id}", code="P5-COMPLETION-WARNING")
        return True, STATUS_WARNING
    if completion_code in FAILURE_CODES:
        ctx.set_job_state(LTOJobState.ERROR)
        msg = f"Job {job_id} falhou com erro: {completion_code.upper()}."
        ctx.log.inherited("error", msg, f"completion={completion_code}", code="P5-COMPLETION-FAILURE")
        return False, STATUS_ERROR
    ctx.set_job_state(LTOJobState.ERROR)
    msg = f"Job {job_id} retornou código de conclusão não identificado: '{completion_code}'."
    ctx.log.inherited("error", msg, f"raw={completion_code}", code="P5-COMPLETION-UNKNOWN")
    return False, STATUS_UNKNOWN

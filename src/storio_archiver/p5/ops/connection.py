"""Verificação de conexão com o servidor P5 (lto_writer.py:387)."""

from __future__ import annotations

from storio_archiver.p5.ops.base import OpContext
from storio_archiver.p5.states import LTOJobState
from storio_archiver.p5.tcl.parsers import parse_server_address
from storio_archiver.p5.tcl.scripts import connection_commands

ACTION = "Validando conectividade com o servidor P5"
NO_ANSWER = "Sem resposta ou erro desconhecido"


def check_connection(ctx: OpContext) -> bool:
    """Pergunta o endereço ao P5; qualquer resposta não vazia vale como conectado (como o legado)."""
    ctx.tracker.set_action(ACTION)
    ctx.set_job_state(LTOJobState.CHECKING_CONNECTION)
    if ctx.dry_run:
        msg = "Conectividade com o servidor P5: OK (Simulado)"
        ctx.log.inherited("info", msg, "dry_run=True", code="P5-CONN-SIMULATED")
        return True
    success, stdout = ctx.run(connection_commands())
    if success and stdout.strip():
        parsed = parse_server_address(stdout)
        dev = f"motivo={parsed.reason}, linha={parsed.address!r}"
        ctx.log.extra("debug", "Linha do endereço do servidor escolhida.", dev, code="P5-CONN-PARSE")
        msg = f"Conectado ao servidor P5 no endereço: {parsed.address}"
        ctx.log.inherited("success", msg, f"raw_output={stdout.strip()}", code="P5-CONN-OK")
        return True
    err_detail = stdout.strip() if stdout else NO_ANSWER
    msg = f"Não foi possível obter informações do servidor P5. Detalhes: {err_detail}"
    ctx.log.inherited("error", msg, f"success={success}, stdout={stdout}", code="P5-CONN-FAIL")
    return False

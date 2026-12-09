"""Checagem de fita e espaço no pool do plano; aprova quando não consegue consultar (lto_writer.py:418)."""

from __future__ import annotations

from storio_archiver.p5.ops.base import OpContext
from storio_archiver.p5.states import LTOJobState
from storio_archiver.p5.tcl.parsers import EMPTY_POOL_NAMES, PoolInfo, parse_pool_list
from storio_archiver.p5.tcl.scripts import tape_space_commands

GIB = 1024**3
SIMULATED_OK = "Fita online e espaço suficiente (Simulado)."
_QUERY_FAIL = "Falha ao consultar pool do Archiware P5. Prosseguindo com delegação de mídia ao P5."
_NO_POOL = "Pool de mídias não configurado explicitamente no plano; gerenciamento delegado ao P5."


def check_tape_space(ctx: OpContext, plan_id: str, required_bytes: int) -> tuple[bool, str]:
    """Consulta o pool do plano e devolve (pode gravar?, mensagem), com os mesmos textos do legado."""
    ctx.tracker.set_action(f"Validando fita e espaço em disco no Plano {plan_id}")
    ctx.set_job_state(LTOJobState.CHECKING_SPACE)
    req_gb = required_bytes / GIB
    if ctx.dry_run:
        msg = f"Validando fita: Mock OK (Necessário: {req_gb:.2f} GB)"
        dev = f"plan_id={plan_id}, req_bytes={required_bytes}"
        ctx.log.inherited("info", msg, dev, code="P5-TAPE-SIMULATED")
        return True, SIMULATED_OK
    success, stdout = ctx.run(tape_space_commands(plan_id))
    if not success:
        dev = f"plan_id={plan_id}, raw_error={stdout}"
        ctx.log.inherited("warning", _QUERY_FAIL, dev, code="P5-TAPE-QUERY-FAIL")
        detail = stdout[:80] if stdout else "sem detalhes"
        return True, f"Pool delegado ao gerenciador do P5 (Aviso de consulta: {detail})."
    pool = parse_pool_list(stdout)
    _log_parse(ctx, pool)
    return _decide(ctx, plan_id, required_bytes, req_gb, pool)


def _log_parse(ctx: OpContext, pool: PoolInfo) -> None:
    """Registra o que foi lido da lista do pool e de qual linha."""
    dev = (
        f"linha={pool.last_line!r}, campos={pool.parts}, pool={pool.pool_name!r}, enabled={pool.enabled!r}, "
        f"mediatype={pool.mediatype!r}, usage={pool.usage!r}, totalsize={pool.totalsize}, "
        f"usedsize={pool.usedsize}"
    )
    ctx.log.extra(
        "debug", "Lista do pool lida da última linha útil (split por espaço).", dev, code="P5-TAPE-PARSE"
    )


def _decide(
    ctx: OpContext, plan_id: str, required_bytes: int, req_gb: float, pool: PoolInfo
) -> tuple[bool, str]:
    """Aplica as regras do legado: sem pool aprova, pool desabilitado recusa, espaço insuficiente recusa."""
    pool_name = pool.pool_name
    if not pool_name or pool_name in EMPTY_POOL_NAMES:
        ctx.log.inherited("info", _NO_POOL, f"plan_id={plan_id}", code="P5-TAPE-NO-POOL")
        return True, f"Plano {plan_id} ativo com alocação dinâmica de mídia/fita pelo P5."
    if pool.enabled == "0":
        msg = f"Pool '{pool_name}' está desabilitado no P5."
        ctx.log.inherited("error", msg, f"enabled_flag={pool.enabled}", code="P5-TAPE-POOL-DISABLED")
        return False, f"O pool '{pool_name}' está desabilitado no P5."
    free_kb = pool.totalsize - pool.usedsize
    total_free_bytes = free_kb * 1024
    free_gb = total_free_bytes / GIB
    if pool.totalsize > 0 and total_free_bytes < required_bytes:
        msg_err = (
            f"Espaço insuficiente no pool '{pool_name}'. Livre: {free_gb:.2f} GB, Necessário: {req_gb:.2f} GB"
        )
        dev = f"pool={pool_name}, total_free_b={total_free_bytes}, req_b={required_bytes}"
        ctx.log.inherited("error", msg_err, dev, code="P5-TAPE-NO-SPACE")
        return False, msg_err
    tail = f" Livre: {free_gb:.2f} GB" if pool.totalsize > 0 else " Mídia LTO sob demanda."
    msg_succ = f"Espaço verificado com sucesso no pool '{pool_name}'." + tail
    ctx.log.inherited("success", msg_succ, f"pool={pool_name}, mediatype={pool.mediatype}", code="P5-TAPE-OK")
    return True, msg_succ

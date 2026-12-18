"""Reconhece no relatório do job quando o P5 está parado pedindo fita gravável ("Volumes required")."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from storio_archiver.p5.ops.base import OpContext

REMIND_EVERY_SECONDS = 600
UNKNOWN = "?"
_POOL_RE = re.compile(r"Volumes required in pool\s+(.+?)\s*(?:->|$)", re.MULTILINE)
_VOLUME_RE = re.compile(r"(\S+):\s+found volume\s+(\S+)(?:\s+\(([^)]*)\))?")


@dataclass(frozen=True)
class TapeRequest:
    """O que o relatório diz do pedido de fita: pool pedido, drive e fita que está no drive."""

    pool: str
    drive: str
    volume: str
    seen: int = 1  # quantas vezes o pedido já apareceu no relatório


@dataclass
class TapeWaitState:
    """O que o monitor lembra do pedido de fita entre um ciclo e outro."""

    since: float | None = None
    last_warned: float | None = None
    request: TapeRequest | None = None
    resolved_seen: int = 0  # pedidos já atendidos (o relatório guarda as linhas antigas)


def find_request(text: str) -> TapeRequest | None:
    """Devolve o último pedido de fita do relatório, ou None se o P5 não está pedindo fita."""
    pools = _POOL_RE.findall(text or "")
    if not pools:
        return None
    volumes = _VOLUME_RE.findall(text)
    drive, volume = UNKNOWN, UNKNOWN
    if volumes:
        drive, number, label = volumes[-1]
        volume = f"{number} ({label})" if label else number
    return TapeRequest(pools[-1].strip() or UNKNOWN, drive, volume, len(pools))


def is_stalled(
    state: TapeWaitState, request: TapeRequest | None, current_kb: int, previous_kb: int | None
) -> bool:
    """Pedido de fita só conta se for novo e se nada foi gravado desde o ciclo anterior."""
    if request is None or request.seen <= state.resolved_seen:
        return False
    return current_kb <= 0 or (previous_kb is not None and current_kb <= previous_kb)


def track(ctx: OpContext, state: TapeWaitState, job_id: str, request: TapeRequest | None, now: float) -> None:
    """Atualiza o estado e registra início, lembrete a cada 10 min e fim da espera por fita."""
    if request is None:
        if state.since is not None:
            minutes = int((now - state.since) // 60)
            msg = f"P5 aceitou a fita; Job {job_id} voltou a gravar após {minutes} min de espera."
            ctx.log.extra("info", msg, f"minutos={minutes}", code="P5-MON-TAPE-OK")
            state.resolved_seen = state.request.seen if state.request else state.resolved_seen
        state.since, state.last_warned, state.request = None, None, None
        return
    if state.since is None:
        state.since = now
    state.request = request
    if state.last_warned is None or now - state.last_warned >= REMIND_EVERY_SECONDS:
        state.last_warned = now
        _warn(ctx, job_id, request, int((now - state.since) // 60))


def _warn(ctx: OpContext, job_id: str, request: TapeRequest, minutes: int) -> None:
    """Avisa que o job está parado esperando fita e o que fazer."""
    msg = (
        f"Job P5 {job_id} parado: o P5 pede fita gravável do pool {request.pool} "
        f"(drive: {request.drive}; fita no drive: {request.volume}; há {minutes} min). "
        "Coloque uma fita desse pool no drive ou resolva o pedido no P5."
    )
    dev = f"pool={request.pool}, drive={request.drive}, volume={request.volume}, minutos={minutes}"
    ctx.log.extra("warning", msg, dev, code="P5-MON-TAPE-WAIT")


def payload(state: TapeWaitState, now: float) -> dict[str, Any] | None:
    """Resumo do pedido para a tela, ou None quando o P5 não está esperando fita."""
    if state.request is None or state.since is None:
        return None
    request = state.request
    minutes = int((now - state.since) // 60)
    return {"pool": request.pool, "drive": request.drive, "volume": request.volume, "minutes": minutes}

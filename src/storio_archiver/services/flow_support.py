"""Apoio da thread do fluxo: o plano do início aceito e o pedido de manter o computador acordado."""

from __future__ import annotations

from dataclasses import dataclass

from storio_archiver.logs.api import get_logger
from storio_archiver.services import flow_texts as texts
from storio_archiver.services.runtime import AwakeLike

LOG_AREA = "services"


@dataclass(frozen=True)
class RunPlan:
    """O que a thread do fluxo precisa saber do início aceito."""

    mode: str
    origin: str
    interactive: bool
    ignore_schedule: bool


def acquire_awake(awake: AwakeLike) -> bool:
    """Pede para o computador não suspender; falha vira aviso e o fluxo segue."""
    acquired = False
    try:
        acquired = bool(awake.acquire(texts.AWAKE_REASON))
        dev = "o pedido foi recusado pelo sistema"
    except Exception as exc:
        dev = f"{type(exc).__name__}: {exc}"
    if not acquired:
        msg = "Não foi possível impedir a suspensão do computador durante a gravação."
        get_logger(LOG_AREA).warning(msg, dev, code="SVC-AWAKE-FAIL")
    return acquired


def release_awake(awake: AwakeLike) -> None:
    """Devolve o pedido de manter acordado (na mesma thread que pediu); erro fica só no log."""
    try:
        awake.release()
    except Exception as exc:
        dev = f"{type(exc).__name__}: {exc}"
        msg = "Não foi possível devolver o pedido de manter o computador acordado."
        get_logger(LOG_AREA).warning(msg, dev, code="SVC-AWAKE-FAIL")

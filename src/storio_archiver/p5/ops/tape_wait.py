"""Reconhece no relatório do job quando o P5 está parado: sem fita gravável ou sem drive livre.

O relatório do P5 mostra só o momento atual e alterna entre o pedido ("Volumes required…", "Cannot
obtain stream…") e a checagem do drive ("taking inventory", "found volume…"). Por isso a espera só
termina quando o P5 começa a gravar ou o job acaba; as linhas da checagem não mudam o estado.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from storio_archiver.p5.ops.base import OpContext

REMIND_EVERY_SECONDS = 600
UNKNOWN = "?"
KIND_TAPE = "tape"  # "Volumes required in pool X": nenhuma fita do pool serve para gravar
KIND_DRIVE = "drive"  # "Cannot obtain stream…": drives/streams ocupados com outro trabalho
NEUTRAL = "neutral"
WRITING = "writing"
_TAPE_RE = re.compile(r"Volumes required in pool\s+(.+?)\s*(?:->|$)", re.MULTILINE)
_DRIVE_RE = re.compile(r"Cannot obtain stream to mount pool\s+(.+?)\s*(?:->|$)", re.MULTILINE)
_DRIVE_MARK = "drives currently in use"
_MOUNT_RE = re.compile(r"Mounting pool\s+(.+?)\s+for writing")
_VOLUME_RE = re.compile(r"(\S+):\s+found volume\s+(\S+)(?:\s+\(([^)]*)\))?")
_WRITING_MARKS: tuple[str, ...] = ("Save progress", ": save ", "Positioning volume")


@dataclass(frozen=True)
class Reading:
    """O que um relatório diz: tipo (fita, drive, escrita ou neutro), pool, drive e fita vistos."""

    kind: str
    pool: str = ""
    drive: str = ""
    volume: str = ""


@dataclass
class TapeWaitState:
    """O que o monitor lembra da espera entre um ciclo e outro."""

    kind: str = ""
    pool: str = UNKNOWN
    drive: str = UNKNOWN
    volume: str = UNKNOWN
    since: float | None = None
    last_warned: float | None = None


def read_report(text: str) -> Reading:
    """Classifica o relatório do P5 e tira dele o pool, o drive e a fita, quando aparecem."""
    text = text or ""
    drive, volume = "", ""
    found = _VOLUME_RE.findall(text)
    if found:
        drive, number, label = found[-1]
        volume = f"{number} ({label})" if label else number
    mount = _MOUNT_RE.findall(text)
    pool = mount[-1].strip() if mount else ""
    if any(mark in text for mark in _WRITING_MARKS):
        return Reading(WRITING, pool, drive, volume)
    tape = _TAPE_RE.findall(text)
    if tape:
        return Reading(KIND_TAPE, tape[-1].strip(), drive, volume)
    stream = _DRIVE_RE.findall(text)
    if stream or _DRIVE_MARK in text:
        return Reading(KIND_DRIVE, stream[-1].strip() if stream else pool, drive, volume)
    return Reading(NEUTRAL, pool, drive, volume)


def track(ctx: OpContext, state: TapeWaitState, job_id: str, reading: Reading, now: float) -> None:
    """Atualiza a espera: começa no pedido, segue nas linhas neutras e termina quando o P5 grava."""
    state.drive = reading.drive or state.drive
    state.volume = reading.volume or state.volume
    if reading.kind == WRITING:
        finish(ctx, state, job_id, now)
        return
    if reading.kind == NEUTRAL:
        return
    changed = reading.kind != state.kind
    state.pool = reading.pool or state.pool
    state.kind = reading.kind
    if state.since is None:
        state.since = now
    if changed or state.last_warned is None or now - state.last_warned >= REMIND_EVERY_SECONDS:
        state.last_warned = now
        _warn(ctx, state, job_id, now)


def finish(ctx: OpContext, state: TapeWaitState, job_id: str, now: float) -> None:
    """Encerra a espera (se havia) e registra quanto tempo o P5 ficou parado."""
    if state.since is not None:
        minutes = int((now - state.since) // 60)
        msg = f"P5 voltou a gravar o Job {job_id} depois de {minutes} min parado."
        ctx.log.extra("info", msg, f"minutos={minutes}, tipo={state.kind}", code="P5-MON-TAPE-OK")
    state.kind, state.since, state.last_warned = "", None, None


def _warn(ctx: OpContext, state: TapeWaitState, job_id: str, now: float) -> None:
    """Avisa que o job está parado no P5, por quê e o que fazer."""
    minutes = int((now - (state.since or now)) // 60)
    where = f"drive: {state.drive}; fita no drive: {state.volume}; há {minutes} min"
    dev = (
        f"tipo={state.kind}, pool={state.pool}, drive={state.drive}, volume={state.volume}, minutos={minutes}"
    )
    if state.kind == KIND_TAPE:
        msg = (
            f"Job P5 {job_id} parado: o P5 pede fita gravável do pool {state.pool} ({where}). "
            "Coloque uma fita desse pool no drive ou resolva o pedido no P5."
        )
        ctx.log.extra("warning", msg, dev, code="P5-MON-TAPE-WAIT")
        return
    msg = (
        f"Job P5 {job_id} parado: todos os drives do pool {state.pool} estão em uso ({where}). "
        "Veja no P5 qual trabalho está usando o drive."
    )
    ctx.log.extra("warning", msg, dev, code="P5-MON-DRIVE-BUSY")


def payload(state: TapeWaitState, now: float) -> dict[str, Any] | None:
    """Resumo da espera para a tela, ou None quando o P5 não está parado."""
    if state.since is None:
        return None
    minutes = int((now - state.since) // 60)
    return {
        "kind": state.kind,
        "pool": state.pool,
        "drive": state.drive,
        "volume": state.volume,
        "minutes": minutes,
    }

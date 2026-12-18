"""Testes da tela quando o P5 pede fita: velocidade, tempo restante e frase do item trocam de texto."""

from __future__ import annotations

from datetime import datetime

from storio_archiver.services import text_codes
from storio_archiver.services.state import FlowState, begin_run, reduce_flow

NOW = datetime(2026, 12, 18, 15, 0, 0)
TAPE = {
    "kind": "tape",
    "pool": "archive-manual",
    "drive": "sg1",
    "volume": "10180 (archive-manual.0125)",
    "minutes": 12,
}
PROGRESS = {"job_id": "12144", "status": "running", "pct": 0, "elapsed": 720, "eta": 0, "speed": 0.0}


def _recording() -> FlowState:
    """Estado com um item em gravação."""
    state = begin_run(FlowState(), "live", "PRODUÇÃO/LIVE", False, NOW)
    state = reduce_flow(state, "START", {"total_items": 1}, processar_logado=False, now=NOW)
    return reduce_flow(state, "START_ITEM", {"index": 1, "path": "Y:\\A"}, processar_logado=False, now=NOW)


def _progress(state: FlowState, data: dict[str, object]) -> FlowState:
    """Aplica um JOB_PROGRESS."""
    return reduce_flow(state, "JOB_PROGRESS", data, processar_logado=False, now=NOW)


def test_tape_wait_replaces_speed_eta_and_status() -> None:
    """Com o pedido de fita a tela diz o que está acontecendo em vez de 0 % e "Falta ~0s"."""
    state = _progress(_recording(), {**PROGRESS, "tape_wait": TAPE})
    assert state.tape_wait == {key: str(value) for key, value in TAPE.items()}
    assert state.speed_text == "Parado: sem fita"
    assert state.eta_text == "Aguardando fita do pool archive-manual"
    assert state.status_text.startswith("P5 aguardando fita gravável do pool archive-manual há 12 min")


def test_tape_wait_clears_when_writing_returns() -> None:
    """Quando o progresso volta sem pedido de fita, a tela volta aos textos de gravação."""
    state = _progress(_recording(), {**PROGRESS, "tape_wait": TAPE})
    state = _progress(state, {**PROGRESS, "pct": 5, "speed": 150.0})
    assert state.tape_wait is None
    assert state.speed_text == "150.0 MB/s"


def test_tape_wait_texts_are_translatable() -> None:
    """Os três textos novos casam com um modelo, para a tela em inglês traduzir."""
    state = _progress(_recording(), {**PROGRESS, "tape_wait": TAPE})
    assert text_codes.match("flow.status_text", state.status_text)[0][0] == "flow.status_text.tape_wait"
    assert text_codes.match("flow.speed_text", state.speed_text)[0][0] == "flow.speed_text.tape_wait"
    assert text_codes.match("flow.eta_text", state.eta_text)[0][0] == "flow.eta_text.tape_wait"


def test_drive_busy_uses_its_own_texts() -> None:
    """Drive ocupado tem frase, velocidade e tempo restante próprios, também traduzíveis."""
    state = _progress(_recording(), {**PROGRESS, "tape_wait": {**TAPE, "kind": "drive"}})
    assert state.speed_text == "Parado: drive ocupado"
    assert state.eta_text == "Aguardando drive livre"
    assert text_codes.match("flow.status_text", state.status_text)[0][0] == "flow.status_text.drive_busy"

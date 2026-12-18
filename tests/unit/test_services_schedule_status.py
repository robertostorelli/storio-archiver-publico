"""Frase de estado do agendador (função pura): estados, meia-noite, início igual ao fim e contagem."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pytest

from storio_archiver.archive.schedule import is_within_schedule
from storio_archiver.services import schedule_status as sch
from storio_archiver.services.schedule_status import schedule_status

NIGHT = {"scheduler_enabled": True, "scheduler_start": "21:00", "scheduler_end": "06:00"}
DAY = {"scheduler_enabled": True, "scheduler_start": "09:00", "scheduler_end": "17:30"}
ALWAYS = {"scheduler_enabled": True, "scheduler_start": "08:00", "scheduler_end": "08:00"}
IDLE: dict[str, Any] = {"busy": False, "phase": "idle", "item_active": False, "waiting": None}
WAITING = {"busy": True, "phase": "waiting", "item_active": False, "waiting": {"variant": "outside"}}
RUNNING = {"busy": True, "phase": "running", "item_active": True, "waiting": None}


def at(hour: int, minute: int = 0, second: int = 0, day: int = 18) -> datetime:
    """Um instante de 18/12/2026 (o dia dos logs do dono)."""
    return datetime(2026, 12, day, hour, minute, second)


def test_desligado_sem_e_com_fluxo() -> None:
    """Desligado: a frase diz que só grava no clique; com fluxo, que a fila segue sem esperar horário."""
    off = {**NIGHT, "scheduler_enabled": False}
    idle = schedule_status(IDLE, off, at(15))
    assert (idle["state"], idle["summary"], idle["button"]) == ("off", "off", "plain")
    assert idle["text"] == sch.TEXT_OFF and idle["waiting"] is False
    running = schedule_status(RUNNING, off, at(23))
    assert running["state"] == "off_running" and running["text"] == sch.TEXT_OFF_RUNNING


def test_ligado_sem_nada_programado_o_caso_dos_logs() -> None:
    """Ligado e nada rodando (17/12): a frase manda clicar em Programar gravação e o botão muda."""
    out = schedule_status(IDLE, NIGHT, at(15, 48))
    assert out["state"] == "unarmed" and out["summary"] == "unarmed" and out["button"] == "program"
    assert out["text"] == "Ligado, mas nada programado: clique em Programar gravação."
    inside = schedule_status(IDLE, NIGHT, at(22))
    assert inside["state"] == "unarmed_inside" and inside["button"] == "inside"
    assert "já é horário de gravar" in inside["text"]


@pytest.mark.parametrize(
    ("now", "text", "day", "minutes"),
    [
        (at(15, 48), "Programado: começa hoje às 21:00 (em 5 h 12 min).", "today", 312),
        (at(20, 59, 30), "Programado: começa hoje às 21:00 (em 1 min).", "today", 1),
        (at(6, 1), "Programado: começa hoje às 21:00 (em 14 h 59 min).", "today", 899),
        (at(13, 0), "Programado: começa hoje às 21:00 (em 8 h).", "today", 480),
    ],
)
def test_programado_fora_da_janela_com_contagem(now: datetime, text: str, day: str, minutes: int) -> None:
    """Fluxo em espera fora da janela: "Programado: começa hoje às 21:00 (em …)"; espera = waiting."""
    out = schedule_status(WAITING, NIGHT, now)
    assert out["state"] == "armed" and out["summary"] == "armed" and out["waiting"] is True
    assert (out["text"], out["next_day"], out["minutes_left"]) == (text, day, minutes)
    assert out["button"] == "plain"


def test_programado_para_amanha() -> None:
    """Janela no mesmo dia que já passou: o próximo início é amanhã."""
    out = schedule_status(WAITING, DAY, at(18))
    assert out["text"] == "Programado: começa amanhã às 09:00 (em 15 h)." and out["next_day"] == "tomorrow"
    early = schedule_status(
        WAITING, {**DAY, "scheduler_start": "00:00", "scheduler_end": "06:00"}, at(23, 30)
    )
    assert early["text"] == "Programado: começa amanhã às 00:00 (em 30 min)."


@pytest.mark.parametrize(
    ("now", "left"),
    [(at(23), "7 h"), (at(3), "3 h"), (at(21), "9 h"), (at(5, 59, 10), "1 min")],
)
def test_gravando_dentro_da_janela_que_cruza_a_meia_noite(now: datetime, left: str) -> None:
    """Dentro da janela 21:00–06:00, antes e depois da meia-noite: "Gravando no horário, até 06:00"."""
    out = schedule_status(RUNNING, NIGHT, now)
    assert out["state"] == "recording" and out["summary"] == "running" and out["inside"] is True
    assert out["text"] == f"Gravando no horário, até 06:00 (faltam {left})."


def test_vigiando_e_falha_temporaria_dentro_da_janela() -> None:
    """Espera de 300 s com fila vazia ou falha: a frase usa a variante que o fluxo publicou."""
    idle = {**WAITING, "waiting": {"variant": "idle"}}
    retry = {**WAITING, "waiting": {"variant": "retry"}}
    assert schedule_status(idle, NIGHT, at(1))["text"] == sch.TEXT_WATCHING.format(fim="06:00")
    assert schedule_status(retry, NIGHT, at(1))["state"] == "retry"
    assert schedule_status(idle, ALWAYS, at(1))["text"] == sch.TEXT_WATCHING_ALWAYS
    stale = schedule_status(WAITING, NIGHT, at(21, 0, 2))  # a espera acaba na próxima batida de 5 s
    assert stale["state"] == "recording" and stale["waiting"] is False


def test_terminando_o_item_depois_do_fim_e_parando() -> None:
    """Item que passou do fim: termina e espera de novo; parada pedida: "Parando"."""
    late = schedule_status(RUNNING, NIGHT, at(6, 30))
    assert late["state"] == "finishing" and late["waiting"] is False and "às 21:00" in late["text"]
    stopping = schedule_status({**WAITING, "stop_requested": True}, NIGHT, at(15))
    assert stopping["state"] == "stopping" and stopping["summary"] == "stopping"
    assert stopping["waiting"] is False and stopping["text"] == sch.TEXT_STOPPING


def test_inicio_igual_ao_fim_e_sempre_ativo() -> None:
    """Início igual ao fim: dia todo, nunca "programado" fora da janela, uma barra cheia."""
    out = schedule_status(RUNNING, ALWAYS, at(3))
    assert out["state"] == "recording" and out["text"] == sch.TEXT_RECORDING_ALWAYS
    assert out["segments"] == [[0, 1440]] and out["window_text"] == "O dia todo (início igual ao fim)"
    assert schedule_status(IDLE, ALWAYS, at(3))["button"] == "inside"


@pytest.mark.parametrize(
    ("start", "end", "segments", "text"),
    [
        ("21:00", "06:00", [[1260, 180], [0, 360]], "9 h, passa da meia-noite"),
        ("22:30", "05:00", [[1350, 90], [0, 300]], "6 h 30 min, passa da meia-noite"),
        ("18:00", "00:00", [[1080, 360]], "6 h, passa da meia-noite"),
        ("09:00", "17:30", [[540, 510]], "8 h 30 min, no mesmo dia"),
        ("00:00", "06:00", [[0, 360]], "6 h, no mesmo dia"),
    ],
)
def test_linha_do_tempo_e_duracao(start: str, end: str, segments: list[list[int]], text: str) -> None:
    """Trechos em minutos do dia (dois quando cruza a meia-noite) e a duração escrita."""
    out = schedule_status(IDLE, {**NIGHT, "scheduler_start": start, "scheduler_end": end}, at(12, 34))
    assert out["segments"] == segments and out["window_text"] == text and out["now_minute"] == 754


@pytest.mark.parametrize(
    ("start", "end"), [("21:00", "06:00"), ("09:00", "17:30"), ("08:00", "08:00"), ("00:00", "00:01")]
)
@pytest.mark.parametrize("minute", range(0, 1440, 7))
def test_mesma_regra_de_dentro_da_janela_que_o_fluxo(start: str, end: str, minute: int) -> None:
    """Dentro da janela é exatamente o is_within_schedule do archive, minuto a minuto."""
    now = at(minute // 60, minute % 60)
    out = schedule_status(IDLE, {**NIGHT, "scheduler_start": start, "scheduler_end": end}, now)
    assert out["inside"] is is_within_schedule(start, end, now)[0]


def test_horario_torto_libera_como_no_legado_e_entrada_estranha() -> None:
    """Horário ilegível vale como dentro (o fluxo libera); retrato que não é dicionário não quebra."""
    out = schedule_status(IDLE, {**NIGHT, "scheduler_start": "xx"}, at(3))
    assert out["inside"] is True and out["segments"] == [[0, 1440]]
    assert schedule_status(None, None, at(3))["state"] == "off"  # type: ignore[arg-type]


def test_duracao_escrita() -> None:
    """Horas e minutos, nunca zero."""
    assert [sch.duration_text(m) for m in (0, 1, 59, 60, 61, 312)] == [
        "1 min",
        "1 min",
        "59 min",
        "1 h",
        "1 h 1 min",
        "5 h 12 min",
    ]

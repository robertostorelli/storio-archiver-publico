"""Frase de estado do agendador: função pura sobre fluxo, configuração e hora (a regra da janela do fluxo)."""

from __future__ import annotations

import math
from datetime import datetime, timedelta
from datetime import time as dt_time
from typing import Any

from storio_archiver.archive.schedule import RULE_ALWAYS, RULE_OVERNIGHT, window_rule
from storio_archiver.services import flow_texts as ft

DAY_MINUTES = 24 * 60
STATE_OFF = "off"
STATE_OFF_RUNNING = "off_running"
STATE_UNARMED = "unarmed"
STATE_UNARMED_INSIDE = "unarmed_inside"
STATE_ARMED = "armed"
STATE_RECORDING = "recording"
STATE_FINISHING = "finishing"
STATE_WATCHING = "watching"
STATE_RETRY = "retry"
STATE_STOPPING = "stopping"
BUTTON_PLAIN = "plain"
BUTTON_PROGRAM = "program"
BUTTON_INSIDE = "inside"
DAY_TODAY = "today"
DAY_TOMORROW = "tomorrow"
SUMMARY_OFF = "off"
SUMMARY_UNARMED = "unarmed"
SUMMARY_ARMED = "armed"
SUMMARY_RUNNING = "running"
SUMMARY_STOPPING = "stopping"
SUMMARIES = {
    STATE_OFF: SUMMARY_OFF,
    STATE_OFF_RUNNING: SUMMARY_OFF,
    STATE_UNARMED: SUMMARY_UNARMED,
    STATE_UNARMED_INSIDE: SUMMARY_UNARMED,
    STATE_ARMED: SUMMARY_ARMED,
    STATE_STOPPING: SUMMARY_STOPPING,
}

TEXT_OFF = "Desligado: a gravação só começa quando você clicar em Iniciar gravação real."
TEXT_OFF_RUNNING = "Desligado: a gravação em andamento segue a fila sem esperar horário."
TEXT_UNARMED = "Ligado, mas nada programado: clique em Programar gravação."
TEXT_UNARMED_INSIDE = "Ligado, mas nada programado: já é horário de gravar, clique em Iniciar gravação real."
TEXT_ARMED_TODAY = "Programado: começa hoje às {inicio} (em {tempo})."
TEXT_ARMED_TOMORROW = "Programado: começa amanhã às {inicio} (em {tempo})."
TEXT_RECORDING = "Gravando no horário, até {fim} (faltam {tempo})."
TEXT_RECORDING_ALWAYS = "Gravando no horário (o dia todo)."
TEXT_FINISHING = "Terminando o item atual; depois o app espera o horário de novo, às {inicio}."
TEXT_WATCHING = "No horário, até {fim}: fila vazia, o app confere a planilha de novo a cada 5 minutos."
TEXT_WATCHING_ALWAYS = (
    "No horário (o dia todo): fila vazia, o app confere a planilha de novo a cada 5 minutos."
)
TEXT_RETRY = "No horário, até {fim}: falha temporária, o app tenta de novo em 5 minutos."
TEXT_RETRY_ALWAYS = "No horário (o dia todo): falha temporária, o app tenta de novo em 5 minutos."
TEXT_STOPPING = "Parando: o app não vai gravar até você programar de novo."
WINDOW_OVERNIGHT = "{tempo}, passa da meia-noite"
WINDOW_SAME_DAY = "{tempo}, no mesmo dia"
WINDOW_ALWAYS = "O dia todo (início igual ao fim)"
DURATION_HOURS = "{h} h"
DURATION_MINUTES = "{m} min"


def duration_text(minutes: int) -> str:
    """Escreve uma duração em horas e minutos: "5 h 12 min", "5 h" ou "12 min" (mínimo 1 min)."""
    hours, rest = divmod(max(1, int(minutes)), 60)
    parts = [DURATION_HOURS.format(h=hours)] if hours else []
    if rest:
        parts.append(DURATION_MINUTES.format(m=rest))
    return " ".join(parts)


def parse_clock(text: str) -> dt_time | None:
    """Lê HH:MM como o agendador do fluxo; texto torto devolve None."""
    try:
        hour, minute = [int(piece) for piece in str(text).strip().split(":")]
        return dt_time(hour, minute)
    except (TypeError, ValueError):
        return None


def minutes_until(now: datetime, target: dt_time) -> tuple[int, bool]:
    """Minutos (arredondados para cima) até a próxima vez que o relógio marca `target`, e se é amanhã."""
    moment = now.replace(hour=target.hour, minute=target.minute, second=0, microsecond=0)
    if moment < now:
        moment += timedelta(days=1)
    seconds = (moment - now).total_seconds()
    return math.ceil(seconds / 60), moment.date() != now.date()


def window_segments(start: dt_time | None, end: dt_time | None) -> list[list[int]]:
    """Trechos [início, largura] da janela em minutos do dia (dois quando cruza a meia-noite)."""
    if start is None or end is None or start == end:
        return [[0, DAY_MINUTES]]
    first, last = start.hour * 60 + start.minute, end.hour * 60 + end.minute
    if start < end:
        return [[first, last - first]]
    pieces = [[first, DAY_MINUTES - first], [0, last]]
    return [piece for piece in pieces if piece[1] > 0]


def window_text(start: dt_time | None, end: dt_time | None) -> str:
    """Duração da janela: "9 h, passa da meia-noite", "8 h, no mesmo dia" ou o dia todo."""
    if start is None or end is None or start == end:
        return WINDOW_ALWAYS
    total = sum(width for _first, width in window_segments(start, end))
    template = WINDOW_OVERNIGHT if start > end else WINDOW_SAME_DAY
    return template.format(tempo=duration_text(total))


def inside_window(start: dt_time | None, end: dt_time | None, now: datetime) -> tuple[bool, str]:
    """Aplica a mesma regra do fluxo (archive.schedule.window_rule); horário torto libera, como no legado."""
    if start is None or end is None:
        return True, RULE_ALWAYS
    return window_rule(start, end, now.time())


def _off_state(flow: dict[str, Any]) -> str:
    """Agendador desligado: com fluxo rodando, a fila segue sem esperar horário."""
    return STATE_OFF_RUNNING if flow.get("busy") else STATE_OFF


def _running_state(flow: dict[str, Any], inside: bool) -> str:
    """Agendador ligado com fluxo: programado, gravando, terminando o item, vigiando ou parando."""
    if flow.get("stop_requested"):
        return STATE_STOPPING
    if not inside:
        return STATE_FINISHING if flow.get("item_active") else STATE_ARMED
    waiting = flow.get("waiting") or {}
    if flow.get("phase") == ft.PHASE_WAITING and not flow.get("item_active"):
        if waiting.get("variant") == ft.WAIT_IDLE:
            return STATE_WATCHING
        if waiting.get("variant") == ft.WAIT_RETRY:
            return STATE_RETRY
    return STATE_RECORDING


def pick_state(flow: dict[str, Any], enabled: bool, inside: bool) -> str:
    """Escolhe o estado do agendador a partir do fluxo, da caixa e de estar dentro da janela."""
    if not enabled:
        return _off_state(flow)
    if flow.get("busy"):
        return _running_state(flow, inside)
    return STATE_UNARMED_INSIDE if inside else STATE_UNARMED


def phrase(state: str, rule: str, start_text: str, end_text: str, now: datetime) -> tuple[str, str, int]:
    """Monta a frase do estado e devolve (frase, dia do próximo início, minutos que faltam)."""
    start, end = parse_clock(start_text), parse_clock(end_text)
    always = rule == RULE_ALWAYS
    if state == STATE_ARMED and start is not None:
        minutes, tomorrow = minutes_until(now, start)
        template = TEXT_ARMED_TOMORROW if tomorrow else TEXT_ARMED_TODAY
        day = DAY_TOMORROW if tomorrow else DAY_TODAY
        return template.format(inicio=start_text, tempo=duration_text(minutes)), day, minutes
    if state == STATE_RECORDING and not always and end is not None:
        minutes, _tomorrow = minutes_until(now, end)
        return TEXT_RECORDING.format(fim=end_text, tempo=duration_text(minutes)), "", minutes
    fixed = {
        STATE_OFF: TEXT_OFF,
        STATE_OFF_RUNNING: TEXT_OFF_RUNNING,
        STATE_UNARMED: TEXT_UNARMED,
        STATE_UNARMED_INSIDE: TEXT_UNARMED_INSIDE,
        STATE_FINISHING: TEXT_FINISHING,
        STATE_STOPPING: TEXT_STOPPING,
        STATE_WATCHING: TEXT_WATCHING_ALWAYS if always else TEXT_WATCHING,
        STATE_RETRY: TEXT_RETRY_ALWAYS if always else TEXT_RETRY,
    }
    text = fixed.get(state, TEXT_RECORDING_ALWAYS)
    return text.format(inicio=start_text, fim=end_text), "", 0


def button_of(state: str, inside: bool) -> str:
    """Rótulo do botão principal: Programar (fora do horário), Iniciar dentro do horário ou o comum."""
    if state == STATE_UNARMED:
        return BUTTON_PROGRAM
    if state == STATE_UNARMED_INSIDE:
        return BUTTON_INSIDE
    return BUTTON_PLAIN


def schedule_status(flow: dict[str, Any], settings: dict[str, Any], now: datetime) -> dict[str, Any]:
    """Retrato do agendador para a tela: estado, frase, botão, resumo da barra e a linha do tempo."""
    flow = flow if isinstance(flow, dict) else {}
    settings = settings if isinstance(settings, dict) else {}
    enabled = bool(settings.get("scheduler_enabled"))
    start_text = str(settings.get("scheduler_start") or "")
    end_text = str(settings.get("scheduler_end") or "")
    start, end = parse_clock(start_text), parse_clock(end_text)
    inside, rule = inside_window(start, end, now)
    state = pick_state(flow, enabled, inside)
    text, day, minutes = phrase(state, rule, start_text, end_text, now)
    return {
        "state": state,
        "summary": SUMMARIES.get(state, SUMMARY_RUNNING),
        "button": button_of(state, inside),
        "enabled": enabled,
        "inside": inside,
        "overnight": rule == RULE_OVERNIGHT,
        "waiting": state == STATE_ARMED,
        "start": start_text,
        "end": end_text,
        "next_day": day,
        "minutes_left": minutes,
        "text": text,
        "window_text": window_text(start, end),
        "segments": window_segments(start, end),
        "now_minute": now.hour * 60 + now.minute,
    }

"""Agendador da Gravação: formulário único (caixa e horário), confirmação de programar e de desligar."""

from __future__ import annotations

from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse, Response

from storio_archiver.services.schedule_service import (
    ARMED,
    ASK_ARM,
    ASK_DISABLE,
    CANCELLED,
    CHOICES,
    CONFIRM_READ_ONLY,
    RUN_NOW,
    SAVED_ONLY,
    SAVED_RUNNING,
    ScheduleRequest,
)
from storio_archiver.web.actions import SETTING_SAVED, Action, Flash, checked, show
from storio_archiver.web.context import context_of
from storio_archiver.web.i18n import N_
from storio_archiver.web.routes.pages import MAX_TIME_CHARS, RECORDING, gravacao_page
from storio_archiver.web.security import ROLE_CONTROL, Access, require_role
from storio_archiver.web.state import page_snapshot

router = APIRouter()
CONTROL = require_role(ROLE_CONTROL)
CONFIRM_SCHEDULE = "/gravacao/agendador/confirmar"
KIND_ARM = "programar"
KIND_DISABLE = "desligar"
ASKS = {ASK_ARM: KIND_ARM, ASK_DISABLE: KIND_DISABLE}
CANCELLED_FLASH: Flash = (
    "info",
    N_("Programação cancelada. O app não vai gravar até você programar de novo."),
    "",
)
SCHEDULER_MESSAGES: dict[str, Flash] = {
    **SETTING_SAVED,
    "invalid": ("atencao", N_("Horário inválido. Use HH:MM, de 00:00 a 23:59."), ""),
    "busy": ("atencao", N_("Já existe uma gravação em andamento."), ""),
    ARMED: (
        "ok",
        N_("Gravação programada: o app vai gravar sozinho os itens da fila dentro do horário."),
        "",
    ),
    SAVED_ONLY: (
        "info",
        N_("Agendador salvo, mas nada programado: clique em Programar gravação quando quiser gravar."),
        "",
    ),
    CANCELLED: CANCELLED_FLASH,
    RUN_NOW: ("atencao", N_("Agendador desligado: a gravação real segue agora, sem esperar o horário."), ""),
    SAVED_RUNNING: (
        "info",
        N_("Agendador desligado: a gravação em andamento segue a fila sem esperar horário."),
        "",
    ),
}


def schedule_confirm_url(kind: str, inicio: str, fim: str, ativo: bool) -> str:
    """Monta o endereço da confirmação do agendador (programar ou desligar) com os campos recebidos."""
    query = {"tipo": kind, "inicio": inicio, "fim": fim, "ativo": "1" if ativo else ""}
    return f"{CONFIRM_SCHEDULE}?{urlencode(query)}"


def window_detail(inicio: str, fim: str) -> str:
    """Texto curto da janela para o detalhe da mensagem ("21:00–06:00")."""
    return f"{inicio.strip()}–{fim.strip()}"


@router.post("/gravacao/agendador")
def scheduler(
    request: Request,
    access: Annotated[Access, Depends(CONTROL)],
    form_token: Annotated[str, Form()] = "",
    acao: Annotated[str, Form()] = "",
    ativo: Annotated[str, Form()] = "",
    inicio: Annotated[str, Form()] = "",
    fim: Annotated[str, Form()] = "",
    confirmado: Annotated[str, Form()] = "",
    ciente_somente_leitura: Annotated[str, Form()] = "",
) -> Response:
    """Salva caixa e horário juntos; ligar oferece programar e desligar com programação pede confirmação."""
    action = Action(request, access, RECORDING, gravacao_page)
    spent = action.repeated(form_token)
    if spent is not None:
        return spent
    if (acao and acao not in CHOICES) or max(len(inicio), len(fim)) > MAX_TIME_CHARS:
        action.invalid()
    enabled = checked(ativo)
    asked = ScheduleRequest(
        enabled,
        inicio,
        fim,
        acao or CHOICES[0],
        action.origin,
        action.interactive,
        confirmado == "1",
        ciente_somente_leitura == "1",
    )
    code = action.services.schedule.save(asked)
    if code in ASKS:
        action.log("confirm")
        return action.redirect(schedule_confirm_url(ASKS[code], inicio, fim, enabled))
    if code == CONFIRM_READ_ONLY:
        kind = KIND_ARM if enabled else KIND_DISABLE
        return action.finish(code, to=schedule_confirm_url(kind, inicio, fim, enabled))
    detail = window_detail(inicio, fim) if code == ARMED else ""
    return action.finish(code, SCHEDULER_MESSAGES, detail=detail)


@router.get(CONFIRM_SCHEDULE)
def confirm_schedule(
    request: Request,
    access: Annotated[Access, Depends(CONTROL)],
    tipo: str = "",
    inicio: str = "",
    fim: str = "",
    ativo: str = "",
) -> Response:
    """Mostra a confirmação do agendador sem JavaScript: programar a gravação ou desligar com programação."""
    if tipo not in (KIND_ARM, KIND_DISABLE) or max(len(inicio), len(fim), len(ativo)) > MAX_TIME_CHARS:
        raise HTTPException(status_code=400)
    runtime = context_of(request).runtime
    cursor, app = page_snapshot(runtime)
    schedule = app.get("schedule") or {}
    stale = app.get("flow", {}).get("busy") if tipo == KIND_ARM else not schedule.get("waiting")
    if stale:
        return RedirectResponse(RECORDING, status_code=303)
    values = {"tipo": tipo, "inicio": inicio, "fim": fim, "ativo": checked(ativo)}
    return show(
        request, access, "agendador_confirmar.html", pagina="gravacao", cursor=cursor, app=app, **values
    )

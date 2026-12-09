"""Ações da Gravação: iniciar, parar, dispensar o resultado, Processar Logado e agendador."""

from __future__ import annotations

from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import Response

from storio_archiver.web.actions import COMMON, SETTING_SAVED, Action, Flash, checked, worst
from storio_archiver.web.i18n import N_
from storio_archiver.web.routes.pages import (
    CONFIRM,
    MAX_TIME_CHARS,
    MODE_DRYRUN,
    MODE_DRYRUN_SHEET,
    MODE_LIVE,
    RECORDING,
    gravacao_page,
    sheet_simulation_allowed,
)
from storio_archiver.web.security import ROLE_CONTROL, Access, require_role

router = APIRouter()
CONTROL = require_role(ROLE_CONTROL)
SIMULATIONS = (MODE_DRYRUN, MODE_DRYRUN_SHEET)
BUSY: Flash = ("atencao", N_("Já existe uma gravação em andamento."), "")
START_MESSAGES: dict[str, dict[str, Flash]] = {
    MODE_LIVE: {
        "started": ("ok", N_("Gravação iniciada."), ""),
        "busy": BUSY,
        "invalid_mode": ("atencao", N_("Modo de gravação desconhecido."), ""),
    },
    MODE_DRYRUN: {
        "started": ("ok", N_("Simulação iniciada."), ""),
        "busy": BUSY,
        "invalid_mode": ("atencao", N_("Modo de gravação desconhecido."), ""),
    },
    MODE_DRYRUN_SHEET: {
        "started": ("ok", N_("Simulação na planilha iniciada."), ""),
        "busy": BUSY,
        "invalid_mode": ("atencao", N_("Modo de gravação desconhecido."), ""),
    },
}
IGNORED: Flash = ("info", N_("O agendador foi ignorado."), "")
SCHEDULER_MESSAGES: dict[str, Flash] = {
    **SETTING_SAVED,
    "invalid": ("atencao", N_("Horário inválido. Use HH:MM, de 00:00 a 23:59."), ""),
}
STOP_CODES = ("stopping", "already_stopping")
TOGGLE = "alternar"
SAVE = "salvar"


def confirm_url(inicio: str, fim: str, ativo: bool, modo: str = MODE_LIVE, ignorar: bool = False) -> str:
    """Monta o endereço da confirmação (gravação real ou simulação na planilha) com os campos recebidos."""
    query = {"modo": modo, "inicio": inicio, "fim": fim, "ativo": "1" if ativo else ""}
    if modo == MODE_DRYRUN_SHEET:
        query["ignorar"] = "1" if ignorar else ""
    return f"{CONFIRM}?{urlencode(query)}"


def mode_allowed(action: Action, modo: str) -> bool:
    """Diz se o modo pode ser pedido pela tela (simulação só com debug; na planilha, só local)."""
    debug = bool(action.context.runtime.store.current().debug)
    if modo == MODE_DRYRUN_SHEET:
        return sheet_simulation_allowed(debug, action.access)
    return modo == MODE_LIVE or (modo == MODE_DRYRUN and debug)


def unconfirmed(modo: str, confirmado: str, ciente_planilha: str) -> bool:
    """Diz se o início ainda pede a página de confirmação (real sempre; simulação na planilha também)."""
    if modo == MODE_LIVE:
        return confirmado != "1"
    return modo == MODE_DRYRUN_SHEET and (confirmado != "1" or ciente_planilha != "1")


def ignores_schedule(action: Action, modo: str, ignorar_agendador: str) -> bool:
    """Diz se a simulação ignora o agendador (só simulações, com debug e pelo papel local)."""
    debug = bool(action.context.runtime.store.current().debug)
    return checked(ignorar_agendador) and modo in SIMULATIONS and debug and action.access.is_local


@router.post("/gravacao/iniciar")
def start(
    request: Request,
    access: Annotated[Access, Depends(CONTROL)],
    form_token: Annotated[str, Form()] = "",
    modo: Annotated[str, Form()] = "",
    confirmado: Annotated[str, Form()] = "",
    ciente_somente_leitura: Annotated[str, Form()] = "",
    ciente_planilha: Annotated[str, Form()] = "",
    ignorar_agendador: Annotated[str, Form()] = "",
    inicio: Annotated[str, Form()] = "",
    fim: Annotated[str, Form()] = "",
    ativo: Annotated[str, Form()] = "",
) -> Response:
    """Inicia a gravação: a real e a simulação na planilha pedem confirmação; o horário é salvo antes."""
    action = Action(request, access, RECORDING, gravacao_page)
    spent = action.repeated(form_token)
    if spent is not None:
        return spent
    if not mode_allowed(action, modo) or max(len(inicio), len(fim)) > MAX_TIME_CHARS:
        action.invalid()
    enabled = checked(ativo)
    ignore = ignores_schedule(action, modo, ignorar_agendador)
    ask = confirm_url(inicio, fim, enabled, modo, ignore)
    if unconfirmed(modo, confirmado, ciente_planilha):
        action.log("confirm")
        return action.redirect(ask)
    saved = action.services.settings.save_times_on_start(enabled, inicio, fim)
    options = {"origin": action.origin, "interactive": action.interactive}
    options["confirm_read_only"] = ciente_somente_leitura == "1"
    if ignore:
        options["ignore_schedule"] = True
    code = action.services.archive.start(modo, **options)
    if code == "confirm_read_only":
        return action.finish(code, to=ask)
    if saved == "write_failed" and code == "started":
        action.flash(COMMON["write_failed"])
    response = action.finish(code, START_MESSAGES[modo])
    if ignore and code == "started":
        action.flash(IGNORED)
    return response


@router.post("/gravacao/parar")
def stop(
    request: Request,
    access: Annotated[Access, Depends(CONTROL)],
    form_token: Annotated[str, Form()] = "",
) -> Response:
    """Pede a parada do fluxo; a mensagem é o texto de parada do próprio retrato."""
    action = Action(request, access, RECORDING, gravacao_page)
    spent = action.repeated(form_token)
    if spent is not None:
        return spent
    code = action.services.archive.request_stop(action.origin)
    if code in STOP_CODES:
        text = str(action.services.archive.snapshot().get("stop_text") or "")
        return action.finish(code, {code: ("info", text, "")})
    return action.finish(code)


@router.post("/gravacao/dispensar")
def dismiss(
    request: Request,
    access: Annotated[Access, Depends(CONTROL)],
    form_token: Annotated[str, Form()] = "",
) -> Response:
    """Dispensa o resultado final guardado (para todos: o estado é do servidor)."""
    action = Action(request, access, RECORDING, gravacao_page)
    spent = action.repeated(form_token)
    if spent is not None:
        return spent
    return action.finish(action.services.archive.dismiss_result(action.origin))


@router.post("/gravacao/processar-logado")
def processar_logado(
    request: Request,
    access: Annotated[Access, Depends(CONTROL)],
    form_token: Annotated[str, Form()] = "",
    ativo: Annotated[str, Form()] = "",
) -> Response:
    """Liga ou desliga o Processar Logado (vale na hora, inclusive para o fluxo em andamento)."""
    action = Action(request, access, RECORDING, gravacao_page)
    spent = action.repeated(form_token)
    if spent is not None:
        return spent
    code = action.services.settings.set_processar_logado(checked(ativo), action.origin)
    return action.finish(code, SETTING_SAVED)


@router.post("/gravacao/agendador")
def scheduler(
    request: Request,
    access: Annotated[Access, Depends(CONTROL)],
    form_token: Annotated[str, Form()] = "",
    acao: Annotated[str, Form()] = "",
    ativo: Annotated[str, Form()] = "",
    inicio: Annotated[str, Form()] = "",
    fim: Annotated[str, Form()] = "",
) -> Response:
    """Alterna o agendador ou salva o horário (salvar grava também a caixa, para valer sem JavaScript)."""
    action = Action(request, access, RECORDING, gravacao_page)
    spent = action.repeated(form_token)
    if spent is not None:
        return spent
    if acao not in ("", SAVE, TOGGLE):
        action.invalid()
    settings = action.services.settings
    enabled = checked(ativo)
    if acao == TOGGLE:
        return action.finish(settings.set_scheduler_enabled(enabled, action.origin), SCHEDULER_MESSAGES)
    codes = []
    if enabled != bool(settings.snapshot().get("scheduler_enabled")):
        codes.append(settings.set_scheduler_enabled(enabled, action.origin))
    codes.append(settings.save_scheduler(enabled, inicio, fim, action.origin))
    return action.finish(worst(*codes), SCHEDULER_MESSAGES)

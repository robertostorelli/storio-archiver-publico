"""Configurações de rede (só o papel local): acesso pela rede, senha e HTTPS."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import Response

from storio_archiver.web.actions import REJECTED, SAVED_NEXT_OPEN, Action, Flash, checked
from storio_archiver.web.i18n import N_
from storio_archiver.web.routes.settings import SETTINGS, configuracoes_page
from storio_archiver.web.security import (
    ROLE_LOCAL,
    Access,
    hash_password,
    require_role,
    validate_new_password,
)

router = APIRouter()
LOCAL = require_role(ROLE_LOCAL)
SAVE = "salvar"
REMOVE = "remover"
LAN_MESSAGES: dict[str, Flash] = {
    "saved": SAVED_NEXT_OPEN,
    "invalid": ("atencao", N_("Crie uma senha antes de ligar o acesso pela rede."), ""),
}
HTTPS_MESSAGES: dict[str, Flash] = {
    "saved": SAVED_NEXT_OPEN,
    "invalid": REJECTED,
}
PASSWORD_REFUSALS: dict[str, Flash] = {
    "short": ("atencao", N_("A senha precisa ter pelo menos 8 caracteres."), ""),
    "long": ("atencao", N_("A senha pode ter no máximo 1024 caracteres."), ""),
    "mismatch": ("atencao", N_("As duas senhas não são iguais."), ""),
}
PASSWORD_CREATED: Flash = ("ok", N_("Senha criada."), "")
PASSWORD_CHANGED: Flash = (
    "ok",
    N_("Senha trocada. Quem estava conectado pela rede precisa entrar de novo."),
    "",
)
PASSWORD_REMOVED: Flash = ("ok", N_("Senha removida. Ninguém entra pela rede sem senha."), "")


@router.post("/configuracoes/rede")
def lan(
    request: Request,
    access: Annotated[Access, Depends(LOCAL)],
    form_token: Annotated[str, Form()] = "",
    acesso: Annotated[str, Form()] = "",
    controle: Annotated[str, Form()] = "",
) -> Response:
    """Liga ou desliga o acesso e o controle pela rede (a escuta muda na próxima abertura)."""
    action = Action(request, access, SETTINGS, configuracoes_page)
    spent = action.repeated(form_token)
    if spent is not None:
        return spent
    code = action.services.settings.set_lan(checked(acesso), checked(controle), action.origin)
    return action.finish(code, LAN_MESSAGES)


@router.post("/configuracoes/https")
def https(
    request: Request,
    access: Annotated[Access, Depends(LOCAL)],
    form_token: Annotated[str, Form()] = "",
    ativo: Annotated[str, Form()] = "",
) -> Response:
    """Liga ou desliga o HTTPS da escuta de rede (vale na próxima abertura)."""
    action = Action(request, access, SETTINGS, configuracoes_page)
    spent = action.repeated(form_token)
    if spent is not None:
        return spent
    return action.finish(action.services.settings.set_https(checked(ativo), action.origin), HTTPS_MESSAGES)


@router.post("/configuracoes/senha")
def password(
    request: Request,
    access: Annotated[Access, Depends(LOCAL)],
    form_token: Annotated[str, Form()] = "",
    acao: Annotated[str, Form()] = "",
    nova: Annotated[str, Form()] = "",
    repetir: Annotated[str, Form()] = "",
) -> Response:
    """Cria, troca ou remove a senha da rede; o serviço só recebe o hash, nunca a senha."""
    action = Action(request, access, SETTINGS, configuracoes_page)
    spent = action.repeated(form_token)
    if spent is not None:
        return spent
    if acao not in (SAVE, REMOVE):
        action.invalid()
    settings = action.services.settings
    if acao == REMOVE:
        return action.finish(settings.clear_password(action.origin), {"saved": PASSWORD_REMOVED})
    refusal = validate_new_password(nova, repetir)
    if refusal:
        return action.finish(refusal, PASSWORD_REFUSALS)
    had = bool(settings.snapshot().get("password_set"))
    code = settings.set_password_hash(hash_password(nova), action.origin)
    done = PASSWORD_CHANGED if had else PASSWORD_CREATED
    return action.finish(code, {"saved": done, "invalid": REJECTED})

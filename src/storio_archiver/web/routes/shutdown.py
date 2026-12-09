"""Encerrar o app: confirmação em página, só para o papel local e só no modo janela."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import Response

from storio_archiver.web.actions import Action, show
from storio_archiver.web.context import context_of
from storio_archiver.web.security import ROLE_LOCAL, Access, require_role

router = APIRouter()
LOCAL = require_role(ROLE_LOCAL)
QUIT = "/encerrar"
CLOSED = "/encerrado"
WINDOW = "window"
QUIT_REASON = "encerrar pela tela"


def window_only(request: Request) -> None:
    """Responde 404 fora do modo janela (no servidor o encerramento é Ctrl+C)."""
    if context_of(request).runtime.mode != WINDOW:
        raise HTTPException(status_code=404)


@router.get(QUIT)
def quit_page(request: Request, access: Annotated[Access, Depends(LOCAL)]) -> Response:
    """Mostra a confirmação de encerramento (a mesma que a janela abre ao ser fechada com gravação)."""
    window_only(request)
    return show(request, access, "encerrar.html", pagina="")


@router.post(QUIT)
def quit_app(
    request: Request,
    access: Annotated[Access, Depends(LOCAL)],
    form_token: Annotated[str, Form()] = "",
    confirmado: Annotated[str, Form()] = "",
) -> Response:
    """Pede o encerramento do app depois da confirmação; ninguém encerra pela rede."""
    window_only(request)
    action = Action(request, access, QUIT)
    spent = action.repeated(form_token)
    if spent is not None:
        return spent
    if confirmado != "1":
        action.log("confirm")
        return action.redirect()
    action.services.quit.request(QUIT_REASON)
    return action.finish("quit", to=CLOSED)


@router.get(CLOSED)
def closed_page(request: Request, access: Annotated[Access, Depends(LOCAL)]) -> Response:
    """Mostra que o Storio-Archiver foi encerrado."""
    return show(request, access, "encerrado.html", pagina="", app={})

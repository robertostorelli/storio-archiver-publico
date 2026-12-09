"""Entrada e saída: token da janela local, senha pela rede, sair e troca de idioma."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse, Response

from storio_archiver.logs.api import get_logger
from storio_archiver.web import i18n
from storio_archiver.web.context import WebContext, context_of
from storio_archiver.web.i18n import N_
from storio_archiver.web.middleware import session_cookie_name
from storio_archiver.web.security import (
    ROLE_VIEW,
    access_of,
    require_role,
    safe_next,
    tokens_match,
    verify_password,
)
from storio_archiver.web.sessions import KIND_ANON, KIND_LOCAL, KIND_REMOTE, Session

router = APIRouter()
HOME = "/"
LOGIN = "/entrar"
WRONG_PASSWORD = N_("Senha incorreta. Confira e tente de novo.")
TOO_MANY = N_("Muitas tentativas. Espere {segundos} s e tente de novo.")
EXPIRED = N_("A página ficou aberta por muito tempo. Tente de novo.")


def set_session_cookie(request: Request, response: Response, session: Session) -> None:
    """Grava o cookie de sessão: HttpOnly, SameSite=Strict e Secure quando a conexão é HTTPS."""
    response.set_cookie(
        session_cookie_name(request),
        session.id,
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
        path="/",
    )


def set_language_cookie(request: Request, response: Response, lang: str) -> None:
    """Grava a escolha de idioma por um ano."""
    response.set_cookie(
        i18n.COOKIE,
        lang,
        max_age=i18n.COOKIE_AGE,
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
        path="/",
    )


def start_session(request: Request, context: WebContext, kind: str, stamp: str = "") -> Response:
    """Troca a sessão atual por uma nova do tipo pedido e leva para o Início."""
    access = access_of(request)
    context.sessions.destroy(access.session_id)
    session = context.sessions.create(kind, access.client, stamp)
    response = RedirectResponse(HOME, status_code=303)
    set_session_cookie(request, response, session)
    return response


def login_page(
    request: Request, context: WebContext, status: int = 200, erro: str = "", **fields: object
) -> Response:
    """Mostra a página de entrada, abrindo uma sessão anônima para o token do formulário."""
    access = access_of(request)
    session = None
    if not access.session_id:
        session = context.sessions.create(KIND_ANON, access.client)
        access = replace(access, csrf=session.csrf, session_id=session.id)
    settings = context.runtime.store.current()
    response = context.pages.render(
        "entrar.html",
        access,
        status=status,
        erro=erro,
        erro_campos=fields,
        senha_definida=bool(settings.web_password_hash),
        https=request.url.scheme == "https",
    )
    if session is not None:
        set_session_cookie(request, response, session)
    return response


def enter_with_token(request: Request, context: WebContext, token: str, second: str = "") -> Response:
    """Troca o token da janela local por uma sessão; só vale para requisição desta máquina."""
    access = access_of(request)
    if access.loopback and tokens_match(token, context.runtime.local_token):
        if second == "1":
            log_second_opening(access.client)
        get_logger("web").info("Entrada local aceita.", f"cliente={access.client}", code="WEB-LOGIN-OK")
        return start_session(request, context, KIND_LOCAL)
    get_logger("web").warning("Entrada local recusada.", f"cliente={access.client}", code="WEB-LOGIN-FAIL")
    return context.pages.error(
        access,
        403,
        N_("Este endereço de entrada não vale mais"),
        N_("Abra de novo pelo Storio-Archiver deste computador."),
    )


def log_second_opening(client: str) -> None:
    """Registra, na instância viva, que uma segunda abertura chegou até ela (APP-INSTANCE-BUSY)."""
    get_logger("app").warning(
        "Já existe uma instância aberta para esta pasta de dados.",
        f"cliente={client}",
        code="APP-INSTANCE-BUSY",
    )


@router.get(LOGIN)
def login_form(
    request: Request, token: str = "", idioma: str = "", expirou: str = "", segunda: str = ""
) -> Response:
    """Mostra a entrada; aceita o token local (com a marca da segunda abertura) e o idioma por link."""
    context = context_of(request)
    if token:
        return enter_with_token(request, context, token, segunda)
    chosen = i18n.normalize(idioma)
    if chosen:
        response = RedirectResponse(LOGIN, status_code=303)
        set_language_cookie(request, response, chosen)
        return response
    if access_of(request).role:
        return RedirectResponse(HOME, status_code=303)
    return login_page(request, context, erro=EXPIRED if expirou else "")


@router.post(LOGIN)
def login_submit(request: Request, senha: Annotated[str, Form()] = "") -> Response:
    """Confere a senha, uma tentativa por vez e dentro do limite, e abre a sessão de rede."""
    context = context_of(request)
    access = access_of(request)
    log = get_logger("web")
    stored = context.runtime.store.current().web_password_hash
    entered, wait = context.throttle.attempt(
        access.client, lambda: bool(stored) and verify_password(senha, stored)
    )
    if entered:
        log.info("Entrada com senha aceita.", f"cliente={access.client}", code="WEB-LOGIN-OK")
        return start_session(request, context, KIND_REMOTE, stored)
    if wait > 0:
        log.warning(
            "Entrada com senha recusada.",
            f"limite de tentativas; cliente={access.client}",
            code="WEB-LOGIN-FAIL",
        )
        response = login_page(request, context, 429, TOO_MANY, segundos=math.ceil(wait))
        response.headers["Retry-After"] = str(math.ceil(wait))
        return response
    log.warning("Entrada com senha recusada.", f"cliente={access.client}", code="WEB-LOGIN-FAIL")
    return login_page(request, context, 401, WRONG_PASSWORD)


@router.post("/sair", dependencies=[Depends(require_role(ROLE_VIEW))])
def logout(request: Request) -> Response:
    """Encerra a sessão e volta para a entrada."""
    context = context_of(request)
    access = access_of(request)
    context.sessions.destroy(access.session_id)
    get_logger("web").info("Sessão encerrada.", f"cliente={access.client}", code="WEB-LOGOUT")
    response = RedirectResponse(LOGIN, status_code=303)
    response.delete_cookie(session_cookie_name(request), path="/")
    return response


@router.post("/idioma", dependencies=[Depends(require_role(ROLE_VIEW))])
def change_language(
    request: Request, idioma: Annotated[str, Form()] = "", next: Annotated[str, Form()] = HOME
) -> Response:
    """Grava o idioma escolhido e volta para a página de onde veio."""
    response = RedirectResponse(safe_next(next), status_code=303)
    chosen = i18n.normalize(idioma)
    if chosen:
        set_language_cookie(request, response, chosen)
    return response

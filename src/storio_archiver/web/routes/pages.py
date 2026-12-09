"""Páginas da Gravação (a página inicial) e da confirmação da gravação real."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse, Response

from storio_archiver.web import i18n
from storio_archiver.web.actions import checked, show
from storio_archiver.web.context import context_of
from storio_archiver.web.security import ROLE_CONTROL, ROLE_VIEW, Access, require_role
from storio_archiver.web.state import console_lines, page_snapshot

router = APIRouter()
VIEW = require_role(ROLE_VIEW)
CONTROL = require_role(ROLE_CONTROL)
RECORDING = "/gravacao"
CONFIRM = "/gravacao/confirmar"
MODE_LIVE = "live"
MODE_DRYRUN = "dryrun"
MODE_DRYRUN_SHEET = "dryrun_sheet"
MAX_TIME_CHARS = 16


def sheet_simulation_allowed(debug: bool, access: Access) -> bool:
    """Diz se a simulação gravando na planilha aparece e vale: só com debug e só para o papel local."""
    return bool(debug) and access.is_local


def finished_text(app: dict[str, Any], lang: str) -> str:
    """Data e hora do fim da última execução, no formato do idioma ("" sem resultado ou data torta)."""
    result = (app.get("flow") or {}).get("result") or {}
    try:
        moment = datetime.fromisoformat(str(result.get("finished_at") or ""))
    except ValueError:
        return ""
    return i18n.format_datetime(moment, lang)


def gravacao_page(request: Request, access: Access, status: int = 200) -> Response:
    """Renderiza a Gravação: lê o cursor, depois o retrato e por fim as linhas do console."""
    runtime = context_of(request).runtime
    cursor, app = page_snapshot(runtime)
    lines = console_lines(runtime, cursor)
    values = {"cursor": cursor, "app": app, "linhas_log": lines}
    values["terminou_em"] = finished_text(app, access.lang)
    return show(request, access, "gravacao.html", status, pagina="gravacao", **values)


@router.get("/")
def home(request: Request, access: Annotated[Access, Depends(VIEW)]) -> Response:
    """Mostra a Gravação como página inicial (a primeira aba do legado)."""
    return gravacao_page(request, access)


@router.get(RECORDING)
def recording(request: Request, access: Annotated[Access, Depends(VIEW)]) -> Response:
    """Mostra a página Gravação com o estado do momento (o JavaScript mantém ao vivo)."""
    return gravacao_page(request, access)


@router.get(CONFIRM)
def confirm_recording(
    request: Request,
    access: Annotated[Access, Depends(CONTROL)],
    modo: str = "",
    inicio: str = "",
    fim: str = "",
    ativo: str = "",
    ignorar: str = "",
) -> Response:
    """Mostra a confirmação da gravação real ou da simulação na planilha (o caminho sem JavaScript)."""
    runtime = context_of(request).runtime
    sheet = modo == MODE_DRYRUN_SHEET and sheet_simulation_allowed(runtime.store.current().debug, access)
    too_long = max(len(inicio), len(fim), len(ativo), len(ignorar)) > MAX_TIME_CHARS
    if not (modo == MODE_LIVE or sheet) or too_long:
        raise HTTPException(status_code=400)
    cursor, app = page_snapshot(runtime)
    if app.get("flow", {}).get("busy"):
        return RedirectResponse(RECORDING, status_code=303)
    fields = {"inicio": inicio, "fim": fim, "ativo": checked(ativo), "ignorar": checked(ignorar)}
    return show(
        request,
        access,
        "gravacao_confirmar.html",
        pagina="gravacao",
        cursor=cursor,
        app=app,
        modo=modo,
        **fields,
    )

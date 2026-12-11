"""Log: histórico paginado do ingest.log, com filtro e busca, cópia do log inteiro e o .zip para o suporte."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, PlainTextResponse, Response

from storio_archiver.services.settings_log_revert import default_level
from storio_archiver.web import i18n
from storio_archiver.web.actions import ORIGIN_LOCAL, show
from storio_archiver.web.context import context_of
from storio_archiver.web.i18n import N_
from storio_archiver.web.security import ROLE_LOCAL, ROLE_VIEW, Access, require_role
from storio_archiver.web.state import LOG_LEVELS, as_int, log_level, page_snapshot

router = APIRouter()
VIEW = require_role(ROLE_VIEW)
LOCAL = require_role(ROLE_LOCAL)
MAX_QUERY_CHARS = 200
DESTINATIONS = (
    ("ingest", N_("Arquivo ingest.log")),
    ("jsonl", N_("Arquivo JSONL")),
    ("transcript", N_("Transcrição do P5")),
    ("screen", N_("Tela")),
)


def revert_view(app: dict[str, Any], settings: Any, lang: str) -> dict[str, dict[str, str]]:
    """Para cada destino com prazo: o nível padrão para onde volta e a hora, no formato do idioma."""
    view: dict[str, dict[str, str]] = {}
    for destination, when in ((app.get("settings") or {}).get("log_revert") or {}).items():
        try:
            moment = datetime.fromisoformat(str(when))
        except ValueError:
            continue
        hour = i18n.format_time(moment, lang)
        view[str(destination)] = {"nivel": default_level(settings, str(destination)), "hora": hour}
    return view


def level_options(debug: bool) -> list[str]:
    """Lista os níveis que a tela oferece (TRACE só com o debug ligado)."""
    return [name for name in LOG_LEVELS if debug or name != "TRACE"]


@router.get("/log")
def log_page(
    request: Request,
    access: Annotated[Access, Depends(VIEW)],
    arquivo: str = "",
    nivel: str = "",
    busca: str = "",
    pagina: str = "",
) -> Response:
    """Mostra o histórico do log: 500 linhas por página, as mais novas primeiro."""
    runtime = context_of(request).runtime
    logs = runtime.services.logs
    cursor, app = page_snapshot(runtime)  # antes do histórico: o ao vivo não perde linha entre os dois
    page = as_int(pagina, 1) or 1
    history = logs.history(as_int(arquivo, 0) or 0, nivel.upper(), busca[:MAX_QUERY_CHARS], page)
    lines = [
        {"line": str(item.get("line", "")), "level": log_level(item.get("level"))}
        for item in history.get("lines", [])
    ]
    live = page == 1 and history.get("page", 1) == 1 and not history.get("level") and not history.get("query")
    live = live and not history.get("file_index")
    settings = runtime.store.current()
    return show(
        request,
        access,
        "log.html",
        pagina="log",
        cursor=cursor,
        app=app,
        voltas=revert_view(app, settings, access.lang),
        historico=history,
        linhas_log=lines,
        arquivos=logs.files(),
        niveis=level_options(bool(settings.debug)),
        destinos=DESTINATIONS,
        ao_vivo=live,
    )


@router.get("/log/suporte.zip", dependencies=[Depends(LOCAL)])
def support_zip(request: Request) -> Response:
    """Entrega o .zip de suporte (logs mascarados, configuração mascarada e versão) como download."""
    name, path = context_of(request).runtime.services.logs.support_zip(ORIGIN_LOCAL)
    return FileResponse(path, media_type="application/zip", filename=name)


@router.get("/log/texto.txt")
def log_text(request: Request, access: Annotated[Access, Depends(VIEW)], arquivo: str = "0") -> Response:
    """Entrega o ingest.log inteiro, mascarado, em texto (o que o botão Copiar log inteiro copia)."""
    text = context_of(request).runtime.services.logs.full_text(as_int(arquivo, 0))
    return PlainTextResponse(text, media_type="text/plain; charset=utf-8")


@router.get("/log/copiar")
def log_copy_page(request: Request, access: Annotated[Access, Depends(VIEW)], arquivo: str = "0") -> Response:
    """Mostra o log inteiro num campo para copiar com Ctrl+C (sem JavaScript ou sem área de transferência)."""
    text = context_of(request).runtime.services.logs.full_text(as_int(arquivo, 0))
    return show(request, access, "log_copiar.html", pagina="log", texto_log=text)

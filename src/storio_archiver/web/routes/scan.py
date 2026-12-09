"""Páginas e leituras da Varredura: tabela paginada, confirmação da inclusão, CSV e texto tabulado."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import PlainTextResponse, RedirectResponse, Response

from storio_archiver.logs.api import get_logger
from storio_archiver.web.actions import ORIGIN_LOCAL, Flash, show
from storio_archiver.web.context import context_of
from storio_archiver.web.i18n import N_
from storio_archiver.web.security import ROLE_CONTROL, ROLE_VIEW, Access, require_role
from storio_archiver.web.state import PAGE_ROWS, as_int, page_slice, page_snapshot
from storio_archiver.web.state_texts import cell_text

router = APIRouter()
VIEW = require_role(ROLE_VIEW)
CONTROL = require_role(ROLE_CONTROL)
SCAN = "/varredura"
CONFIRM_INSERT = "/varredura/confirmar-inclusao"
NONE_SELECTED: Flash = (
    "atencao",
    N_("Nenhuma pasta foi selecionada para inserção."),
    N_("Nenhuma seleção"),
)
NOTHING_TO_EXPORT: Flash = (
    "atencao",
    N_("Nenhum resultado de varredura disponível para exportar."),
    N_("Aviso"),
)
EXPORT_FAILED: Flash = ("erro", N_("Falha ao salvar o arquivo CSV:"), N_("Erro na exportação"))
# Prioridade de cada coluna da tabela (1 sempre aparece; as outras somem por largura e vão para o detalhe).
PRIORIDADE: dict[str, int] = {
    "sel": 1,
    "folder": 1,
    "p5_status": 1,
    "sheet_status": 1,
    "size": 2,
    "tape": 2,
    "archive_date": 3,
    "archive_size": 3,
    "path": 4,
}


def with_priority(columns: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Acrescenta a prioridade de cada coluna (coluna desconhecida fica com a última)."""
    return [column | {"prioridade": PRIORIDADE.get(str(column.get("key")), 4)} for column in columns]


def translated(rows: list[dict[str, Any]], t: Any) -> list[dict[str, Any]]:
    """Traduz as células de status de cada linha (o resto passa como veio)."""
    return [row | {"cells": [cell_text(str(cell), t) for cell in row.get("cells", [])]} for row in rows]


def scan_table(runtime: Any, page: int, t: Any = None) -> dict[str, Any]:
    """Lê as colunas e a fatia de 500 linhas da página pedida (a mais próxima, se estiver fora)."""
    scan = runtime.services.scan
    rows = scan.rows()
    current, pages, start = page_slice(len(rows), page)
    shown = rows[start : start + PAGE_ROWS]
    return {
        "colunas": with_priority(scan.columns()),
        "linhas": translated(shown, t) if t is not None else shown,
        "pagina_atual": current,
        "paginas": pages,
    }


def varredura_page(request: Request, access: Access, status: int = 200, page: int | None = None) -> Response:
    """Renderiza a Varredura: cursor, depois o retrato e as linhas (a página dada vale no lugar da query)."""
    context = context_of(request)
    runtime = context.runtime
    cursor, app = page_snapshot(runtime)
    if page is None:
        page = as_int(request.query_params.get("pagina", ""), 1) or 1
    table = scan_table(runtime, page, context.translator.bind(access.lang))
    return show(
        request, access, "varredura.html", status, pagina="varredura", cursor=cursor, app=app, **table
    )


def push(request: Request, access: Access, flash: Flash, detail: str = "") -> Response:
    """Guarda um aviso para a sessão e volta para a Varredura."""
    level, text, title = flash
    context_of(request).flashes.push(access.session_id, level, text, title, detail)
    return RedirectResponse(SCAN, status_code=303)


@router.get(SCAN)
def scan_page(request: Request, access: Annotated[Access, Depends(VIEW)]) -> Response:
    """Mostra a página Varredura com o resultado atual."""
    return varredura_page(request, access)


@router.get(CONFIRM_INSERT)
def confirm_insert(request: Request, access: Annotated[Access, Depends(CONTROL)]) -> Response:
    """Mostra a confirmação da inclusão (o caminho sem JavaScript), com a quantidade e o rev."""
    cursor, app = page_snapshot(context_of(request).runtime)
    if not app.get("scan", {}).get("selected"):
        return push(request, access, NONE_SELECTED)
    return show(request, access, "varredura_confirmar.html", pagina="varredura", cursor=cursor, app=app)


@router.get("/varredura/exportar.csv")
def export_csv(request: Request, access: Annotated[Access, Depends(VIEW)]) -> Response:
    """Entrega o CSV da varredura como download (as selecionadas ou, sem seleção, todas)."""
    origin = ORIGIN_LOCAL if access.is_local else f"rede {access.client}"
    try:
        made = context_of(request).runtime.services.scan.export_csv(origin)
    except Exception as exc:
        get_logger("web").warning(
            "Exportação da varredura falhou.", type(exc).__name__, code="WEB-EXPORT-FAIL"
        )
        return push(request, access, EXPORT_FAILED, str(exc))
    if made is None:
        return push(request, access, NOTHING_TO_EXPORT)
    name, data, _count = made
    safe = "".join(char for char in name if char.isalnum() or char in "._-") or "varredura_storio.csv"
    headers = {"Content-Disposition": f'attachment; filename="{safe}"'}
    return Response(content=data, media_type="text/csv; charset=utf-8", headers=headers)


@router.get("/varredura/tabela.tsv")
def table_tsv(request: Request, access: Annotated[Access, Depends(VIEW)]) -> Response:
    """Entrega o texto tabulado da varredura (o que o botão Copiar como tabela copia)."""
    text = context_of(request).runtime.services.scan.export_tsv()
    if text is None:
        raise HTTPException(status_code=404)
    return PlainTextResponse(text, media_type="text/plain; charset=utf-8")


@router.get("/varredura/copiar")
def copy_page(request: Request, access: Annotated[Access, Depends(VIEW)]) -> Response:
    """Mostra o texto tabulado em um campo para copiar com Ctrl+C (sem JavaScript ou em HTTP)."""
    text = context_of(request).runtime.services.scan.export_tsv()
    if text is None:
        return push(request, access, NOTHING_TO_EXPORT)
    return show(request, access, "varredura_copiar.html", pagina="varredura", tabela=text)

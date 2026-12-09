"""Ações da Varredura: escanear, limpar, selecionar, ordenar, adicionar na planilha e dispensar o aviso."""

from __future__ import annotations

from functools import partial
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import Response

from storio_archiver.web.actions import REJECTED, Action, Flash, checked
from storio_archiver.web.i18n import N_
from storio_archiver.web.routes.scan import CONFIRM_INSERT, NONE_SELECTED, SCAN, varredura_page
from storio_archiver.web.security import ROLE_CONTROL, Access, require_role
from storio_archiver.web.state import as_int

router = APIRouter()
CONTROL = require_role(ROLE_CONTROL)
BUSY: Flash = ("atencao", N_("Já existe uma varredura ou inclusão em andamento."), "")
STALE: Flash = (
    "atencao",
    N_("A lista mudou depois que esta página foi aberta. Confira e tente de novo."),
    "",
)
NO_RESULT: Flash = ("atencao", N_("Ainda não há resultado de varredura."), "")
SCAN_MESSAGES: dict[str, Flash] = {
    "busy": BUSY,
    "empty": (
        "atencao",
        N_("Por favor, cole uma pasta base ou caminhos de pastas a verificar."),
        N_("Entrada vazia"),
    ),
}
TABLE_MESSAGES: dict[str, Flash] = {"busy": BUSY, "stale": STALE, "empty": NO_RESULT, "invalid": REJECTED}
INSERT_MESSAGES: dict[str, Flash] = {
    "started": ("info", N_("Inclusão iniciada."), ""),
    "busy": BUSY,
    "stale": STALE,
    "none_selected": NONE_SELECTED,
}
TOGGLE = "alternar"


def on_page(request: Request, access: Access, pagina: str) -> Action:
    """Monta a ação da Varredura que volta (e responde o 409) na página da tabela que veio no formulário."""
    page = max(1, as_int(pagina, 1) or 1)
    return Action(request, access, f"{SCAN}?pagina={page}", partial(varredura_page, page=page))


SELECTORS = {
    "nao_logadas": "unlogged_p5",
    "nao_cadastradas": "not_in_sheet",
    "todas": "all",
    "nenhuma": "none",
}


@router.post("/varredura/escanear")
def scan(
    request: Request,
    access: Annotated[Access, Depends(CONTROL)],
    form_token: Annotated[str, Form()] = "",
    pastas: Annotated[str, Form()] = "",
    subpastas: Annotated[str, Form()] = "",
) -> Response:
    """Inicia a varredura das pastas coladas (uma por vez; ocupado responde 409)."""
    action = Action(request, access, SCAN, varredura_page)
    spent = action.repeated(form_token)
    if spent is not None:
        return spent
    code = action.services.scan.start(
        pastas, checked(subpastas), origin=action.origin, interactive=action.interactive
    )
    return action.finish(code, SCAN_MESSAGES)


@router.post("/varredura/limpar")
def clear(
    request: Request,
    access: Annotated[Access, Depends(CONTROL)],
    form_token: Annotated[str, Form()] = "",
) -> Response:
    """Esvazia o campo das pastas (o resultado da varredura fica como está)."""
    action = Action(request, access, SCAN, varredura_page)
    spent = action.repeated(form_token)
    if spent is not None:
        return spent
    return action.finish(action.services.scan.clear_input())


@router.post("/varredura/selecao")
def selection(
    request: Request,
    access: Annotated[Access, Depends(CONTROL)],
    form_token: Annotated[str, Form()] = "",
    acao: Annotated[str, Form()] = "",
    indice: Annotated[str, Form()] = "",
    rev: Annotated[str, Form()] = "",
    pagina: Annotated[str, Form()] = "",
) -> Response:
    """Alterna uma linha (volta até ela) ou aplica um dos quatro seletores; fica na mesma página."""
    action = on_page(request, access, pagina)
    spent = action.repeated(form_token)
    if spent is not None:
        return spent
    index, seen = as_int(indice), as_int(rev)
    if acao == TOGGLE:
        if index is None or seen is None:
            action.invalid()
        code = action.services.scan.toggle(index, seen)
        return action.finish(code, TABLE_MESSAGES, to=f"{action.back}#linha-{index}")
    if acao not in SELECTORS or (rev.strip() and seen is None):
        action.invalid()
    return action.finish(action.services.scan.select(SELECTORS[acao], seen), TABLE_MESSAGES)


@router.post("/varredura/ordenar")
def sort(
    request: Request,
    access: Annotated[Access, Depends(CONTROL)],
    form_token: Annotated[str, Form()] = "",
    coluna: Annotated[str, Form()] = "",
    pagina: Annotated[str, Form()] = "",
) -> Response:
    """Ordena a tabela pela coluna clicada (clicar de novo inverte)."""
    action = on_page(request, access, pagina)
    spent = action.repeated(form_token)
    if spent is not None:
        return spent
    return action.finish(action.services.scan.sort(coluna), TABLE_MESSAGES)


@router.post("/varredura/adicionar")
def insert(
    request: Request,
    access: Annotated[Access, Depends(CONTROL)],
    form_token: Annotated[str, Form()] = "",
    rev: Annotated[str, Form()] = "",
    confirmado: Annotated[str, Form()] = "",
    pagina: Annotated[str, Form()] = "",
) -> Response:
    """Adiciona as selecionadas na planilha: pede confirmação sempre e confere o rev confirmado."""
    action = on_page(request, access, pagina)
    spent = action.repeated(form_token)
    if spent is not None:
        return spent
    if confirmado != "1":
        action.log("confirm")
        return action.redirect(CONFIRM_INSERT)
    seen = as_int(rev)
    if seen is None:
        action.invalid()
    code = action.services.scan.insert_selected(seen, origin=action.origin, interactive=action.interactive)
    return action.finish(code, INSERT_MESSAGES)


@router.post("/varredura/dispensar")
def dismiss(
    request: Request,
    access: Annotated[Access, Depends(CONTROL)],
    form_token: Annotated[str, Form()] = "",
) -> Response:
    """Dispensa o aviso da última operação da varredura."""
    action = Action(request, access, SCAN, varredura_page)
    spent = action.repeated(form_token)
    if spent is not None:
        return spent
    return action.finish(action.services.scan.dismiss_notice())

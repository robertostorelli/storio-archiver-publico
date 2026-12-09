"""Configurações: a página e as ações de interface, depuração, nível de log, pasta de dados e importação."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import Response

from storio_archiver.web import i18n
from storio_archiver.web.actions import SAVED, SETTING_SAVED, Action, Flash, checked, show, worst
from storio_archiver.web.context import context_of
from storio_archiver.web.i18n import N_
from storio_archiver.web.routes.auth import set_language_cookie
from storio_archiver.web.routes.logs import DESTINATIONS, level_options, revert_view
from storio_archiver.web.security import ROLE_LOCAL, ROLE_VIEW, Access, require_role
from storio_archiver.web.state import as_int, device_context, page_snapshot
from storio_archiver.web.templating import SCALES

router = APIRouter()
VIEW = require_role(ROLE_VIEW)
LOCAL = require_role(ROLE_LOCAL)
SETTINGS = "/configuracoes"
LOG = "/log"
LOG_MESSAGES: dict[str, Flash] = {"saved": SAVED, "invalid": ("atencao", N_("Nível de log não aceito."), "")}
FOLDER_MESSAGES: dict[str, Flash] = {
    "invalid": ("atencao", N_("Não foi possível abrir a pasta de dados."), ""),
}
IMPORT_BUSY: Flash = ("atencao", N_("Espere a gravação e a varredura terminarem para importar."), "")
IMPORT_MESSAGES: dict[str, Flash] = {
    "imported": ("ok", N_("Configuração importada. Feche e abra o Storio-Archiver para tudo valer."), ""),
    "exists": ("atencao", N_("Já existe um config.ini na pasta de dados. Nada foi importado."), ""),
    "not_found": ("atencao", N_("Não achei um config.ini nesse lugar."), ""),
    "failed": ("erro", N_("A importação parou no meio."), ""),
    "busy": IMPORT_BUSY,
}
MAX_SOURCE_CHARS = 4096
DURATIONS: dict[str, int] = {"": 0, "15": 15, "60": 60, "240": 240}  # minutos; "" = até fechar o app
LEVEL_ACTIONS = ("", "aplicar", "padrao")


def lan_urls(app: dict[str, Any]) -> list[str]:
    """Monta os endereços para a outra máquina com as escutas reais e os IPs desta."""
    addresses = app.get("settings", {}).get("lan_addresses") or []
    urls = []
    for listener in app.get("listeners") or []:
        if listener.get("lan"):
            urls.extend(f"{listener.get('scheme')}://{ip}:{listener.get('port')}" for ip in addresses)
    return urls


def configuracoes_page(request: Request, access: Access, status: int = 200) -> Response:
    """Renderiza as Configurações; os caminhos de pasta só vão para o papel local."""
    runtime = context_of(request).runtime
    cursor, app = page_snapshot(runtime)
    settings = runtime.store.current()
    return show(
        request,
        access,
        "configuracoes.html",
        status,
        pagina="configuracoes",
        cursor=cursor,
        app=app,
        aparelho=device_context(runtime) if access.is_local else None,
        enderecos=lan_urls(app),
        escalas=SCALES,
        niveis=level_options(bool(settings.debug)),
        destinos=DESTINATIONS,
        voltas=revert_view(app, settings, access.lang),
    )


@router.get(SETTINGS)
def settings_page(request: Request, access: Annotated[Access, Depends(VIEW)]) -> Response:
    """Mostra a página Configurações (quem não é local vê os valores em leitura)."""
    return configuracoes_page(request, access)


@router.post("/configuracoes/interface")
def interface(
    request: Request,
    access: Annotated[Access, Depends(LOCAL)],
    form_token: Annotated[str, Form()] = "",
    idioma: Annotated[str, Form()] = "",
    tamanho: Annotated[str, Form()] = "",
) -> Response:
    """Salva o idioma padrão e o tamanho da interface."""
    action = Action(request, access, SETTINGS, configuracoes_page)
    spent = action.repeated(form_token)
    if spent is not None:
        return spent
    scale = as_int(tamanho)
    if scale is None:
        action.invalid()
    settings = action.services.settings
    code = worst(settings.set_language(idioma, action.origin), settings.set_ui_scale(scale, action.origin))
    response = action.finish(code, SETTING_SAVED)
    if idioma in i18n.LANGS:
        set_language_cookie(request, response, idioma)
    return response


@router.post("/configuracoes/debug")
def debug(
    request: Request,
    access: Annotated[Access, Depends(LOCAL)],
    form_token: Annotated[str, Form()] = "",
    ativo: Annotated[str, Form()] = "",
) -> Response:
    """Liga ou desliga o modo debug (Simular gravação e Monitor P5)."""
    action = Action(request, access, SETTINGS, configuracoes_page)
    spent = action.repeated(form_token)
    if spent is not None:
        return spent
    return action.finish(action.services.settings.set_debug(checked(ativo), action.origin), SETTING_SAVED)


@router.post("/configuracoes/log")
def log_level(
    request: Request,
    access: Annotated[Access, Depends(LOCAL)],
    form_token: Annotated[str, Form()] = "",
    destino: Annotated[str, Form()] = "",
    nivel: Annotated[str, Form()] = "",
    guardar: Annotated[str, Form()] = "",
    duracao: Annotated[str, Form()] = "",
    acao: Annotated[str, Form()] = "",
    next: Annotated[str, Form()] = SETTINGS,
) -> Response:
    """Troca o nível de um destino do log (na hora, por um prazo ou guardado) ou volta ao padrão."""
    action = Action(request, access, LOG if next == LOG else SETTINGS, configuracoes_page)
    spent = action.repeated(form_token)
    if spent is not None:
        return spent
    if duracao not in DURATIONS or acao not in LEVEL_ACTIONS:
        action.invalid()
    settings = action.services.settings
    if acao == "padrao":
        return action.finish(settings.reset_log_level(destino, action.origin), LOG_MESSAGES)
    persist = checked(guardar)
    minutes = 0 if persist else DURATIONS[duracao]
    if minutes:
        code = settings.set_log_level(destino, nivel, persist, action.origin, revert_minutes=minutes)
    else:
        code = settings.set_log_level(destino, nivel, persist, action.origin)
    return action.finish(code, LOG_MESSAGES)


@router.post("/configuracoes/abrir-pasta")
def open_folder(
    request: Request,
    access: Annotated[Access, Depends(LOCAL)],
    form_token: Annotated[str, Form()] = "",
) -> Response:
    """Abre a pasta de dados no gerenciador de arquivos desta máquina."""
    action = Action(request, access, SETTINGS, configuracoes_page)
    spent = action.repeated(form_token)
    if spent is not None:
        return spent
    return action.finish(action.services.settings.open_data_folder(action.origin), FOLDER_MESSAGES)


@router.post("/configuracoes/importar")
def import_bufalos(
    request: Request,
    access: Annotated[Access, Depends(LOCAL)],
    form_token: Annotated[str, Form()] = "",
    origem: Annotated[str, Form()] = "",
) -> Response:
    """Importa o config.ini do Bufalos (nunca com fluxo ou varredura em curso, nunca sobrescreve)."""
    action = Action(request, access, SETTINGS, configuracoes_page)
    spent = action.repeated(form_token)
    if spent is not None:
        return spent
    services = action.services
    if services.archive.is_running() or services.scan.is_busy():
        return action.finish("busy", IMPORT_MESSAGES)
    result = services.settings.import_from_bufalos(origem.strip()[:MAX_SOURCE_CHARS], action.origin)
    code = str(result.get("code", "failed"))
    detail = ", ".join(str(name) for name in result.get("copied") or [])
    if code == "failed":
        detail = str(result.get("detail", ""))
    return action.finish(code, IMPORT_MESSAGES, detail=detail)

"""Apoio das rotas de ação: token de uso único, mensagem de retorno, registro e resposta (303 ou 409)."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any, NoReturn

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response

from storio_archiver.logs.api import get_logger
from storio_archiver.web.context import context_of
from storio_archiver.web.i18n import N_
from storio_archiver.web.security import Access
from storio_archiver.web.state_texts import with_texts

Flash = tuple[str, str, str]
PageRenderer = Callable[[Request, Access, int], Response]

CHECKED = ("1", "on", "true")
CONFLICTS = ("busy", "stale")
ORIGIN_LOCAL = "janela"
REPEATED: Flash = ("info", N_("Esse pedido já tinha sido enviado. A página mostra como ficou."), "")
SAVED: Flash = ("ok", N_("Configuração salva."), "")
SAVED_NEXT_OPEN: Flash = ("ok", N_("Configuração salva. Vale na próxima abertura."), "")
REJECTED: Flash = ("atencao", N_("Valor não aceito."), "")
NO_CONFIG: Flash = (
    "atencao",
    N_("Coloque o config.ini na pasta de dados ou importe do Bufalos em Configurações."),
    N_("Configuração não encontrada"),
)
WRITE_FAILED: Flash = (
    "atencao",
    N_("Valeu agora, mas não foi possível gravar no config.ini: vale só até fechar."),
    "",
)
COMMON: dict[str, Flash] = {"no_config": NO_CONFIG, "write_failed": WRITE_FAILED}
SETTING_SAVED: dict[str, Flash] = {"saved": SAVED, "invalid": REJECTED}
RANK = ("no_config", "invalid", "write_failed", "saved", "unchanged")


def checked(value: str) -> bool:
    """Diz se uma caixa de seleção veio marcada no formulário."""
    return (value or "").strip().lower() in CHECKED


def worst(*codes: str) -> str:
    """Escolhe, entre os códigos de duas gravações, o que a pessoa precisa saber primeiro."""
    for code in RANK:
        if code in codes:
            return code
    return codes[0] if codes else "unchanged"


def insecure(request: Request, access: Access) -> bool:
    """Diz se a página vai por HTTP para fora desta máquina (leva a faixa de aviso)."""
    return not access.loopback and request.url.scheme != "https"


def show(request: Request, access: Access, template: str, status: int = 200, **values: Any) -> Response:
    """Renderiza uma página com o contexto comum e a marca de conexão sem criptografia."""
    pages = context_of(request).pages
    return pages.render(template, access, status=status, inseguro=insecure(request, access), **values)


def wants_json(request: Request) -> bool:
    """Diz se o cliente pediu a resposta em JSON (o JavaScript manda Accept: application/json)."""
    return "application/json" in request.headers.get("accept", "").lower()


class Action:
    """Uma ação pedida por formulário: confere o token, chama o serviço e monta a resposta."""

    def __init__(self, request: Request, access: Access, back: str, page: PageRenderer | None = None) -> None:
        """Guarda o pedido, a página de volta e como renderizá-la em um 409."""
        self.request = request
        self.access = access
        self.back = back
        self.page = page
        self.context = context_of(request)
        self.services = self.context.runtime.services
        self.origin = ORIGIN_LOCAL if access.is_local else f"rede {access.client}"

    @property
    def interactive(self) -> bool:
        """Diz se esta ação pode abrir o consentimento do Google (só a janela local)."""
        return bool(self.services.interactive(self.access.is_local))

    def repeated(self, token: str) -> Response | None:
        """Gasta o token de uso único; se já estava gasto, devolve o 303 com o aviso."""
        if self.context.forms.consume(self.access.session_id, token):
            return None
        self.log("repeated")
        self.flash(REPEATED)
        return self.redirect()

    def flash(self, flash: Flash, detail: str = "") -> None:
        """Guarda uma mensagem de retorno para a próxima página desta sessão."""
        level, text, title = flash
        self.context.flashes.push(self.access.session_id, level, text, title, detail)

    def log(self, code: str) -> None:
        """Registra a ação (rota, papel, cliente e resultado; nunca o conteúdo dos campos)."""
        access = self.access
        detail = f"acao={self.request.url.path} papel={access.role} cliente={access.client} resultado={code}"
        get_logger("web").info("Ação feita na tela.", detail, code="WEB-ACTION")

    def redirect(self, to: str = "") -> Response:
        """Responde 303 para a página de volta (ou para outro caminho fixo da rota)."""
        return RedirectResponse(to or self.back, status_code=303)

    def invalid(self) -> NoReturn:
        """Recusa um campo fora do esperado com 400, sem chamar o serviço."""
        self.log("bad_request")
        raise HTTPException(status_code=400)

    def finish(
        self, code: str, messages: Mapping[str, Flash] | None = None, to: str = "", detail: str = ""
    ) -> Response:
        """Traduz o código do serviço em resposta: 409 se ocupado ou vencido, senão 303 com a mensagem."""
        self.log(code)
        found = COMMON.get(code) or (messages or {}).get(code)
        if code in CONFLICTS:
            return self.conflict(code, found)
        if found:
            self.flash(found, detail)
        return self.redirect(to)

    def conflict(self, code: str, flash: Flash | None) -> Response:
        """Responde 409: JSON com o retrato para o JavaScript, ou a própria página no estado atual."""
        if wants_json(self.request):
            return JSONResponse({"code": code, "app": with_texts(self.services.snapshot())}, status_code=409)
        if flash:
            self.flash(flash)
        if self.page is None:
            return self.redirect()
        return self.page(self.request, self.access, 409)

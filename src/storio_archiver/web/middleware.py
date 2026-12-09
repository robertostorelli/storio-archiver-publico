"""Guardião das requisições: Host, rede, sessão, papel, origem, CSRF e cabeçalhos de segurança."""

from __future__ import annotations

from urllib.parse import parse_qs

from fastapi import Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from storio_archiver.logs.api import get_logger
from storio_archiver.web import i18n
from storio_archiver.web.context import WebContext
from storio_archiver.web.i18n import N_
from storio_archiver.web.runtime import SettingsLike
from storio_archiver.web.security import (
    ROLE_CONTROL,
    ROLE_LOCAL,
    ROLE_VIEW,
    SAFE_METHODS,
    SECURITY_HEADERS,
    Access,
    host_allowed,
    is_api,
    is_loopback,
    is_public,
    origin_matches,
    tokens_match,
)
from storio_archiver.web.sessions import KIND_ANON, KIND_LOCAL, KIND_REMOTE, Session

SESSION_COOKIE = "storio_archiver_sessao"
CSRF_FIELD = "csrf_token"
CSRF_HEADER = "x-csrf-token"
FORM_TYPE = "application/x-www-form-urlencoded"
MAX_FORM_BYTES = 1024 * 1024
LOGIN_PATH = "/entrar"
EXPIRED_LOGIN_PATH = f"{LOGIN_PATH}?expirou=1"
EXPIRED_KEY = "expired"
LONG_CACHE_PREFIXES = ("/static/fonts/", "/static/img/")
QUIET_PREFIXES = ("/static/", "/api/events")


def session_cookie_name(request: Request) -> str:
    """Devolve o nome do cookie de sessão; a porta entra no nome para duas instâncias não se misturarem."""
    server = request.scope.get("server") or ("", 0)
    return f"{SESSION_COOKIE}_{server[1] or 0}"


def apply_security_headers(headers: MutableHeaders, path: str) -> None:
    """Acrescenta os cabeçalhos de segurança e a política de cache a uma resposta."""
    for name, value in SECURITY_HEADERS:
        headers[name] = value
    if path.startswith(LONG_CACHE_PREFIXES):
        headers.setdefault("Cache-Control", "public, max-age=86400")
    elif path.startswith("/static/"):
        headers.setdefault("Cache-Control", "no-cache")
    else:
        headers.setdefault("Cache-Control", "no-store")


class HeaderSender:
    """Envolve o `send` do ASGI para pôr os cabeçalhos de segurança em toda resposta."""

    def __init__(self, send: Send, path: str) -> None:
        """Guarda o `send` original e o caminho pedido."""
        self._send = send
        self._path = path
        self.status = 0

    async def __call__(self, message: Message) -> None:
        """Repassa a mensagem; no início da resposta, acrescenta os cabeçalhos e anota o status."""
        if message["type"] == "http.response.start":
            self.status = int(message.get("status", 0))
            apply_security_headers(MutableHeaders(scope=message), self._path)
        await self._send(message)


class BufferedBody:
    """Corpo de um formulário lido pelo guardião e reapresentado, intacto, para a rota."""

    def __init__(self, receive: Receive) -> None:
        """Guarda o `receive` original."""
        self._receive = receive
        self._body = b""
        self._replayed = False

    async def read(self, limit: int = MAX_FORM_BYTES) -> bytes | None:
        """Lê o corpo inteiro; devolve None se passar do limite."""
        chunks: list[bytes] = []
        size = 0
        while True:
            message = await self._receive()
            if message["type"] != "http.request":
                return None
            chunks.append(message.get("body", b""))
            size += len(chunks[-1])
            if size > limit:
                return None
            if not message.get("more_body", False):
                self._body = b"".join(chunks)
                return self._body

    async def __call__(self) -> Message:
        """Entrega o corpo guardado uma vez; depois volta a ouvir o cliente (desconexão)."""
        if not self._replayed:
            self._replayed = True
            return {"type": "http.request", "body": self._body, "more_body": False}
        return await self._receive()


class SecurityMiddleware:
    """Nega por padrão: só passa quem tem Host válido, origem permitida, papel e token de formulário."""

    def __init__(self, app: ASGIApp, context: WebContext) -> None:
        """Guarda o app protegido e o contexto da web."""
        self.app = app
        self.context = context
        self.log = get_logger("web")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Confere a requisição; recusa aqui mesmo ou repassa para as rotas."""
        if scope["type"] != "http":
            if scope["type"] == "lifespan":
                await self.app(scope, receive, send)
            return
        sender = HeaderSender(send, scope["path"])
        request = Request(scope, receive)
        access = self.identify(request)
        scope.setdefault("state", {})["access"] = access
        denial = self.deny(request, access)
        if denial is None and request.method not in SAFE_METHODS:
            receive, denial = await self.check_write(request, access, receive)
        started = self.context.runtime.clock.time()
        try:
            await (denial or self.app)(scope, receive, sender)
        finally:
            self.log_request(request, access, sender.status, started)

    def log_request(self, request: Request, access: Access, status: int, started: float) -> None:
        """Registra a requisição atendida (sem a query, que pode levar o token; sem estáticos nem eventos)."""
        path = request.url.path
        if path.startswith(QUIET_PREFIXES):
            return
        elapsed = int((self.context.runtime.clock.time() - started) * 1000)
        detail = f"{request.method} {path} status={status} papel={access.role or '-'} cliente={access.client}"
        self.log.debug("Requisição web atendida.", detail, code="WEB-REQUEST", duration_ms=elapsed)

    def identify(self, request: Request) -> Access:
        """Descobre quem pede: endereço, idioma, sessão e papel efetivo."""
        settings = self.context.runtime.store.current()
        client = request.client.host if request.client else ""
        loopback = is_loopback(client)
        lang = i18n.request_language(request.cookies.get(i18n.COOKIE), settings.web_language)
        session = self.context.sessions.get(request.cookies.get(session_cookie_name(request)))
        path = request.url.path + (f"?{request.url.query}" if request.url.query else "")
        if session is None:
            return Access(loopback=loopback, lang=lang, client=client, path=path)
        role = session_role(session, loopback, settings)
        return Access(role, loopback, lang, session.csrf, session.id, client, path)

    def deny(self, request: Request, access: Access) -> Response | None:
        """Aplica as regras que valem para qualquer método; None significa "pode seguir"."""
        settings = self.context.runtime.store.current()
        server = request.scope.get("server") or ("", 0)
        path = request.url.path
        if not host_allowed(request.headers.get("host"), server[0]):
            return self.refuse(
                request,
                access,
                400,
                N_("Endereço não aceito"),
                N_("Abra o Storio-Archiver pelo endereço que ele mostra."),
            )
        if not access.loopback and not settings.web_lan_access:
            return self.refuse(
                request,
                access,
                403,
                N_("Acesso pela rede desligado"),
                N_("Este Storio-Archiver só aceita acesso do próprio computador."),
            )
        if is_public(path) or access.role:
            return None
        expired = self.session_expired(request)
        if is_api(path):
            body: dict[str, object] = {"detail": "Entre para continuar."}
            return JSONResponse({**body, EXPIRED_KEY: True} if expired else body, status_code=401)
        return RedirectResponse(EXPIRED_LOGIN_PATH if expired else LOGIN_PATH, status_code=303)

    def session_expired(self, request: Request) -> bool:
        """Diz se o pedido trouxe o cookie de uma sessão que não vale mais (venceu ou perdeu o papel)."""
        cookie = request.cookies.get(session_cookie_name(request))
        if not cookie:
            return False
        session = self.context.sessions.get(cookie, touch=False)
        return session is None or session.kind != KIND_ANON

    async def check_write(
        self, request: Request, access: Access, receive: Receive
    ) -> tuple[Receive, Response | None]:
        """Confere origem e token de formulário de um POST; devolve o `receive` a usar e a recusa."""
        headers = request.headers
        if not origin_matches(headers.get("origin"), headers.get("referer"), headers.get("host")):
            return receive, self.refuse(
                request,
                access,
                403,
                N_("Pedido recusado"),
                N_("O pedido não veio desta página do Storio-Archiver."),
            )
        token = headers.get(CSRF_HEADER, "")
        if not token and headers.get("content-type", "").split(";")[0].strip().lower() == FORM_TYPE:
            body = BufferedBody(receive)
            data = await body.read()
            if data is None:
                return receive, self.refuse(
                    request,
                    access,
                    413,
                    N_("Pedido grande demais"),
                    N_("O formulário enviado passou do tamanho aceito."),
                )
            receive = body
            token = parse_qs(data.decode("utf-8", "replace")).get(CSRF_FIELD, [""])[0]
        if tokens_match(token, access.csrf):
            return receive, None
        if request.url.path == LOGIN_PATH:
            return receive, RedirectResponse(EXPIRED_LOGIN_PATH, status_code=303)
        return receive, self.refuse(
            request, access, 403, N_("Página vencida"), N_("Recarregue a página e tente de novo.")
        )

    def refuse(self, request: Request, access: Access, status: int, title: str, message: str) -> Response:
        """Registra a recusa e monta a resposta (JSON na API, página de erro no resto)."""
        self.log.warning(
            "Acesso negado a uma rota.",
            f"status={status} motivo={title} caminho={request.url.path} cliente={access.client}",
            code="WEB-DENIED",
        )
        if is_api(request.url.path):
            return JSONResponse({"detail": title}, status_code=status)
        return self.context.pages.error(access, status, title, message)


def session_role(session: Session, loopback: bool, settings: SettingsLike) -> str:
    """Calcula o papel efetivo da sessão agora (rede, controle e troca de senha valem na hora)."""
    if session.kind == KIND_LOCAL:
        return ROLE_LOCAL if loopback else ""
    if session.kind != KIND_REMOTE or not tokens_match(session.stamp, settings.web_password_hash):
        return ""
    return ROLE_CONTROL if settings.web_lan_allow_control else ROLE_VIEW


def live_role(context: WebContext, session_id: str, loopback: bool) -> str:
    """Recalcula o papel de uma sessão já aberta; "" quando ela venceu ou perdeu o acesso."""
    settings = context.runtime.store.current()
    session = context.sessions.get(session_id)
    if session is None or not (loopback or settings.web_lan_access):
        return ""
    return session_role(session, loopback, settings)

"""Servidor web: monta o app FastAPI, sobe o uvicorn em uma thread e escolhe a porta."""

from __future__ import annotations

import mimetypes
import os
import socket
import threading
import time
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Protocol

import uvicorn
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from storio_archiver.logs.api import get_logger
from storio_archiver.web.context import WebContext, build_context, context_of
from storio_archiver.web.i18n import N_
from storio_archiver.web.middleware import SecurityMiddleware, apply_security_headers
from storio_archiver.web.routes import (
    api,
    archive,
    archive_schedule,
    auth,
    help,
    logs,
    monitor,
    pages,
    scan,
    scan_actions,
    settings,
    settings_network,
    shutdown,
)
from storio_archiver.web.runtime import RuntimeLike
from storio_archiver.web.security import access_of, is_api

START_TIMEOUT = 10.0
STOP_TIMEOUT = 5.0
ERROR_TEXTS = {
    400: (N_("Pedido inválido"), N_("Confira o que foi enviado e tente de novo.")),
    401: (N_("Entre para continuar"), N_("Sua sessão terminou. Entre de novo.")),
    403: (N_("Sem permissão"), N_("Seu acesso não permite fazer isso.")),
    404: (N_("Página não encontrada"), N_("O endereço não existe neste Storio-Archiver.")),
    405: (N_("Pedido inválido"), N_("Confira o que foi enviado e tente de novo.")),
    503: (N_("Servidor ocupado"), N_("Espere um instante e tente de novo.")),
}
UNEXPECTED = (N_("Algo deu errado"), N_("O erro foi registrado no log. Tente de novo."))
ROUTERS = (
    pages,
    help,
    archive,
    archive_schedule,
    scan,
    scan_actions,
    monitor,
    logs,
    settings,
    settings_network,
    shutdown,
    auth,
    api,
)


class TlsLike(Protocol):
    """Certificado e chave do HTTPS da rede (services.tls.TlsFiles atende)."""

    certfile: Path
    keyfile: Path


def create_app(runtime: RuntimeLike) -> FastAPI:
    """Monta o app: páginas, ações, API, arquivos estáticos, páginas de erro e o guardião de segurança."""
    app = FastAPI(
        title="Storio-Archiver", version=runtime.version, docs_url=None, redoc_url=None, openapi_url=None
    )
    context = build_context(runtime)
    app.state.web = context
    hide_local_token(runtime)
    for module in ROUTERS:
        app.include_router(module.router)
    mimetypes.add_type(
        "font/woff2", ".woff2"
    )  # o Windows não conhece o tipo e serviria as fontes como binário
    app.mount("/static", StaticFiles(directory=str(runtime.paths.resource_dir / "static")), name="static")
    app.add_exception_handler(StarletteHTTPException, handle_http_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(Exception, handle_unexpected_error)
    app.add_middleware(SecurityMiddleware, context=context)
    context.pages.set_routes(route_paths(app))
    return app


def hide_local_token(runtime: RuntimeLike) -> None:
    """Pede ao mascarador de segredos que esconda o token da janela local em qualquer log."""
    add = getattr(runtime.redactor, "add", None)
    if callable(add) and runtime.local_token:
        add(runtime.local_token)


def iter_routes(routes: Iterable[object]) -> Iterator[tuple[str, frozenset[str]]]:
    """Percorre as rotas, inclusive as de roteadores incluídos, devolvendo (caminho, métodos)."""
    for route in routes:
        inner = getattr(route, "original_router", None)
        if inner is not None:
            yield from iter_routes(inner.routes)
            continue
        path = getattr(route, "path", "")
        if path:
            yield path, frozenset(getattr(route, "methods", None) or ())


def route_paths(app: FastAPI) -> list[str]:
    """Lista os caminhos das rotas registradas (o menu liga só o que existe)."""
    return [path for path, _methods in iter_routes(app.routes)]


def error_response(request: Request, context: WebContext, status: int, texts: tuple[str, str]) -> Response:
    """Monta a resposta de erro: JSON na API, página de erro no resto."""
    if is_api(request.url.path):
        return JSONResponse({"detail": texts[0]}, status_code=status)
    return context.pages.error(access_of(request), status, texts[0], texts[1])


async def handle_http_error(request: Request, exc: Exception) -> Response:
    """Responde aos erros HTTP levantados pelas rotas (404, 403, 401...)."""
    status = getattr(exc, "status_code", 500)
    response = error_response(request, context_of(request), status, ERROR_TEXTS.get(status, UNEXPECTED))
    for name, value in (getattr(exc, "headers", None) or {}).items():
        response.headers[name] = value
    return response


async def handle_validation_error(request: Request, exc: Exception) -> Response:
    """Responde a parâmetros inválidos sem devolver detalhes internos."""
    return error_response(request, context_of(request), 400, ERROR_TEXTS[400])


async def handle_unexpected_error(request: Request, exc: Exception) -> Response:
    """Registra o erro inesperado e responde com a página de erro, já com os cabeçalhos de segurança."""
    get_logger("web").error("Erro inesperado ao atender uma requisição.", f"{type(exc).__name__}: {exc}")
    response = error_response(request, context_of(request), 500, UNEXPECTED)
    apply_security_headers(response.headers, request.url.path)
    return response


class ServerHandle:
    """Controle do servidor em execução: endereço e parada."""

    def __init__(
        self,
        server: uvicorn.Server,
        thread: threading.Thread,
        app: FastAPI,
        host: str,
        port: int,
        scheme: str = "http",
    ) -> None:
        """Guarda o servidor, a thread, o endereço em que ele atende e se é HTTP ou HTTPS."""
        self.server = server
        self.thread = thread
        self.app = app
        self.host = host
        self.port = port
        self.scheme = scheme

    @property
    def url(self) -> str:
        """Devolve o endereço local do servidor (sempre pelo loopback)."""
        return f"{self.scheme}://127.0.0.1:{self.port}"

    def stop(self, timeout: float = STOP_TIMEOUT) -> None:
        """Fecha as conexões ao vivo, pede a parada ao uvicorn e espera a thread terminar."""
        self.app.state.web.hub.close_all()
        self.server.should_exit = True
        self.thread.join(timeout)
        if self.thread.is_alive():
            self.server.force_exit = True
            self.thread.join(timeout)
        get_logger("web").info("Servidor web encerrado.", f"porta={self.port}", code="WEB-STOP")


def run_server(runtime: RuntimeLike, host: str, port: int, tls: TlsLike | None = None) -> ServerHandle:
    """Sobe o uvicorn em uma thread (em HTTPS, se vier o certificado) e devolve o controle já atendendo."""
    app_obj = create_app(runtime)
    scheme = "https" if tls is not None else "http"
    config = uvicorn.Config(
        app_obj,
        host=host,
        port=port,
        log_config=None,
        loop="asyncio",
        http="h11",
        ws="none",
        lifespan="off",
        access_log=False,
        proxy_headers=False,
        server_header=False,
        timeout_graceful_shutdown=3,
        ssl_certfile=str(tls.certfile) if tls is not None else None,
        ssl_keyfile=str(tls.keyfile) if tls is not None else None,
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, name="storio-web", daemon=True)
    thread.start()
    deadline = time.monotonic() + START_TIMEOUT
    while not server.started and thread.is_alive() and time.monotonic() < deadline:
        time.sleep(0.02)
    if not server.started:
        server.should_exit = True
        raise RuntimeError(f"O servidor web não subiu em {host}:{port}.")
    get_logger("web").info("Servidor web iniciado.", f"endereco={scheme}://{host}:{port}", code="WEB-START")
    return ServerHandle(server, thread, app_obj, host, port, scheme)


def pick_port(preferred: int, host: str) -> int:
    """Devolve a porta preferida se ninguém estiver ouvindo nela; senão, outra escolhida pelo sistema."""
    for candidate in (preferred, 0):
        family = socket.AF_INET6 if ":" in host else socket.AF_INET
        try:
            with socket.socket(family, socket.SOCK_STREAM) as probe:
                if os.name != "nt":
                    probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                probe.bind((host, candidate))
                return int(probe.getsockname()[1])
        except OSError:
            continue
    raise OSError(f"Nenhuma porta livre em {host}.")

"""Autoteste: sobe o app em uma pasta temporária, confere as respostas e encerra."""

from __future__ import annotations

import http.cookiejar
import importlib
import json
import sys
import tempfile
import urllib.request
from collections.abc import Callable

from storio_archiver.app.bootstrap import Runtime, build_runtime, shutdown_runtime
from storio_archiver.app.wiring import build_services
from storio_archiver.core.paths import is_frozen
from storio_archiver.web.server import ServerHandle, pick_port, run_server

HOST = "127.0.0.1"
TIMEOUT = 10
# Bibliotecas que o app só importa na hora do uso (o PyInstaller não as vê sozinho): sem elas o
# executável abre, mas falha ao falar com o P5 por SSH ou com a planilha.
DEPENDENCIES = (
    "paramiko",
    "gspread",
    "google.oauth2.service_account",
    "google_auth_oauthlib.flow",
    "pandas",
    "dotenv",
    "markdown",
    "cryptography.x509",
)
# No pacote, a janela também precisa abrir: pywebview e, no Windows, a ponte .NET (pythonnet).
WINDOW_DEPENDENCIES = ("webview",)
WINDOWS_WINDOW_DEPENDENCIES = ("clr",)


def run(emit: Callable[[str], None]) -> int:
    """Roda o autoteste e devolve 0 se tudo respondeu."""
    with tempfile.TemporaryDirectory(prefix="storio-archiver-autoteste-") as folder:
        runtime = build_runtime("server", folder, env={"HOME": folder})
        try:
            problems = run_checks(runtime)
        except Exception as exc:
            problems = [f"{type(exc).__name__}: {exc}"]
        finally:
            if runtime.services is not None:
                runtime.services.shutdown()
            shutdown_runtime(runtime)
    for problem in problems:
        emit(f"autoteste: FALHOU: {problem}")
    if not problems:
        emit(f"autoteste: ok (Storio-Archiver {runtime.version})")
    return 1 if problems else 0


def run_checks(runtime: Runtime) -> list[str]:
    """Monta os serviços (sem início automático), sobe o servidor local, confere e derruba o servidor."""
    problems = check_dependencies()
    build_services(runtime)
    handle = run_server(runtime, HOST, pick_port(0, HOST))
    try:
        return problems + check(runtime, handle)
    finally:
        handle.stop()


def fetch(opener: urllib.request.OpenerDirector, url: str) -> tuple[int, str]:
    """Busca um endereço local e devolve (status, corpo)."""
    with opener.open(url, timeout=TIMEOUT) as response:
        return response.status, response.read().decode("utf-8", errors="replace")


def check(runtime: Runtime, handle: ServerHandle) -> list[str]:
    """Confere saúde, entrada pelo token, página inicial, eventos e arquivos estáticos."""
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    problems: list[str] = []
    status, body = fetch(opener, f"{handle.url}/health")
    if status != 200 or json.loads(body).get("version") != runtime.version:
        problems.append("/health não respondeu com a versão")
    status, body = fetch(opener, f"{handle.url}/entrar?token={runtime.local_token}")
    if status != 200 or "<h1" not in body:
        problems.append("a entrada pelo token não levou à página inicial")
    runtime.bus.publish("TICK", {"now": runtime.clock.now().isoformat(timespec="seconds")}, "tick")
    status, body = fetch(opener, f"{handle.url}/api/events?topics=tick")
    if status != 200 or not json.loads(body).get("events"):
        problems.append("/api/events não devolveu o evento publicado")
    status, body = fetch(opener, f"{handle.url}/static/css/app.css")
    if status != 200 or "@layer" not in body:
        problems.append("os arquivos estáticos não foram servidos")
    return problems + check_pages(opener, handle)


def check_pages(opener: urllib.request.OpenerDirector, handle: ServerHandle) -> list[str]:
    """Confere Gravação, /api/state (fluxo ocioso), Varredura e Ajuda (com o manual no pacote)."""
    problems: list[str] = []
    status, body = fetch(opener, f"{handle.url}/gravacao")
    if status != 200 or "<h1" not in body:
        problems.append("a página Gravação não respondeu")
    status, body = fetch(opener, f"{handle.url}/api/state")
    flow = (json.loads(body).get("app") or {}).get("flow") or {} if status == 200 else {}
    if flow.get("phase") != "idle":
        problems.append("/api/state não trouxe o fluxo ocioso")
    status, body = fetch(opener, f"{handle.url}/varredura")
    if status != 200:
        problems.append("a página Varredura não respondeu")
    status, body = fetch(opener, f"{handle.url}/ajuda")
    if status != 200 or 'id="novidades"' not in body:
        problems.append("a página Ajuda não respondeu")
    elif is_frozen() and 'data-manual="presente"' not in body:
        problems.append("o manual não veio no pacote")
    return problems


def check_dependencies() -> list[str]:
    """Confere as bibliotecas importadas só na hora do uso (no pacote, também as da janela)."""
    names = list(DEPENDENCIES)
    if is_frozen():
        names += WINDOW_DEPENDENCIES
        if sys.platform == "win32":
            names += WINDOWS_WINDOW_DEPENDENCIES
    problems: list[str] = []
    for name in names:
        try:
            importlib.import_module(name)
        except Exception as exc:  # qualquer falha de carga conta, não só ImportError
            problems.append(f"biblioteca {name} não carregou ({type(exc).__name__}: {exc})")
    return problems

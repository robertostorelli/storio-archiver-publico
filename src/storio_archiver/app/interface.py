"""Interface do app: sobe os serviços e as escutas, abre a janela ou o navegador e encerra tudo no fim."""

from __future__ import annotations

import argparse
import signal
import threading
import webbrowser
from collections.abc import Callable
from typing import Any

from storio_archiver.app.bootstrap import Runtime, build_runtime, shutdown_runtime
from storio_archiver.app.desktop import CloseGuard, open_window, webview_available
from storio_archiver.app.diagnostics import Diagnostics
from storio_archiver.app.instance import InstanceLock
from storio_archiver.app.wiring import build_services
from storio_archiver.core.paths import build_paths, ensure_dirs
from storio_archiver.core.stop import StopToken
from storio_archiver.logs.api import get_logger
from storio_archiver.web.server import ServerHandle, pick_port, run_server

APP_TITLE = "Storio-Archiver"
EXIT_OK = 0
EXIT_ERROR = 1
EXIT_BUSY = 3
LOCAL_HOST = "127.0.0.1"
LAN_HOST = "0.0.0.0"
WINDOW_MODE = "window"
SERVER_MODE = "server"
CONFIRM_PATH = "/encerrar"
POLL_SECONDS = 0.5
SECOND_MARK = "segunda=1"

Emit = Callable[[str], None]


def run_interface(args: argparse.Namespace, raw: list[str], emit: Emit) -> int:
    """Abre a interface (janela ou servidor), garantindo uma instância só por pasta de dados."""
    mode = SERVER_MODE if args.server else WINDOW_MODE
    paths = build_paths(args.data_dir)
    ensure_dirs(paths)
    lock = InstanceLock(paths.lock_file)
    if not lock.acquire():
        return attach_to_running(lock, mode, args.no_browser, emit)
    runtime = build_runtime(mode, args.data_dir, console=args.server, argv=raw)
    diagnostics = Diagnostics(runtime.paths.logs_dir, runtime.version, runtime.mode)
    diagnostics.start()
    handles: list[ServerHandle] = []
    try:
        build_services(runtime)
        handles.extend(start_web(runtime, args.port))
        lock.write_owner(
            {"port": handles[0].port, "url": local_url(runtime, handles[0]), "boot": runtime.bus.boot_id}
        )
        runtime.heartbeat.start()
        runtime.services.archive.auto_start()  # uma vez por processo; nunca por uma rota ou outra janela
        return serve(runtime, handles, args.no_browser, emit)
    except Exception as exc:
        get_logger("app").exception(
            "Erro inesperado ao abrir o app.", f"{type(exc).__name__}: {exc}", code="APP-ERROR"
        )
        emit(f"Não foi possível abrir o {APP_TITLE}: {exc}")
        return EXIT_ERROR
    finally:
        close_interface(runtime, handles, lock, diagnostics)


def close_interface(
    runtime: Runtime, handles: list[ServerHandle], lock: InstanceLock, diagnostics: Diagnostics | None = None
) -> None:
    """Encerra na ordem: escutas, serviços (se chegaram a existir), trava, diagnóstico e runtime."""
    try:
        for handle in handles:
            stop_handle(handle)
        if runtime.services is not None:
            runtime.services.shutdown()
    finally:
        lock.release()
        if diagnostics is not None:
            diagnostics.stop()  # só num encerramento normal a marca de sessão aberta é apagada
        shutdown_runtime(runtime)


def stop_handle(handle: ServerHandle) -> None:
    """Derruba uma escuta; falha fica no log e não impede as outras nem o encerramento dos serviços."""
    try:
        handle.stop()
    except Exception as exc:
        get_logger("app").warning("Uma escuta não parou direito.", f"{type(exc).__name__}: {exc}")


def start_web(runtime: Runtime, port: int | None) -> list[ServerHandle]:
    """Sobe as escutas (a 1ª é sempre a local, em HTTP) e informa aos serviços as portas reais."""
    settings = runtime.store.current()
    base = port or settings.web_port
    wants_https = bool(settings.web_lan_access and settings.web_https)
    host = LAN_HOST if settings.web_lan_access and not wants_https else LOCAL_HOST
    handles = [run_server(runtime, host, pick_port(base, host))]
    try:
        if wants_https:
            handles.extend(start_https(runtime, base + 1))
    except BaseException:
        for handle in handles:
            stop_handle(handle)
        raise
    listeners = [listener_info("http", handles[0])]
    listeners.extend(listener_info("https", handle) for handle in handles[1:])
    runtime.services.set_listeners(listeners)
    return handles


def start_https(runtime: Runtime, port: int) -> list[ServerHandle]:
    """Sobe a escuta da rede em HTTPS; sem certificado ela não sobe (a rede nunca fica em HTTP por engano)."""
    tls = runtime.services.settings.tls_files()
    if tls is None:
        get_logger("app").error(
            "O acesso pela rede não subiu: não há certificado para o HTTPS.",
            "web_https=True, web_lan_access=True, escuta_local=mantida",
        )
        return []
    return [run_server(runtime, LAN_HOST, pick_port(port, LAN_HOST), tls=tls)]


def listener_info(scheme: str, handle: ServerHandle) -> dict[str, Any]:
    """Descreve uma escuta que subiu: esquema, endereço, porta real e se ela atende a rede."""
    return {"scheme": scheme, "host": handle.host, "port": handle.port, "lan": handle.host == LAN_HOST}


def local_url(runtime: Runtime, handle: ServerHandle) -> str:
    """Monta o endereço local que já entra com o token desta abertura."""
    return f"{handle.url}/entrar?token={runtime.local_token}"


def serve(runtime: Runtime, handles: list[ServerHandle], no_browser: bool, emit: Emit) -> int:
    """Mostra a interface: janela própria quando possível; senão, navegador; no servidor, só espera."""
    handle = handles[0]
    url = local_url(runtime, handle)
    services = runtime.services
    window_mode = runtime.mode == WINDOW_MODE
    if window_mode and webview_available():
        try:
            confirm_url = f"{handle.url}{CONFIRM_PATH}"
            open_window(url, APP_TITLE, CloseGuard(services), quit=services.quit, confirm_url=confirm_url)
            return EXIT_OK
        except Exception as exc:
            get_logger("app").warning(
                "A janela própria não abriu. Abrindo no navegador.", f"{type(exc).__name__}: {exc}"
            )
    if window_mode and not no_browser:
        webbrowser.open(url)
    emit(f"{APP_TITLE} {runtime.version} em {handle.url} (Ctrl+C para encerrar)")
    emit(f"Para entrar neste computador: {url}")
    return wait_for_interrupt(services.quit if window_mode else None)


def always_close() -> bool:
    """Permite fechar a janela da segunda abertura: fechar essa janela só fecha ela."""
    return True


class SignalStop:
    """Recebe o Ctrl+C ou o pedido de término do sistema e marca que é hora de encerrar."""

    def __init__(self) -> None:
        """Começa sem pedido de encerramento."""
        self.event = threading.Event()

    def __call__(self, signum: int, frame: object) -> None:
        """Marca o encerramento quando o sinal chega."""
        self.event.set()


def wait_for_interrupt(quit: StopToken | None = None) -> int:
    """Fica de pé até o Ctrl+C, o pedido de término do sistema ou o encerramento pedido pela tela."""
    stop = SignalStop()
    try:
        signal.signal(signal.SIGINT, stop)
        signal.signal(signal.SIGTERM, stop)
    except ValueError:
        pass
    try:
        while not stop.event.wait(POLL_SECONDS):
            if quit is not None and quit.requested:
                break
    except KeyboardInterrupt:
        pass
    return EXIT_OK


def second_opening_url(url: str) -> str:
    """Acrescenta à URL da ficha a marca "segunda=1", para a instância viva registrar a abertura."""
    return url + ("&" if "?" in url else "?") + SECOND_MARK


def attach_to_running(lock: InstanceLock, mode: str, no_browser: bool, emit: Emit) -> int:
    """Outra instância já está aberta nesta pasta de dados: leva a pessoa até ela (sem iniciar nada)."""
    owner: dict[str, Any] = lock.read_owner() or {}
    url = str(owner.get("url") or "")
    emit(f"O {APP_TITLE} já está aberto nesta pasta de dados.")
    if not url or mode == SERVER_MODE:
        return EXIT_BUSY
    url = second_opening_url(url)
    if webview_available():
        try:
            open_window(url, APP_TITLE, always_close)
            return EXIT_OK
        except Exception as exc:
            get_logger("app").warning(
                "A janela própria não abriu. Abrindo no navegador.", f"{type(exc).__name__}: {exc}"
            )
    if not no_browser:
        webbrowser.open(url)
    return EXIT_OK

"""Janela própria do app (pywebview). Único módulo que importa o pywebview."""

from __future__ import annotations

import importlib.util
import os
import sys
import threading
from collections.abc import Callable
from typing import Any

from storio_archiver.core.stop import StopToken
from storio_archiver.logs.api import get_logger

WINDOW_SIZE = (1320, 820)
WINDOW_MIN_SIZE = (800, 600)
BACKGROUND = "#020d1f"
QUIT_POLL_SECONDS = 0.5
QUIT_DELAY_SECONDS = 0.3  # tempo para a resposta do POST /encerrar sair antes de a janela fechar
WATCHER_THREAD = "storio-janela"
CONFIRM_THREAD = "storio-janela-confirmar"
# Pastas do pacote com DLLs .NET que a janela carrega no Windows (pywebview -> pythonnet -> clr_loader).
DOTNET_FOLDERS = ("pythonnet", "clr_loader", "webview")
ZONE_STREAM = ":Zone.Identifier"
WINDOW_EVENTS = ("shown", "loaded", "minimized", "restored", "closed")


def unblock_bundle() -> int:
    """No Windows, tira a marca "baixado da internet" das DLLs do próprio pacote; devolve quantas tirou.

    O .NET se recusa a carregar DLL marcada (erro "Failed to resolve Python.Runtime.Loader.Initialize"),
    e o zip baixado do GitHub marca todos os arquivos. É o mesmo que o Unblock-File do PowerShell.
    """
    bundle = getattr(sys, "_MEIPASS", None)
    if sys.platform != "win32" or not bundle:
        return 0
    removed = 0
    for folder in DOTNET_FOLDERS:
        for root, _dirs, files in os.walk(os.path.join(bundle, folder)):
            for name in files:
                if name.lower().endswith((".dll", ".exe")) and _drop_zone_mark(os.path.join(root, name)):
                    removed += 1
    if removed:
        get_logger("app").info("Arquivos da janela desbloqueados.", f"arquivos={removed}")
    return removed


def _drop_zone_mark(path: str) -> bool:
    """Apaga o fluxo alternativo Zone.Identifier de um arquivo; devolve True se existia."""
    try:
        os.remove(path + ZONE_STREAM)
    except OSError:
        return False
    return True


def webview_available() -> bool:
    """Diz se o pywebview está instalado nesta máquina."""
    return importlib.util.find_spec("webview") is not None


class CloseGuard:
    """Decide se a janela pode fechar agora: com gravação em andamento, só depois da confirmação."""

    def __init__(self, services: Any) -> None:
        """Guarda os serviços (services.hub.Services) que dizem se há fluxo e se o encerramento foi pedido."""
        self._services = services

    def __call__(self) -> bool:
        """Devolve True se a janela pode fechar agora; False manda mostrar a página de confirmação."""
        if self._services.quit.requested:
            return True  # o encerramento veio da rota, já confirmado
        if not self._services.archive.is_running():
            return True
        get_logger("app").info(
            "Fechamento da janela com gravação em andamento: pedindo confirmação.", code="APP-CLOSE-ASKED"
        )
        return False


class ClosingHandler:
    """O que fica ligado ao evento `closing` da janela: sem parâmetros, volta na hora."""

    def __init__(self, window: Any, on_closing: Callable[[], bool], confirm_url: str = "") -> None:
        """Guarda a janela, quem decide o fechamento e a página de confirmação."""
        self._window = window
        self._on_closing = on_closing
        self._confirm_url = confirm_url

    def __call__(self) -> bool:
        """Pergunta se pode fechar; se não puder, leva a janela para a confirmação e a mantém aberta."""
        if self._on_closing():
            return True
        if self._confirm_url:
            # Em thread curta: carregar a página de dentro do manipulador pode travar a janela.
            threading.Thread(target=self._load_confirmation, name=CONFIRM_THREAD, daemon=True).start()
        return False

    def _load_confirmation(self) -> None:
        """Manda a janela para a página de confirmação; falha fica só no log."""
        try:
            self._window.load_url(self._confirm_url)
        except Exception as exc:
            get_logger("app").warning(
                "A página de confirmação do encerramento não abriu.", f"{type(exc).__name__}: {exc}"
            )


class QuitWatcher:
    """Thread que fecha a janela quando o encerramento é pedido pela página (POST /encerrar)."""

    def __init__(
        self,
        window: Any,
        quit: StopToken,
        poll: float = QUIT_POLL_SECONDS,
        delay: float = QUIT_DELAY_SECONDS,
    ) -> None:
        """Guarda a janela e o pedido de encerramento; não cria a thread."""
        self._window = window
        self._quit = quit
        self._poll = poll
        self._delay = delay
        self._done = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        """Sobe a thread que vigia o pedido (uma vez só)."""
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name=WATCHER_THREAD, daemon=True)
            self._thread.start()

    def stop(self) -> None:
        """Encerra a vigia (a janela já fechou por outro caminho)."""
        self._done.set()

    def join(self, timeout: float | None = None) -> bool:
        """Espera a thread da vigia; devolve True se ela terminou."""
        if self._thread is None:
            return True
        self._thread.join(timeout)
        return not self._thread.is_alive()

    def _run(self) -> None:
        """Espera o pedido em laço; quando chega, dá tempo à resposta e destrói a janela."""
        while not self._done.is_set():
            if not self._quit.wait(self._poll):
                continue
            if self._done.wait(self._delay):
                return
            try:
                self._window.destroy()
            except Exception as exc:
                get_logger("app").warning("A janela não fechou ao encerrar.", f"{type(exc).__name__}: {exc}")
            return


class WindowEventLog:
    """Registra um evento da janela (mostrada, carregada, minimizada, restaurada, fechada) no log."""

    def __init__(self, event: str) -> None:
        """Guarda o nome do evento."""
        self._event = event

    def __call__(self) -> None:
        """Grava a linha do evento; nunca levanta (não pode derrubar a janela)."""
        try:
            get_logger("app").debug("Evento da janela.", f"evento={self._event}", code="APP-WINDOW")
        except Exception:
            return


def log_window_events(window: Any) -> None:
    """Liga o registro dos eventos da janela que ajudam a entender uma queda ou travamento."""
    for name in WINDOW_EVENTS:
        event = getattr(window.events, name, None)
        if event is not None:
            event += WindowEventLog(name)


def open_window(
    url: str,
    title: str,
    on_closing: Callable[[], bool],
    quit: StopToken | None = None,
    confirm_url: str = "",
) -> None:
    """Abre a janela e só volta quando ela é fechada; `on_closing` devolve False para manter aberta."""
    unblock_bundle()
    import webview

    webview.settings["ALLOW_DOWNLOADS"] = True
    window = webview.create_window(
        title,
        url,
        width=WINDOW_SIZE[0],
        height=WINDOW_SIZE[1],
        min_size=WINDOW_MIN_SIZE,
        background_color=BACKGROUND,
        text_select=True,
    )
    window.events.closing += ClosingHandler(window, on_closing, confirm_url)
    log_window_events(window)
    watcher = QuitWatcher(window, quit) if quit is not None else None
    if watcher is not None:
        watcher.start()
    try:
        if sys.platform == "win32":
            webview.start(gui="edgechromium")
        else:
            webview.start()
        get_logger("app").debug("Laço da janela terminou.", "webview.start voltou", code="APP-WINDOW")
    finally:
        if watcher is not None:
            watcher.stop()

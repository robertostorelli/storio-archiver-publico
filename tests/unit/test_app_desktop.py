"""Testes da janela própria sem o pywebview: fechamento com confirmação e encerramento pela página."""

from __future__ import annotations

import sys
import threading
import types
from collections.abc import Iterator
from typing import Any

import pytest
from services_support import LogCapture, capturing_logs

from storio_archiver.app import desktop
from storio_archiver.app.desktop import CloseGuard, ClosingHandler, QuitWatcher, open_window
from storio_archiver.core.stop import StopToken


@pytest.fixture
def logs() -> Iterator[LogCapture]:
    """Captura os registros de log do app durante o teste."""
    with capturing_logs() as capture:
        yield capture


class FakeArchive:
    """Dublê do serviço do fluxo: só diz se há fluxo."""

    def __init__(self, running: bool) -> None:
        """Guarda a resposta."""
        self.running = running

    def is_running(self) -> bool:
        """Diz se há fluxo."""
        return self.running


class FakeServices:
    """Dublê de Services com o que o CloseGuard usa."""

    def __init__(self, running: bool) -> None:
        """Monta o pedido de encerramento e o serviço do fluxo."""
        self.quit = StopToken()
        self.archive = FakeArchive(running)


class Handlers(list):
    """Lista de manipuladores de um evento do pywebview (aceita `+=`)."""

    def __iadd__(self, handler: Any) -> Handlers:  # type: ignore[override]
        """Registra o manipulador."""
        self.append(handler)
        return self


class FakeWindow:
    """Janela falsa: anota as páginas carregadas e se foi destruída."""

    def __init__(self) -> None:
        """Começa aberta, sem página carregada."""
        self.events = types.SimpleNamespace(closing=Handlers(), closed=Handlers())
        self.loaded: list[tuple[str, str]] = []
        self.destroyed = threading.Event()
        self.navigated = threading.Event()
        self.fail = False

    def load_url(self, url: str) -> None:
        """Anota a página e a thread que pediu."""
        if self.fail:
            raise RuntimeError("janela fechada")
        self.loaded.append((url, threading.current_thread().name))
        self.navigated.set()

    def destroy(self) -> None:
        """Marca a janela como destruída."""
        if self.fail:
            raise RuntimeError("janela já fechada")
        self.destroyed.set()


def fake_webview(window: FakeWindow, on_start: Any = None) -> types.ModuleType:
    """Monta um módulo `webview` falso que entrega a janela dada e anota como foi usado."""
    module = types.ModuleType("webview")
    module.settings = {}  # type: ignore[attr-defined]
    module.created = []  # type: ignore[attr-defined]
    module.started = []  # type: ignore[attr-defined]

    def create_window(title: str, url: str, **options: Any) -> FakeWindow:
        module.created.append((title, url, options))  # type: ignore[attr-defined]
        return window

    def start(**options: Any) -> None:
        module.started.append(options)  # type: ignore[attr-defined]
        if on_start is not None:
            on_start()

    module.create_window = create_window  # type: ignore[attr-defined]
    module.start = start  # type: ignore[attr-defined]
    return module


# ------------------------------------------------------------------------------------- CloseGuard


def test_fechar_sem_gravacao_fecha_na_hora(logs: LogCapture) -> None:
    assert CloseGuard(FakeServices(running=False))() is True
    assert logs.by_code("APP-CLOSE-ASKED") == []


def test_fechar_com_gravacao_pede_confirmacao(logs: LogCapture) -> None:
    services = FakeServices(running=True)
    guard = CloseGuard(services)
    assert guard() is False
    asked = logs.by_code("APP-CLOSE-ASKED")
    assert len(asked) == 1 and asked[0]["level"] == "INFO"
    services.archive.running = False  # o fluxo terminou: a janela volta a fechar direto
    assert guard() is True and len(logs.by_code("APP-CLOSE-ASKED")) == 1


def test_fechar_depois_de_confirmado_pela_pagina_fecha_mesmo_com_gravacao(logs: LogCapture) -> None:
    services = FakeServices(running=True)
    services.quit.request("encerrar pela tela")
    assert CloseGuard(services)() is True
    assert logs.by_code("APP-CLOSE-ASKED") == []


def test_modulo_nao_importa_o_pywebview() -> None:
    assert "webview" not in vars(desktop), "o pywebview só é importado dentro de open_window"
    assert isinstance(desktop.webview_available(), bool)


# ---------------------------------------------------------------------------- evento de fechamento


def test_manipulador_do_fechamento_mostra_a_confirmacao_e_mantem_a_janela() -> None:
    window = FakeWindow()
    answers = [False, True]
    handler = ClosingHandler(window, lambda: answers.pop(0), "http://127.0.0.1:8765/encerrar")
    assert handler() is False
    assert window.navigated.wait(5)
    assert window.loaded == [("http://127.0.0.1:8765/encerrar", "storio-janela-confirmar")]
    assert handler() is True and len(window.loaded) == 1


def test_manipulador_sem_pagina_de_confirmacao_so_devolve_a_resposta() -> None:
    window = FakeWindow()
    assert ClosingHandler(window, lambda: False)() is False
    assert ClosingHandler(window, lambda: True, "http://x/encerrar")() is True
    assert window.loaded == []


def test_falha_ao_carregar_a_confirmacao_nao_derruba_nada(logs: LogCapture) -> None:
    window = FakeWindow()
    window.fail = True
    handler = ClosingHandler(window, lambda: False, "http://127.0.0.1:1/encerrar")
    assert handler() is False
    handler._load_confirmation()
    assert any("confirmação do encerramento" in item["msg"] for item in logs.items)


def test_manipulador_nao_tem_parametros() -> None:
    import inspect

    handler = ClosingHandler(FakeWindow(), lambda: True)
    assert len(inspect.signature(handler).parameters) == 0, "o pywebview passaria a janela se houvesse um"


# ------------------------------------------------------------------------- encerrar pela página


def test_pedido_de_encerramento_destroi_a_janela_depois_da_resposta() -> None:
    window, quit_token = FakeWindow(), StopToken()
    watcher = QuitWatcher(window, quit_token, poll=0.02, delay=0.05)
    watcher.start()
    watcher.start()  # uma thread só
    assert window.destroyed.wait(0.2) is False, "sem pedido, a janela fica aberta"
    quit_token.request("encerrar pela tela")
    assert window.destroyed.wait(5)
    assert watcher.join(5) is True
    assert [t for t in threading.enumerate() if t.name == "storio-janela"] == []


def test_vigia_para_quando_a_janela_fecha_por_outro_caminho() -> None:
    window, quit_token = FakeWindow(), StopToken()
    watcher = QuitWatcher(window, quit_token, poll=0.02, delay=0.02)
    assert watcher.join(0) is True  # antes de subir, não há o que esperar
    watcher.start()
    watcher.stop()
    assert watcher.join(5) is True and not window.destroyed.is_set()


def test_falha_ao_destruir_a_janela_fica_so_no_log(logs: LogCapture) -> None:
    window, quit_token = FakeWindow(), StopToken()
    window.fail = True
    quit_token.request("encerrar pela tela")
    watcher = QuitWatcher(window, quit_token, poll=0.01, delay=0.01)
    watcher.start()
    assert watcher.join(5) is True
    assert any("não fechou ao encerrar" in item["msg"] for item in logs.items)


# ------------------------------------------------------------------------------------ open_window


def test_abrir_a_janela_liga_o_fechamento_e_a_vigia(monkeypatch: pytest.MonkeyPatch) -> None:
    window, quit_token = FakeWindow(), StopToken()
    seen: dict[str, Any] = {}

    def while_open() -> None:
        seen["watchers"] = [t.name for t in threading.enumerate() if t.name == "storio-janela"]
        seen["first_try"] = window.events.closing[0]()  # a pessoa tenta fechar com gravação
        assert window.navigated.wait(5)
        quit_token.request("encerrar pela tela")  # confirma na página
        assert window.destroyed.wait(5)
        seen["second_try"] = window.events.closing[0]()

    module = fake_webview(window, while_open)
    monkeypatch.setitem(sys.modules, "webview", module)
    services = FakeServices(running=True)
    services.quit = quit_token
    open_window(
        "http://127.0.0.1:8765/entrar?token=x",
        "Storio-Archiver",
        CloseGuard(services),
        quit=quit_token,
        confirm_url="http://127.0.0.1:8765/encerrar",
    )
    assert module.settings == {"ALLOW_DOWNLOADS": True}
    title, url, options = module.created[0]
    assert (title, url) == ("Storio-Archiver", "http://127.0.0.1:8765/entrar?token=x")
    assert options["min_size"] == (800, 600) and options["text_select"] is True
    assert module.started == ([{"gui": "edgechromium"}] if sys.platform == "win32" else [{}])
    assert seen == {"watchers": ["storio-janela"], "first_try": False, "second_try": True}
    assert window.loaded[0][0] == "http://127.0.0.1:8765/encerrar"
    assert isinstance(window.events.closing[0], ClosingHandler) and len(window.events.closing) == 1


def test_abrir_a_janela_sem_vigia_como_na_segunda_abertura(monkeypatch: pytest.MonkeyPatch) -> None:
    window = FakeWindow()
    seen: list[Any] = []

    def while_open() -> None:
        seen.append([t.name for t in threading.enumerate() if t.name == "storio-janela"])
        seen.append(window.events.closing[0]())

    monkeypatch.setitem(sys.modules, "webview", fake_webview(window, while_open))
    open_window("http://127.0.0.1:1/entrar?token=x", "Storio-Archiver", lambda: True)
    assert seen == [[], True] and window.loaded == [] and not window.destroyed.is_set()


def test_vigia_e_desligada_mesmo_se_a_janela_quebrar(monkeypatch: pytest.MonkeyPatch) -> None:
    window = FakeWindow()

    def broken() -> None:
        raise RuntimeError("sem interface gráfica")

    monkeypatch.setitem(sys.modules, "webview", fake_webview(window, broken))
    with pytest.raises(RuntimeError, match="sem interface gráfica"):
        open_window("http://127.0.0.1:1/", "Storio-Archiver", lambda: True, quit=StopToken())
    deadline = threading.Event()
    for _ in range(100):
        if not [t for t in threading.enumerate() if t.name == "storio-janela"]:
            break
        deadline.wait(0.05)
    assert [t for t in threading.enumerate() if t.name == "storio-janela"] == []


def test_janela_abre_com_minimo_de_800x600(monkeypatch: pytest.MonkeyPatch) -> None:
    """PAR-195: a janela abre em 1320x820 e não encolhe abaixo de 800x600 (a área útil, 784x530, funciona)."""
    window = FakeWindow()
    module = fake_webview(window)
    monkeypatch.setitem(sys.modules, "webview", module)
    open_window("http://127.0.0.1:1/entrar?token=x", "Storio-Archiver", lambda: True)
    _title, _url, options = module.created[0]
    assert desktop.WINDOW_MIN_SIZE == (800, 600) and options["min_size"] == (800, 600)
    assert (options["width"], options["height"]) == desktop.WINDOW_SIZE == (1320, 820)


def test_desbloqueio_tira_a_marca_so_no_windows_empacotado(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    """Fora do Windows ou fora do pacote não faz nada; no Windows apaga o Zone.Identifier das DLLs .NET."""
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    monkeypatch.setattr(sys, "platform", "linux")
    assert desktop.unblock_bundle() == 0
    (tmp_path / "pythonnet" / "runtime").mkdir(parents=True)
    (tmp_path / "pythonnet" / "runtime" / "Python.Runtime.dll").write_bytes(b"x")
    (tmp_path / "pythonnet" / "runtime" / "leia.txt").write_bytes(b"x")
    apagados: list[str] = []
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(desktop.os, "remove", apagados.append)
    assert desktop.unblock_bundle() == 1
    assert apagados == [str(tmp_path / "pythonnet" / "runtime" / "Python.Runtime.dll") + ":Zone.Identifier"]

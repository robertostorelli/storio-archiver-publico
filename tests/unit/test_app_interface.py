"""Testes da interface do app: ordem da subida, início automático único, escutas e falha ao abrir."""

from __future__ import annotations

import ast
import json
import threading
import time
from pathlib import Path
from typing import Any

import pytest
from services_support import capturing_logs

from storio_archiver.app import bootstrap, cli, cli_modes, desktop, interface
from storio_archiver.app.instance import InstanceLock
from storio_archiver.core.stop import StopToken


class FakeHandle:
    """Escuta falsa: endereço, porta e o registro da parada."""

    def __init__(self, calls: list[str], host: str, port: int, tls: Any = None) -> None:
        """Guarda onde "atende" e se é HTTPS."""
        self.calls = calls
        self.host = host
        self.port = port
        self.tls = tls

    @property
    def url(self) -> str:
        """Endereço pelo loopback, como o ServerHandle."""
        return f"{'https' if self.tls is not None else 'http'}://127.0.0.1:{self.port}"

    def stop(self) -> None:
        """Anota a parada."""
        self.calls.append(f"stop:{self.port}")


class FakeSettingsService:
    """Dublê do SettingsService: só entrega o certificado."""

    def __init__(self, tls: Any) -> None:
        """Guarda o que tls_files devolve."""
        self.tls = tls

    def tls_files(self) -> Any:
        """Devolve o certificado do teste (ou None)."""
        return self.tls


class FakeArchive:
    """Dublê do ArchiveService: conta os inícios automáticos."""

    def __init__(self, calls: list[str]) -> None:
        """Liga ao registro comum de chamadas."""
        self.calls = calls
        self.auto_starts = 0

    def auto_start(self, origin: str = "agendador") -> str:
        """Anota a chamada."""
        self.auto_starts += 1
        self.calls.append("auto_start")
        return "scheduler_off"

    def is_running(self) -> bool:
        """Sem fluxo."""
        return False


class FakeServices:
    """Dublê de Services: anota escutas e encerramento."""

    def __init__(self, calls: list[str], tls: Any = None) -> None:
        """Monta as partes que a interface usa."""
        self.calls = calls
        self.archive = FakeArchive(calls)
        self.settings = FakeSettingsService(tls)
        self.quit = StopToken()
        self.listeners: list[dict[str, Any]] = []

    def set_listeners(self, listeners: list[dict[str, Any]]) -> None:
        """Guarda as escutas informadas."""
        self.listeners = listeners
        self.calls.append("set_listeners")

    def shutdown(self, timeout: float = 5.0) -> None:
        """Anota o encerramento."""
        self.calls.append("services.shutdown")


class Stage:
    """Troca as peças de `interface` por gravadores, mantendo run_interface e start_web de verdade."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, tls: Any = None) -> None:
        """Instala os gravadores; `fail_at` escolhe a etapa que levanta."""
        self.calls: list[str] = []
        self.tmp_path = tmp_path
        self.tls = tls
        self.fail_at = ""
        self.runtime: Any = None
        self.services: FakeServices | None = None
        self.handles: list[FakeHandle] = []
        self.busy_ports: set[int] = set()
        self.emitted: list[str] = []
        self.served: list[Any] = []
        self.real_build_runtime = bootstrap.build_runtime
        self.real_shutdown = bootstrap.shutdown_runtime
        monkeypatch.setattr(interface, "build_runtime", self.build_runtime)
        monkeypatch.setattr(interface, "shutdown_runtime", self.shutdown_runtime)
        monkeypatch.setattr(interface, "build_services", self.build_services)
        monkeypatch.setattr(interface, "run_server", self.run_server)
        monkeypatch.setattr(interface, "pick_port", self.pick_port)
        monkeypatch.setattr(interface, "serve", self.serve)
        monkeypatch.setattr(InstanceLock, "write_owner", self.write_owner)
        monkeypatch.setattr(InstanceLock, "release", self.release)
        self.real_write_owner = InstanceLock.write_owner
        self.owner: dict[str, Any] = {}

    def check(self, step: str) -> None:
        """Anota a etapa e levanta se for a escolhida para falhar."""
        self.calls.append(step)
        if self.fail_at == step:
            raise RuntimeError(f"falhou em {step}")

    def build_runtime(self, mode: str, data_dir: Any, **kwargs: Any) -> Any:
        """Monta o runtime de verdade na pasta do teste (sem console) e troca o batimento."""
        self.calls.append("build_runtime")
        self.runtime = self.real_build_runtime(mode, data_dir, env={"HOME": str(self.tmp_path)})
        self.runtime.heartbeat = Recorder(self.calls, "heartbeat")
        return self.runtime

    def shutdown_runtime(self, runtime: Any) -> None:
        """Anota e encerra o runtime de verdade."""
        self.calls.append("shutdown_runtime")
        self.real_shutdown(runtime)

    def build_services(self, runtime: Any, *args: Any, **kwargs: Any) -> FakeServices:
        """Fica no lugar da montagem real (que depende das outras áreas)."""
        self.check("build_services")
        self.services = FakeServices(self.calls, self.tls)
        runtime.services = self.services
        return self.services

    def pick_port(self, preferred: int, host: str) -> int:
        """Devolve a porta pedida, ou outra se o teste a marcou como ocupada."""
        return preferred + 1000 if preferred in self.busy_ports else preferred

    def run_server(self, runtime: Any, host: str, port: int, **kwargs: Any) -> FakeHandle:
        """Sobe uma escuta falsa."""
        self.check(f"run_server:{host}:{port}")
        self.handles.append(FakeHandle(self.calls, host, port, kwargs.get("tls")))
        return self.handles[-1]

    def write_owner(self, info: dict[str, Any]) -> None:
        """Anota a ficha da instância."""
        self.owner = info
        self.calls.append("write_owner")

    def release(self) -> None:
        """Anota a soltura da trava."""
        self.calls.append("lock.release")

    def serve(self, runtime: Any, handles: list[Any], no_browser: bool, emit: Any) -> int:
        """Fica no lugar de serve: anota e devolve 0."""
        self.check("serve")
        self.served.append((list(handles), no_browser))
        return 0

    def run(self, *argv: str) -> int:
        """Roda run_interface com os argumentos dados."""
        args = cli.build_parser().parse_args(["--data-dir", str(self.tmp_path), *argv])
        return interface.run_interface(args, list(argv), self.emitted.append)

    def configure(self, text: str) -> None:
        """Grava o config.ini sintético da pasta do teste."""
        (self.tmp_path / "config.ini").write_text(text, encoding="utf-8")


class Recorder:
    """Dublê do batimento: anota start e stop."""

    def __init__(self, calls: list[str], name: str) -> None:
        """Liga ao registro comum."""
        self.calls = calls
        self.name = name

    def start(self) -> None:
        """Anota o início."""
        self.calls.append(f"{self.name}.start")

    def stop(self) -> None:
        """Anota a parada."""
        self.calls.append(f"{self.name}.stop")


WEB_LAN = "[Web]\nweb_port = 8765\nweb_lan_access = true\nweb_https = {https}\n"


# ------------------------------------------------------------------------------- ordem da subida


@pytest.mark.parametrize("argv", [(), ("--server",)], ids=["janela", "servidor"])
def test_ordem_de_run_interface(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, argv: tuple[str, ...]
) -> None:
    stage = Stage(monkeypatch, tmp_path)
    assert stage.run(*argv) == interface.EXIT_OK
    assert stage.calls == [
        "build_runtime",
        "build_services",
        "run_server:127.0.0.1:8765",
        "set_listeners",
        "write_owner",
        "heartbeat.start",
        "auto_start",
        "serve",
        "stop:8765",
        "services.shutdown",
        "lock.release",
        "shutdown_runtime",
        "heartbeat.stop",
    ]
    assert stage.runtime.mode == ("server" if argv else "window")
    assert stage.owner["port"] == 8765 and stage.owner["boot"] == stage.runtime.bus.boot_id
    assert stage.owner["url"] == f"http://127.0.0.1:8765/entrar?token={stage.runtime.local_token}"
    assert stage.emitted == []


def test_inicio_automatico_so_na_subida_do_backend(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    stage = Stage(monkeypatch, tmp_path)
    assert stage.run("--server") == interface.EXIT_OK
    assert stage.services is not None and stage.services.archive.auto_starts == 1
    assert stage.calls.index("heartbeat.start") < stage.calls.index("auto_start") < stage.calls.index("serve")
    source = Path(interface.__file__).read_text(encoding="utf-8")
    assert source.count(".auto_start(") == 1, "só run_interface chama o início automático"
    for module in (cli, cli_modes, desktop):
        assert "auto_start" not in Path(module.__file__).read_text(encoding="utf-8")


def test_segunda_abertura_nao_monta_nem_inicia_nada(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    owner = InstanceLock(tmp_path / ".storio-archiver.lock")
    assert owner.acquire({"url": "http://127.0.0.1:1/entrar?token=x"})
    opened: list[Any] = []
    try:
        stage = Stage(monkeypatch, tmp_path)
        monkeypatch.setattr(interface, "webview_available", lambda: True)
        monkeypatch.setattr(interface, "open_window", lambda *args, **kwargs: opened.append((args, kwargs)))
        assert stage.run() == interface.EXIT_OK
        assert stage.calls == [], "nem runtime, nem serviços, nem início automático"
        assert stage.emitted == ["O Storio-Archiver já está aberto nesta pasta de dados."]
        args, kwargs = opened[0]
        assert args[0] == "http://127.0.0.1:1/entrar?token=x&segunda=1" and args[2] is interface.always_close
        assert kwargs == {}, "a janela da segunda abertura não leva a confirmação nem a vigia"
        assert stage.run("--server") == interface.EXIT_BUSY and len(opened) == 1
    finally:
        monkeypatch.undo()  # devolve o release de verdade antes de soltar a trava do teste
        owner.release()


def test_segunda_abertura_sem_janela_abre_o_navegador(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    lock = InstanceLock(tmp_path / ".trava")
    assert lock.acquire({"url": "http://127.0.0.1:1/entrar?token=x"})
    other = InstanceLock(tmp_path / ".trava")
    opened: list[str] = []
    emitted: list[str] = []
    monkeypatch.setattr(interface, "webview_available", lambda: False)
    monkeypatch.setattr(interface.webbrowser, "open", opened.append)
    try:
        assert interface.attach_to_running(other, "window", True, emitted.append) == interface.EXIT_OK
        assert opened == []
        assert interface.attach_to_running(other, "window", False, emitted.append) == interface.EXIT_OK
        assert opened == ["http://127.0.0.1:1/entrar?token=x&segunda=1"]
        assert interface.attach_to_running(other, "server", False, emitted.append) == interface.EXIT_BUSY
    finally:
        lock.release()
    assert interface.attach_to_running(other, "window", False, emitted.append) == interface.EXIT_BUSY
    assert len(emitted) == 4


def test_segunda_abertura_leva_a_marca() -> None:
    """A URL da ficha ganha "segunda=1", para a instância viva registrar APP-INSTANCE-BUSY (pendência 8.4)."""
    assert interface.second_opening_url("http://127.0.0.1:1/entrar?token=x") == (
        "http://127.0.0.1:1/entrar?token=x&segunda=1"
    )
    assert interface.second_opening_url("http://127.0.0.1:1/") == "http://127.0.0.1:1/?segunda=1"


@pytest.mark.parametrize("argv", [["--cli"], ["--scan", "Y:\\PASTA"], ["--cli", "--live"]])
def test_modos_de_terminal_nao_montam_servicos_nem_iniciam_sozinhos(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, argv: list[str]
) -> None:
    seen: list[Any] = []

    def forbidden(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("o modo de terminal não pode montar os serviços nem abrir a interface")

    def terminal(args: Any, runtime: Any, write: Any) -> int:
        seen.append((runtime.mode, runtime.services))
        return 0

    monkeypatch.setattr(interface, "build_services", forbidden)
    monkeypatch.setattr(interface, "start_web", forbidden)
    monkeypatch.setattr(interface, "run_interface", forbidden)
    monkeypatch.setattr(cli_modes, "run_terminal_mode", terminal)
    assert cli.main([*argv, "--data-dir", str(tmp_path)]) == 0
    assert seen == [("cli", None)]


def test_cli_entrega_a_interface_com_o_emit_do_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[Any] = []
    monkeypatch.setattr(interface, "run_interface", lambda args, raw, emit: seen.append((raw, emit)) or 7)
    assert cli.main(["--server", "--no-browser"]) == 7
    assert seen == [(["--server", "--no-browser"], cli.emit)]
    assert (cli.APP_TITLE, cli.EXIT_OK, cli.EXIT_ERROR, cli.EXIT_BUSY) == ("Storio-Archiver", 0, 1, 3)
    assert cli.APP_TITLE is interface.APP_TITLE and cli.build_runtime is bootstrap.build_runtime


def test_interface_nao_importa_a_cli_e_nao_escreve_no_terminal() -> None:
    tree = ast.parse(Path(interface.__file__).read_text(encoding="utf-8"))
    imported = [
        *(alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names),
        *(
            f"{node.module}.{alias.name}"
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
            for alias in node.names
        ),
    ]
    assert not [name for name in imported if name.endswith(".cli") or ".cli." in name]
    names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    assert "print" not in names
    assert Path(cli.__file__).read_text(encoding="utf-8").count("\n") <= 320


# ------------------------------------------------------------------------------- falha ao abrir


@pytest.mark.parametrize("step", ["build_services", "run_server:127.0.0.1:8765", "serve"])
def test_falha_ao_abrir_avisa_e_sai_com_1(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, step: str) -> None:
    stage = Stage(monkeypatch, tmp_path)
    stage.fail_at = step
    with capturing_logs() as logs:
        assert stage.run("--server") == interface.EXIT_ERROR == 1
        error = logs.by_code("APP-ERROR")
    assert len(error) == 1 and error[0]["level"] == "ERROR" and error[0]["traceback"] is True
    assert error[0]["dev"] == f"RuntimeError: falhou em {step}"
    assert stage.emitted == [f"Não foi possível abrir o Storio-Archiver: falhou em {step}"]
    assert stage.calls[-3:] == ["lock.release", "shutdown_runtime", "heartbeat.stop"]
    assert ("services.shutdown" in stage.calls) is (step != "build_services")
    assert ("stop:8765" in stage.calls) is (step == "serve")
    assert ("auto_start" in stage.calls) is (step == "serve")


def test_falha_na_escuta_de_rede_derruba_a_local(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    stage = Stage(monkeypatch, tmp_path, tls=object())
    stage.configure(WEB_LAN.format(https="true"))
    stage.fail_at = "run_server:0.0.0.0:8766"
    with capturing_logs():
        assert stage.run("--server") == interface.EXIT_ERROR
    assert "stop:8765" in stage.calls and "set_listeners" not in stage.calls
    assert "write_owner" not in stage.calls and "auto_start" not in stage.calls
    assert stage.calls[-4:] == ["services.shutdown", "lock.release", "shutdown_runtime", "heartbeat.stop"]


def test_encerramento_completa_mesmo_se_os_servicos_falharem(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    stage = Stage(monkeypatch, tmp_path)

    def broken_shutdown(self: Any, timeout: float = 5.0) -> None:
        raise RuntimeError("não encerrou")

    monkeypatch.setattr(FakeServices, "shutdown", broken_shutdown)
    with pytest.raises(RuntimeError, match="não encerrou"):
        stage.run("--server")
    assert stage.calls[-3:] == ["lock.release", "shutdown_runtime", "heartbeat.stop"]


def test_escuta_que_nao_para_nao_impede_o_resto_do_encerramento(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    stage = Stage(monkeypatch, tmp_path, tls=object())
    stage.configure(WEB_LAN.format(https="true"))
    real_stop = FakeHandle.stop

    def stop(self: FakeHandle) -> None:
        real_stop(self)
        if self.port == 8765:
            raise OSError("a escuta local não parou")

    monkeypatch.setattr(FakeHandle, "stop", stop)
    with capturing_logs() as logs:
        assert stage.run("--server") == interface.EXIT_OK, "o código de saída não é trocado pela falha"
    assert stage.calls[-6:] == [
        "stop:8765",
        "stop:8766",
        "services.shutdown",
        "lock.release",
        "shutdown_runtime",
        "heartbeat.stop",
    ]
    assert any(item["level"] == "WARNING" and "OSError" in item["dev"] for item in logs.items)


# ----------------------------------------------------------------------------------- as escutas


def test_escuta_so_local_com_a_rede_desligada(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    stage = Stage(monkeypatch, tmp_path)
    stage.configure("[Web]\nweb_port = 9001\nweb_https = true\n")  # HTTPS sem rede não sobe nada a mais
    assert stage.run("--server") == 0
    assert [(h.host, h.port, h.tls) for h in stage.handles] == [("127.0.0.1", 9001, None)]
    assert stage.services.listeners == [{"scheme": "http", "host": "127.0.0.1", "port": 9001, "lan": False}]


def test_escuta_na_rede_em_http_como_no_m0(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    stage = Stage(monkeypatch, tmp_path, tls=object())
    stage.configure(WEB_LAN.format(https="false"))
    assert stage.run("--server") == 0
    assert [(h.host, h.port, h.tls) for h in stage.handles] == [("0.0.0.0", 8765, None)]
    assert stage.services.listeners == [{"scheme": "http", "host": "0.0.0.0", "port": 8765, "lan": True}]
    assert stage.owner["url"].startswith("http://127.0.0.1:8765/entrar?token=")


def test_rede_com_https_sobe_duas_escutas(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    certificate = object()
    stage = Stage(monkeypatch, tmp_path, tls=certificate)
    stage.configure(WEB_LAN.format(https="true"))
    assert stage.run("--server") == 0
    assert [(h.host, h.port, h.tls) for h in stage.handles] == [
        ("127.0.0.1", 8765, None),
        ("0.0.0.0", 8766, certificate),
    ]
    assert stage.services.listeners == [
        {"scheme": "http", "host": "127.0.0.1", "port": 8765, "lan": False},
        {"scheme": "https", "host": "0.0.0.0", "port": 8766, "lan": True},
    ]
    assert stage.owner["port"] == 8765, "a ficha da instância leva a escuta local"
    assert stage.served[0][0] == stage.handles
    assert (
        stage.calls.index("stop:8765")
        < stage.calls.index("stop:8766")
        < stage.calls.index("services.shutdown")
    )


def test_https_sem_certificado_deixa_a_rede_sem_acesso(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    stage = Stage(monkeypatch, tmp_path, tls=None)
    stage.configure(WEB_LAN.format(https="true"))
    with capturing_logs() as logs:
        assert stage.run("--server") == 0
    assert [(h.host, h.port) for h in stage.handles] == [("127.0.0.1", 8765)], "nunca HTTP na rede por engano"
    assert stage.services.listeners == [{"scheme": "http", "host": "127.0.0.1", "port": 8765, "lan": False}]
    assert any(item["level"] == "ERROR" and "certificado" in item["msg"] for item in logs.items)


def test_porta_da_linha_de_comando_desloca_a_de_https(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    stage = Stage(monkeypatch, tmp_path, tls=object())
    stage.configure(WEB_LAN.format(https="true"))
    assert stage.run("--server", "--port", "9100") == 0
    assert [(h.host, h.port) for h in stage.handles] == [("127.0.0.1", 9100), ("0.0.0.0", 9101)]


def test_porta_ocupada_vira_a_porta_real_nas_escutas(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    stage = Stage(monkeypatch, tmp_path, tls=object())
    stage.configure(WEB_LAN.format(https="true"))
    stage.busy_ports = {8766}
    assert stage.run("--server") == 0
    assert [item["port"] for item in stage.services.listeners] == [8765, 9766]
    assert stage.services.listeners[1] == {"scheme": "https", "host": "0.0.0.0", "port": 9766, "lan": True}


# ----------------------------------------------------------------------------------------- serve


class ServeBench:
    """Bancada de serve: runtime mínimo, escuta falsa e gravadores da janela e do navegador."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, mode: str, webview: bool) -> None:
        """Troca a janela, o navegador e a espera por gravadores."""
        self.calls: list[str] = []
        self.services = FakeServices(self.calls)
        self.runtime: Any = type(
            "R", (), {"mode": mode, "version": "9.9.9", "local_token": "tok", "services": self.services}
        )()
        self.handle = FakeHandle(self.calls, "127.0.0.1", 8765)
        self.windows: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
        self.browser: list[str] = []
        self.waits: list[Any] = []
        self.emitted: list[str] = []
        self.window_error: Exception | None = None
        monkeypatch.setattr(interface, "webview_available", lambda: webview)
        monkeypatch.setattr(interface, "open_window", self.open_window)
        monkeypatch.setattr(interface.webbrowser, "open", self.browser.append)
        monkeypatch.setattr(interface, "wait_for_interrupt", self.wait)

    def open_window(self, *args: Any, **kwargs: Any) -> None:
        """Anota a janela pedida (ou levanta o erro do teste)."""
        if self.window_error is not None:
            raise self.window_error
        self.windows.append((args, kwargs))

    def wait(self, quit: Any = None) -> int:
        """Anota com o que a espera foi chamada."""
        self.waits.append(quit)
        return 0

    def serve(self, no_browser: bool = False) -> int:
        """Chama o serve de verdade."""
        return interface.serve(self.runtime, [self.handle], no_browser, self.emitted.append)


def test_janela_propria_leva_a_confirmacao_e_o_pedido_de_encerramento(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bench = ServeBench(monkeypatch, "window", webview=True)
    assert bench.serve() == interface.EXIT_OK
    args, kwargs = bench.windows[0]
    assert args[:2] == ("http://127.0.0.1:8765/entrar?token=tok", "Storio-Archiver")
    assert isinstance(args[2], desktop.CloseGuard) and args[2]() is True
    assert kwargs == {"quit": bench.services.quit, "confirm_url": "http://127.0.0.1:8765/encerrar"}
    assert bench.browser == [] and bench.waits == [] and bench.emitted == []


def test_sem_janela_abre_o_navegador_e_sai_quando_a_pagina_pede(monkeypatch: pytest.MonkeyPatch) -> None:
    bench = ServeBench(monkeypatch, "window", webview=False)
    assert bench.serve() == interface.EXIT_OK
    assert bench.browser == ["http://127.0.0.1:8765/entrar?token=tok"]
    assert bench.waits == [bench.services.quit], "POST /encerrar encerra o app aberto no navegador"
    assert bench.emitted == [
        "Storio-Archiver 9.9.9 em http://127.0.0.1:8765 (Ctrl+C para encerrar)",
        "Para entrar neste computador: http://127.0.0.1:8765/entrar?token=tok",
    ]
    quiet = ServeBench(monkeypatch, "window", webview=False)
    assert quiet.serve(no_browser=True) == interface.EXIT_OK and quiet.browser == []


def test_janela_que_nao_abre_cai_no_navegador(monkeypatch: pytest.MonkeyPatch) -> None:
    bench = ServeBench(monkeypatch, "window", webview=True)
    bench.window_error = RuntimeError("sem interface gráfica")
    with capturing_logs() as logs:
        assert bench.serve() == interface.EXIT_OK
    assert bench.browser == ["http://127.0.0.1:8765/entrar?token=tok"] and bench.waits == [
        bench.services.quit
    ]
    assert any("A janela própria não abriu" in item["msg"] for item in logs.items)


def test_servidor_so_sai_no_ctrl_c(monkeypatch: pytest.MonkeyPatch) -> None:
    bench = ServeBench(monkeypatch, "server", webview=True)
    assert bench.serve() == interface.EXIT_OK
    assert bench.windows == [] and bench.browser == []
    assert bench.waits == [None], "no --server o pedido da página não encerra nada"
    assert len(bench.emitted) == 2


def test_espera_sai_quando_o_encerramento_e_pedido() -> None:
    quit_token = StopToken()
    result: list[int] = []
    thread = threading.Thread(target=lambda: result.append(interface.wait_for_interrupt(quit_token)))
    thread.start()  # fora da thread principal o sinal não é instalado: a espera segue só pelo pedido
    time.sleep(0.1)
    assert thread.is_alive(), "sem pedido, a espera continua"
    quit_token.request("encerrar pela tela")
    thread.join(5)
    assert not thread.is_alive() and result == [interface.EXIT_OK]


def test_espera_sai_no_sinal(monkeypatch: pytest.MonkeyPatch) -> None:
    installed: list[Any] = []

    def install(signum: int, handler: Any) -> None:
        installed.append(signum)
        handler(signum, None)  # o Ctrl+C chega na hora

    monkeypatch.setattr(interface.signal, "signal", install)
    assert interface.wait_for_interrupt() == interface.EXIT_OK
    assert installed == [interface.signal.SIGINT, interface.signal.SIGTERM]
    assert interface.always_close() is True


def test_endereco_local_leva_o_token_da_abertura() -> None:
    runtime: Any = type("R", (), {"local_token": "abc"})()
    handle = FakeHandle([], "0.0.0.0", 9000)
    assert interface.local_url(runtime, handle) == "http://127.0.0.1:9000/entrar?token=abc"
    assert interface.listener_info("http", handle) == {
        "scheme": "http",
        "host": "0.0.0.0",
        "port": 9000,
        "lan": True,
    }
    assert json.dumps(interface.listener_info("https", handle))


def test_segunda_abertura_com_janela_quebrada_abre_o_navegador(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Se a janela falhar na segunda abertura (ex.: .NET bloqueado), o app abre o navegador e não trava."""
    lock = InstanceLock(tmp_path / ".trava")
    assert lock.acquire({"url": "http://127.0.0.1:1/entrar?token=x"})
    other = InstanceLock(tmp_path / ".trava")
    opened: list[str] = []

    def quebra(*_args: Any, **_kwargs: Any) -> None:
        """Imita o pythonnet que não carrega."""
        raise RuntimeError("Failed to resolve Python.Runtime.Loader.Initialize")

    monkeypatch.setattr(interface, "webview_available", lambda: True)
    monkeypatch.setattr(interface, "open_window", quebra)
    monkeypatch.setattr(interface.webbrowser, "open", opened.append)
    try:
        assert interface.attach_to_running(other, "window", False, lambda _m: None) == interface.EXIT_OK
        assert opened == ["http://127.0.0.1:1/entrar?token=x&segunda=1"]
    finally:
        lock.release()

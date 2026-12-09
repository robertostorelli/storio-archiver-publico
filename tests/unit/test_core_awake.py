"""Computador acordado: Windows e Mac por dublê, escolha por sistema e guarda que nunca levanta."""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

import pytest

from storio_archiver.core import awake
from storio_archiver.core.awake import (
    ES_CONTINUOUS,
    ES_SYSTEM_REQUIRED,
    AwakeGuard,
    MacBackend,
    NullBackend,
    WindowsBackend,
    default_backend,
)


class FakeKernel:
    """Dublê do kernel32: anota cada estado pedido e devolve o resultado combinado."""

    def __init__(self, result: int = 1) -> None:
        """Guarda o que SetThreadExecutionState devolve."""
        self.result = result
        self.calls: list[int] = []

    def SetThreadExecutionState(self, state: int) -> int:  # noqa: N802 - nome da API do Windows
        """Anota o estado pedido."""
        self.calls.append(state)
        return self.result


class FakeProcess:
    """Dublê do processo caffeinate."""

    def __init__(self) -> None:
        """Nasce vivo."""
        self.terminated = 0
        self.waited: list[float] = []
        self.alive = True

    def poll(self) -> int | None:
        """None enquanto o processo vive."""
        return None if self.alive else 0

    def terminate(self) -> None:
        """Encerra o processo."""
        self.terminated += 1
        self.alive = False

    def wait(self, timeout: float = 0.0) -> int:
        """Anota a espera pedida."""
        self.waited.append(timeout)
        return 0


class FakePopen:
    """Dublê do subprocess.Popen: anota os comandos e devolve processos falsos."""

    def __init__(self, error: Exception | None = None) -> None:
        """Guarda o erro a levantar, se houver."""
        self.error = error
        self.calls: list[tuple[list[str], dict[str, Any]]] = []
        self.processes: list[FakeProcess] = []

    def __call__(self, command: list[str], **options: Any) -> FakeProcess:
        """Anota o comando e cria o processo falso (ou levanta)."""
        self.calls.append((command, options))
        if self.error is not None:
            raise self.error
        self.processes.append(FakeProcess())
        return self.processes[-1]


class Backend:
    """Dublê de AwakeBackend que anota as chamadas e pode falhar em cada uma."""

    def __init__(self, result: bool = True, start_error: bool = False, stop_error: bool = False) -> None:
        """Guarda o que start devolve e se cada chamada levanta."""
        self.result, self.start_error, self.stop_error = result, start_error, stop_error
        self.calls: list[tuple[str, str, int]] = []

    def start(self, reason: str) -> bool:
        """Anota o pedido (com a thread) e devolve ou levanta."""
        self.calls.append(("start", reason, threading.get_ident()))
        if self.start_error:
            raise OSError("sem permissão")
        return self.result

    def stop(self) -> None:
        """Anota a devolução (com a thread) e, se pedido, levanta."""
        self.calls.append(("stop", "", threading.get_ident()))
        if self.stop_error:
            raise RuntimeError("falhou ao soltar")


def test_windows_pede_e_devolve_o_estado_da_thread() -> None:
    kernel = FakeKernel()
    backend = WindowsBackend(kernel32=kernel)
    assert backend.start("gravação em andamento") is True
    assert kernel.calls == [ES_CONTINUOUS | ES_SYSTEM_REQUIRED] == [0x80000001]
    backend.stop()
    assert kernel.calls == [0x80000001, ES_CONTINUOUS]


def test_windows_que_recusa_devolve_falso() -> None:
    backend = WindowsBackend(kernel32=FakeKernel(result=0))
    assert backend.start("x") is False


def test_windows_sem_start_nao_toca_no_sistema() -> None:
    backend = WindowsBackend()
    backend.stop()  # sem kernel32 e sem start: não importa ctypes.windll nem levanta
    assert backend._kernel32 is None


def test_mac_sobe_o_caffeinate_ligado_ao_pid_e_encerra() -> None:
    popen = FakePopen()
    backend = MacBackend(popen=popen, pid=4321)
    assert backend.start("gravação em andamento") is True
    command, options = popen.calls[0]
    assert command == ["/usr/bin/caffeinate", "-i", "-w", "4321"]
    assert options["stdin"] == subprocess.DEVNULL and options["stdout"] == subprocess.DEVNULL
    assert backend.start("de novo") is True and len(popen.calls) == 1  # o processo vivo é reaproveitado
    backend.stop()
    assert popen.processes[0].terminated == 1 and popen.processes[0].waited
    backend.stop()  # segunda vez: nada a encerrar
    assert popen.processes[0].terminated == 1


def test_mac_usa_o_pid_do_app_e_recria_processo_morto(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(awake.os, "getpid", lambda: 777)
    popen = FakePopen()
    backend = MacBackend(popen=popen)
    backend.start("a")
    assert popen.calls[0][0][-1] == "777"
    popen.processes[0].alive = False  # o caffeinate morreu sozinho
    backend.start("b")
    assert len(popen.calls) == 2


def test_backend_padrao_por_sistema() -> None:
    assert isinstance(default_backend("win32"), WindowsBackend)
    assert isinstance(default_backend("darwin"), MacBackend)
    assert isinstance(default_backend("linux"), NullBackend)
    assert isinstance(default_backend("freebsd14"), NullBackend)
    assert type(default_backend()) is type(default_backend(sys.platform))


def test_backend_nulo_nao_faz_nada() -> None:
    backend = NullBackend()
    assert backend.start("x") is False and backend.stop() is None
    guard = AwakeGuard(backend)
    assert guard.acquire("x") is False and guard.active is False
    guard.release()


def test_guarda_pede_e_devolve_aos_pares() -> None:
    backend = Backend()
    guard = AwakeGuard(backend)
    assert guard.active is False
    guard.release()  # sem acquire antes: não faz nada
    assert backend.calls == []
    assert guard.acquire("gravação em andamento") is True and guard.active is True
    assert guard.acquire("de novo") is True  # já ativo: não pede duas vezes
    guard.release()
    guard.release()
    assert [call[0] for call in backend.calls] == ["start", "stop"] and guard.active is False
    assert backend.calls[0][1] == "gravação em andamento"


def test_guarda_nunca_levanta() -> None:
    guard = AwakeGuard(Backend(start_error=True))
    assert guard.acquire("x") is False and guard.active is False
    guard.release()
    stubborn = Backend(stop_error=True)
    guard = AwakeGuard(stubborn)
    assert guard.acquire("x") is True
    guard.release()  # o erro do stop não sobe
    assert guard.active is False and [call[0] for call in stubborn.calls] == ["start", "stop"]
    refused = AwakeGuard(Backend(result=False))
    assert refused.acquire("x") is False and refused.active is False


def test_guarda_com_mac_que_nao_acha_o_caffeinate() -> None:
    guard = AwakeGuard(MacBackend(popen=FakePopen(error=FileNotFoundError("caffeinate")), pid=1))
    assert guard.acquire("x") is False
    guard.release()


def test_pedir_e_devolver_na_mesma_thread() -> None:
    backend = Backend()
    guard = AwakeGuard(backend)
    worker = threading.Thread(target=lambda: (guard.acquire("fluxo"), guard.release()))
    worker.start()
    worker.join(5)
    assert len(backend.calls) == 2 and backend.calls[0][2] == backend.calls[1][2] != threading.get_ident()


def test_importar_nao_toca_no_sistema() -> None:
    probe = (
        "import sys, subprocess\n"
        "seen = []\n"
        "sys.addaudithook(lambda event, args: seen.append(event) if event == 'subprocess.Popen' else None)\n"
        "import storio_archiver.core.awake as awake\n"
        "guard = awake.AwakeGuard()\n"
        "assert not seen and not hasattr(awake, 'ctypes'), (seen, hasattr(awake, 'ctypes'))\n"
    )
    source = str(Path(awake.__file__).resolve().parents[2])
    env = {**os.environ, "PYTHONPATH": source}
    done = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, timeout=60, env=env)
    assert done.returncode == 0, done.stderr


class StuckProcess(FakeProcess):
    """Processo que não sai com terminate: a espera estoura o prazo."""

    def __init__(self) -> None:
        """Nasce vivo e sem ter sido morto."""
        super().__init__()
        self.killed = 0

    def wait(self, timeout: float = 0.0) -> int:
        """Anota a espera e estoura o prazo enquanto não for morto."""
        self.waited.append(timeout)
        if not self.killed:
            raise subprocess.TimeoutExpired(awake.CAFFEINATE, timeout)
        return 0

    def kill(self) -> None:
        """Mata o processo."""
        self.killed += 1


def test_mac_mata_o_caffeinate_que_nao_sai() -> None:
    stuck = StuckProcess()
    backend = MacBackend(popen=lambda command, **options: stuck, pid=1)
    guard = AwakeGuard(backend)
    assert guard.acquire("gravação") is True
    guard.release()  # não levanta, mesmo com a espera estourando
    assert (stuck.terminated, stuck.killed, guard.active) == (1, 1, False)

"""Computador acordado durante a gravação: impede a suspensão do sistema (a tela pode apagar)."""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from collections.abc import Callable
from typing import Any, Protocol

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
CAFFEINATE = "/usr/bin/caffeinate"
STOP_WAIT_SECONDS = 2.0


class AwakeBackend(Protocol):
    """O jeito de cada sistema de impedir a suspensão."""

    def start(self, reason: str) -> bool:
        """Impede a suspensão; devolve True se conseguiu."""
        ...

    def stop(self) -> None:
        """Volta a permitir a suspensão."""
        ...


class NullBackend:
    """Linux e qualquer sistema sem suporte: não faz nada."""

    def start(self, reason: str) -> bool:
        """Não impede nada e diz que não conseguiu."""
        return False

    def stop(self) -> None:
        """Não há o que desfazer."""
        return None


class WindowsBackend:
    """Windows: SetThreadExecutionState, que vale para a thread que chamou."""

    def __init__(self, kernel32: Any = None) -> None:
        """Guarda a biblioteca (None = ctypes.windll.kernel32, pego só em start())."""
        self._kernel32 = kernel32

    def start(self, reason: str) -> bool:
        """Pede ao sistema que não suspenda enquanto esta thread estiver trabalhando."""
        if self._kernel32 is None:
            import ctypes

            self._kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        return bool(self._kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED))

    def stop(self) -> None:
        """Devolve o estado normal da thread (a suspensão volta a ser permitida)."""
        if self._kernel32 is not None:
            self._kernel32.SetThreadExecutionState(ES_CONTINUOUS)


class MacBackend:
    """Mac: um processo caffeinate que morre junto com o app (-w <pid>)."""

    def __init__(self, popen: Callable[..., Any] = subprocess.Popen, pid: int | None = None) -> None:
        """Guarda como criar o processo e o pid a vigiar (None = o deste processo, lido em start())."""
        self._popen = popen
        self._pid = pid
        self._process: Any = None

    def start(self, reason: str) -> bool:
        """Sobe o caffeinate ligado ao pid do app; se já houver um vivo, reaproveita."""
        if self._process is not None and self._process.poll() is None:
            return True
        pid = self._pid if self._pid is not None else os.getpid()
        self._process = self._popen(
            [CAFFEINATE, "-i", "-w", str(pid)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return True

    def stop(self) -> None:
        """Encerra o caffeinate, se ele foi criado."""
        process, self._process = self._process, None
        if process is None:
            return
        process.terminate()
        wait = getattr(process, "wait", None)
        if not callable(wait):
            return
        try:
            wait(timeout=STOP_WAIT_SECONDS)
        except subprocess.TimeoutExpired:
            process.kill()  # não sobra caffeinate segurando a máquina acordada


def default_backend(platform: str = sys.platform) -> AwakeBackend:
    """Escolhe o jeito do sistema: Windows, Mac ou nenhum (não toca no sistema ao escolher)."""
    if platform == "win32":
        return WindowsBackend()
    if platform == "darwin":
        return MacBackend()
    return NullBackend()


class AwakeGuard:
    """Pede e devolve o "não suspender" aos pares; nunca levanta."""

    def __init__(self, backend: AwakeBackend | None = None) -> None:
        """Guarda o jeito do sistema (None = default_backend())."""
        self._backend: AwakeBackend = backend if backend is not None else default_backend()
        self._lock = threading.Lock()
        self._active = False

    def acquire(self, reason: str) -> bool:
        """Impede a suspensão; falha (ou sistema sem suporte) devolve False."""
        with self._lock:
            if self._active:
                return True
            try:
                self._active = bool(self._backend.start(reason))
            except Exception:
                self._active = False
            return self._active

    def release(self) -> None:
        """Volta a permitir a suspensão; sem acquire antes, não faz nada."""
        with self._lock:
            if not self._active:
                return
            self._active = False
            try:
                self._backend.stop()
            except Exception:
                return

    @property
    def active(self) -> bool:
        """Diz se a suspensão está impedida agora."""
        with self._lock:
            return self._active

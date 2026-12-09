"""Instância única por pasta de dados: trava de arquivo do sistema e ficha de quem está aberto."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import IO, Any


def lock_handle(handle: IO[str]) -> bool:
    """Tenta travar o arquivo sem esperar; devolve False se outro processo já tem a trava."""
    try:
        if sys.platform == "win32":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


class InstanceLock:
    """Garante um só Storio-Archiver por pasta de dados e guarda como chegar nele."""

    def __init__(self, lock_file: Path) -> None:
        """Guarda os caminhos da trava e da ficha; não toca no disco."""
        self._lock_file = lock_file
        self._info_file = lock_file.with_name(lock_file.name + ".json")
        self._handle: IO[str] | None = None

    def acquire(self, info: dict[str, Any] | None = None) -> bool:
        """Pega a trava; devolve False se outra instância viva já a tem."""
        handle = open(self._lock_file, "a+", encoding="utf-8")  # noqa: SIM115 - fica aberto até release
        if not lock_handle(handle):
            handle.close()
            return False
        self._handle = handle
        if info is not None:
            self.write_owner(info)
        return True

    def write_owner(self, info: dict[str, Any]) -> None:
        """Grava a ficha da instância (PID, porta, endereço) com acesso só do usuário."""
        payload = json.dumps({"pid": os.getpid(), **info})
        temporary = self._info_file.with_name(self._info_file.name + ".tmp")
        with open(
            os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8"
        ) as out:
            out.write(payload)
        os.replace(temporary, self._info_file)

    def read_owner(self) -> dict[str, Any] | None:
        """Lê a ficha da instância que tem a trava; None se não houver ou estiver ilegível."""
        try:
            data = json.loads(self._info_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) else None

    def release(self) -> None:
        """Solta a trava e apaga a ficha (só se esta instância for a dona)."""
        if self._handle is None:
            return
        self._handle.close()
        self._handle = None
        for leftover in (self._info_file, self._lock_file):
            try:
                leftover.unlink()
            except OSError:
                pass

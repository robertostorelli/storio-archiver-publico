"""Diagnóstico de quedas: falha nativa, exceção sem tratamento, sessão que não fechou e sinal de vida."""

from __future__ import annotations

import ctypes
import faulthandler
import json
import logging
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any, TextIO

from storio_archiver.core.stop import StopToken
from storio_archiver.logs.api import get_logger

CRASH_FILE = "falhas.log"  # o faulthandler grava aqui a pilha de todas as threads numa queda nativa
MARKER_FILE = "sessao-aberta.json"  # existe enquanto o app está aberto; sobra se ele não fechar direito
JSONL_FILE = "storio-archiver.jsonl"
ALIVE_SECONDS = 300.0
CRASH_TAIL_CHARS = 6000
LAST_LINE_BYTES = 4096
THREAD_NAME = "storio-diagnostico"
LOG_AREA = "app"


class MemoryCounters(ctypes.Structure):
    """PROCESS_MEMORY_COUNTERS do Windows (DWORD é c_ulong lá)."""

    _fields_ = [
        ("cb", ctypes.c_ulong),
        ("PageFaultCount", ctypes.c_ulong),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


class Diagnostics:
    """Liga a captura de quedas ao abrir e desliga ao fechar; avisa se a sessão anterior caiu."""

    def __init__(self, logs_dir: Path, version: str, mode: str) -> None:
        """Guarda onde gravar; não liga nada ainda."""
        self._logs_dir = logs_dir
        self._version = version
        self._mode = mode
        self._crash_file: TextIO | None = None
        self._stop = StopToken()
        self._thread: threading.Thread | None = None
        self._started = time.monotonic()

    def start(self) -> None:
        """Conta o que sobrou da sessão anterior, marca esta como aberta e liga as capturas."""
        self._logs_dir.mkdir(parents=True, exist_ok=True)
        report_previous_session(self._logs_dir)
        write_marker(self._logs_dir, self._version, self._mode)
        self._crash_file = open(self._logs_dir / CRASH_FILE, "a", encoding="utf-8")  # noqa: SIM115
        faulthandler.enable(self._crash_file, all_threads=True)
        sys.excepthook = log_uncaught
        threading.excepthook = log_thread_uncaught
        self._thread = threading.Thread(target=self._alive_loop, name=THREAD_NAME, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Encerramento normal: para o sinal de vida, desliga a captura e apaga a marca de sessão aberta."""
        self._stop.request("encerrando")
        if self._thread is not None:
            self._thread.join(2.0)
        if faulthandler.is_enabled():
            faulthandler.disable()
        if self._crash_file is not None:
            self._crash_file.close()
            self._crash_file = None
        sys.excepthook = sys.__excepthook__
        threading.excepthook = threading.__excepthook__
        (self._logs_dir / MARKER_FILE).unlink(missing_ok=True)

    def _alive_loop(self) -> None:
        """A cada 5 minutos registra que o app segue vivo (assim se sabe quando ele parou)."""
        while not self._stop.wait(ALIVE_SECONDS):
            log_alive(time.monotonic() - self._started)


def write_marker(logs_dir: Path, version: str, mode: str) -> None:
    """Grava a marca de sessão aberta com pid, hora de início e o tamanho atual do falhas.log."""
    crash = logs_dir / CRASH_FILE
    data = {
        "pid": os.getpid(),
        "inicio": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "versao": version,
        "modo": mode,
        "falhas_offset": crash.stat().st_size if crash.exists() else 0,
    }
    (logs_dir / MARKER_FILE).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def report_previous_session(logs_dir: Path) -> bool:
    """Se a marca da sessão anterior sobrou, registra que ela não fechou direito; True nesse caso."""
    marker = read_json(logs_dir / MARKER_FILE)
    if marker is None:
        return False
    last = last_record_time(logs_dir / JSONL_FILE)
    crash_text = crash_since(logs_dir / CRASH_FILE, int(marker.get("falhas_offset") or 0))
    dev = (
        f"inicio={marker.get('inicio')}, pid={marker.get('pid')}, versao={marker.get('versao')}, "
        f"modo={marker.get('modo')}, ultimo_registro={last}, falha_nativa={'sim' if crash_text else 'não'}"
    )
    log = get_logger(LOG_AREA)
    log.warning("A sessão anterior não terminou normalmente.", dev, code="APP-PREV-UNCLEAN")
    if crash_text:
        log.error("Falha nativa registrada na sessão anterior.", crash_text, code="APP-PREV-CRASH")
    return True


def read_json(path: Path) -> dict[str, Any] | None:
    """Lê um JSON pequeno; None se não existir ou estiver ilegível."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def last_record_time(jsonl: Path) -> str:
    """Hora do último registro do JSONL (lê só o fim do arquivo); "?" se não der."""
    try:
        with jsonl.open("rb") as handle:
            handle.seek(max(0, jsonl.stat().st_size - LAST_LINE_BYTES))
            tail = handle.read().decode("utf-8", errors="replace").strip().splitlines()
        return str(json.loads(tail[-1]).get("ts", "?")) if tail else "?"
    except (OSError, ValueError, IndexError, AttributeError):
        return "?"


def crash_since(crash: Path, offset: int) -> str:
    """O que o faulthandler gravou depois do offset (o fim, se for longo); vazio se nada."""
    try:
        with crash.open("rb") as handle:
            handle.seek(offset)
            text = handle.read().decode("utf-8", errors="replace").strip()
    except OSError:
        return ""
    return text[-CRASH_TAIL_CHARS:]


def log_uncaught(kind: type[BaseException], value: BaseException, traceback: Any) -> None:
    """Exceção que escapou da thread principal: vai para o log com a pilha antes de o app cair."""
    msg, dev = "Exceção sem tratamento na thread principal.", f"{kind.__name__}: {value}"
    get_logger(LOG_AREA).emit(
        logging.CRITICAL, msg, dev, "APP-UNCAUGHT", {}, exc_info=(kind, value, traceback)
    )


def log_thread_uncaught(args: threading.ExceptHookArgs) -> None:
    """Exceção que escapou de uma thread: vai para o log com o nome da thread e a pilha."""
    name = args.thread.name if args.thread is not None else "?"
    kind = args.exc_type
    msg, dev = "Exceção sem tratamento numa thread.", f"thread={name}, {kind.__name__}: {args.exc_value}"
    exc_info = (kind, args.exc_value, args.exc_traceback)
    get_logger(LOG_AREA).emit(logging.CRITICAL, msg, dev, "APP-UNCAUGHT", {}, exc_info=exc_info)


def log_alive(uptime: float) -> None:
    """Registra o sinal de vida: tempo aberto, threads vivas e memória do processo."""
    names = sorted(thread.name for thread in threading.enumerate())
    dev = f"aberto_ha={int(uptime)}s, threads={len(names)} {names}, memoria_mb={memory_mb()}"
    get_logger(LOG_AREA).debug("App ativo.", dev, code="APP-ALIVE")


def memory_mb() -> str:
    """Memória em uso pelo processo, em MB ("?" se o sistema não disser)."""
    try:
        if sys.platform == "win32":
            return windows_memory_mb()
        import resource

        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return f"{peak / (1024 * 1024 if sys.platform == 'darwin' else 1024):.0f} (pico)"
    except Exception:
        return "?"


def windows_memory_mb() -> str:
    """Memória em uso no Windows (WorkingSetSize), com os tipos de 64 bits declarados para a API."""
    from ctypes import wintypes

    counters = MemoryCounters()
    counters.cb = ctypes.sizeof(MemoryCounters)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    reader = kernel32.K32GetProcessMemoryInfo
    reader.argtypes = [wintypes.HANDLE, ctypes.POINTER(MemoryCounters), wintypes.DWORD]
    reader.restype = wintypes.BOOL
    if not reader(kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
        return "?"
    return f"{counters.WorkingSetSize / (1024 * 1024):.0f}"

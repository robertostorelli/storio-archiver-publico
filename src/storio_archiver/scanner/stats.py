"""Medição rápida de pastas: arquivos e bytes com os.scandir em pilha, até 4 níveis (scanner.py:386).

Preservado do legado: profundidade máxima 4, nomes ignorados e ocultos fora da conta, symlinks nunca
seguidos nem contados. O tamanho local é, por isso, uma estimativa por baixo (pendência do dono).
"""

from __future__ import annotations

import functools
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from time import perf_counter
from typing import Any

from storio_archiver.core.formatting import BYTES_PER_GB
from storio_archiver.logs.context import current_context, log_context
from storio_archiver.scanner.deps import ScanDeps
from storio_archiver.scanner.journal import ScanLog

DEFAULT_MAX_DEPTH = 4
MAX_WORKERS = 8
IGNORED_NAMES = frozenset({".git", ".ds_store", ".trash", "render files", "cache", "peak files", ".tmp"})
HIDDEN_PREFIX = "."
EMPTY_STATS: tuple[int, int, float] = (0, 0, 0.0)

Stats = tuple[int, int, float]


@dataclass
class _Totals:
    """Acumula a contagem durante a medição (o que já foi somado vale mesmo se a medição parar no meio)."""

    files: int = 0
    size: int = 0
    dirs: int = 0
    skipped: int = 0


def _count_entry(
    entry: Any, depth: int, max_depth: int, pending: list[tuple[str, int]], totals: _Totals
) -> None:
    """Conta um arquivo ou empilha uma subpasta; ignorados, ocultos e symlinks ficam de fora."""
    name_lower = entry.name.lower()
    if name_lower in IGNORED_NAMES or name_lower.startswith(HIDDEN_PREFIX):
        totals.skipped += 1
        return
    if entry.is_dir(follow_symlinks=False):
        if depth < max_depth:
            pending.append((entry.path, depth + 1))
    elif entry.is_file(follow_symlinks=False):
        totals.size += entry.stat(follow_symlinks=False).st_size
        totals.files += 1


def _scan_dir(
    current: str,
    depth: int,
    max_depth: int,
    pending: list[tuple[str, int]],
    totals: _Totals,
    scandir: Callable[[str], Any],
) -> None:
    """Lê uma pasta da pilha; erro de sistema em uma entrada ou na pasta é ignorado, como no legado."""
    try:
        with scandir(current) as entries:
            totals.dirs += 1
            for entry in entries:
                try:
                    _count_entry(entry, depth, max_depth, pending, totals)
                except (OSError, PermissionError):
                    pass
    except (OSError, PermissionError):
        pass


def get_quick_folder_stats(
    local_path_str: str, max_depth: int = DEFAULT_MAX_DEPTH, *, deps: ScanDeps, log: ScanLog
) -> Stats:
    """Devolve (arquivos, bytes, GB com 2 casas) da pasta; (0, 0, 0.0) quando ela não existe no disco."""
    local = deps.local(local_path_str)
    if not deps.isdir(local):
        dev = f"path='{local_path_str}', local='{local}'"
        log.extra("trace", "Pasta não existe no disco; tamanho zero.", dev, code="SCAN-STATS-MISSING")
        return EMPTY_STATS
    totals = _Totals()
    started = perf_counter()
    try:
        pending = [(local, 0)]
        while pending:
            current, depth = pending.pop()
            _scan_dir(current, depth, max_depth, pending, totals, deps.scandir)
    except Exception as e:
        msg = f"Erro ao calcular estatísticas rápidas de '{local_path_str}'"
        log.inherited("debug", msg, f"exception={str(e)}", code="SCAN-STATS-FAIL")
    size_gb = round(totals.size / BYTES_PER_GB, 2)
    duration_ms = round((perf_counter() - started) * 1000, 3)
    dev = (
        f"path='{local_path_str}', local='{local}', arquivos={totals.files}, bytes={totals.size}, "
        f"pastas_lidas={totals.dirs}, entradas_ignoradas={totals.skipped}, profundidade_maxima={max_depth}"
    )
    log.extra("trace", "Pasta medida no disco.", dev, code="SCAN-STATS-ITEM", duration_ms=duration_ms)
    return totals.files, totals.size, size_gb


def _fetch_in_context(
    fetch: Callable[[str], tuple[str, Stats]], context: Mapping[str, Any], path: str
) -> tuple[str, Stats]:
    """Mede uma pasta com o contexto de log de quem pediu a varredura (thread do pool nasce sem ele)."""
    with log_context(**context):
        return fetch(path)


def collect_stats(
    paths: Iterable[str],
    fetch: Callable[[str], tuple[str, Stats]],
    measure: Callable[[str], Stats],
    executor_factory: Callable[..., Any],
    log: ScanLog,
) -> dict[str, Stats]:
    """Mede as pastas em 8 threads; se o pool falhar, mede tudo de novo em sequência (scanner.py:516-522)."""
    path_list = list(paths)
    stats_map: dict[str, Stats] = {}
    in_context = functools.partial(_fetch_in_context, fetch, current_context())
    try:
        with executor_factory(max_workers=MAX_WORKERS) as executor:
            stats_map = dict(executor.map(in_context, path_list))
    except Exception as exc:
        dev = f"erro={type(exc).__name__}: {exc}, pastas={len(path_list)}"
        msg = "O pool de threads falhou; medindo as pastas em sequência."
        log.extra("debug", msg, dev, code="SCAN-STATS-POOL-FALLBACK")
        for path in path_list:
            stats_map[path] = measure(path)
    return stats_map

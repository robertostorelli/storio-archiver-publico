"""Leitura local da pasta a gravar: tamanho e quantidade de arquivos (get_local_folder_info do legado)."""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from storio_archiver.archive.flowlog import FLOW_AREA, inherited
from storio_archiver.core.clock import Clock
from storio_archiver.core.winpath import to_local
from storio_archiver.logs.api import AppLogger, get_logger

MOCK_SIZE_BYTES = 250 * 1024 * 1024 * 1024  # 250 GB simulados quando a pasta não existe em dry-run
MOCK_FILE_COUNT = 1500
PROGRESS_INTERVAL_SECONDS = 1
GIB = 1024**3
CODE_MAPPED = "FLOW-SCAN-MAPPED"
CODE_MISSING = "FLOW-SCAN-MISSING"
CODE_MOCK = "FLOW-SCAN-MOCK"
CODE_OK = "FLOW-SCAN-OK"
CODE_START = "FLOW-SCAN-START"
CODE_STAT_FAIL = "FLOW-SCAN-STAT-FAIL"
CODE_SUMMARY = "FLOW-SCAN-SUMMARY"
CODE_TICK = "FLOW-SCAN-TICK"

ScanCallback = Callable[[int, int], None]


@dataclass
class ScanTotals:
    """Somas da leitura em andamento e a hora do último aviso de progresso."""

    total_size: int = 0
    file_count: int = 0
    last_update: float = 0
    skipped: int = 0
    ticks: int = 0


def local_folder(path_str: str, path_map: Mapping[str, str] | None = None) -> Path:
    """Devolve a pasta no disco desta máquina: no Windows é o próprio caminho; fora dele vale o path_map."""
    return Path(to_local(path_str, path_map))


def get_local_folder_info(
    path_str: str,
    dry_run: bool,
    scan_callback: ScanCallback | None = None,
    *,
    clock: Clock,
    path_map: Mapping[str, str] | None = None,
) -> tuple[bool, int, int, str]:
    """Confere a pasta local e soma tamanho e arquivos; devolve (ok, bytes, arquivos, erro)."""
    logger = get_logger(FLOW_AREA)
    folder_path = local_folder(path_str, path_map)
    if str(folder_path) != str(Path(path_str)):
        dev = f"original='{path_str}', local='{folder_path}'"
        logger.debug("Caminho ajustado para o disco desta máquina.", dev, code=CODE_MAPPED)
    if not folder_path.exists() or not folder_path.is_dir():
        return _missing_folder(logger, path_str, folder_path, dry_run, scan_callback)
    return _walk_folder(logger, path_str, folder_path, scan_callback, clock)


def _missing_folder(
    logger: AppLogger, path_str: str, folder_path: Path, dry_run: bool, scan_callback: ScanCallback | None
) -> tuple[bool, int, int, str]:
    """Trata a pasta ausente (main.py:31-45): simula 250 GB em dry-run; fora dele, devolve o erro."""
    if dry_run:
        mock_size, mock_files = MOCK_SIZE_BYTES, MOCK_FILE_COUNT
        msg_simple = (
            f"Caminho '{path_str}' não existe fisicamente. Simulando pasta com {mock_files} arquivos "
            f"({mock_size / GIB:.1f} GB)."
        )
        msg_dev = f"dry_run=True, path='{path_str}', mock_files={mock_files}, mock_bytes={mock_size}"
        inherited(logger, "info", msg_simple, msg_dev, code=CODE_MOCK)
        if scan_callback:
            scan_callback(mock_files, mock_size)
        return True, mock_size, mock_files, ""
    msg_err_simple = f"Caminho local '{path_str}' não existe ou não é um diretório."
    is_dir = folder_path.is_dir() if folder_path.exists() else False
    msg_err_dev = f"path='{path_str}', exists={folder_path.exists()}, is_dir={is_dir}"
    inherited(logger, "error", msg_err_simple, msg_err_dev, code=CODE_MISSING)
    return False, 0, 0, msg_err_simple


def _walk_folder(
    logger: AppLogger, path_str: str, folder_path: Path, scan_callback: ScanCallback | None, clock: Clock
) -> tuple[bool, int, int, str]:
    """Percorre a pasta com os.walk (main.py:47-76), avisando o progresso a cada segundo do relógio."""
    totals = ScanTotals()
    msg = f"Escaneando pasta e calculando tamanho local: {path_str}"
    inherited(logger, "info", msg, f"resolved_path='{folder_path.resolve()}'", code=CODE_START)
    for root, _, files in os.walk(folder_path):
        for file in files:
            _add_file(logger, Path(root) / file, totals)
            agora = clock.time()
            if agora - totals.last_update >= PROGRESS_INTERVAL_SECONDS:
                _progress(logger, totals, scan_callback)
                totals.last_update = agora
    if scan_callback:
        scan_callback(totals.file_count, totals.total_size)
    dev = f"arquivos={totals.file_count}, ignorados={totals.skipped}, avisos_de_progresso={totals.ticks}"
    logger.debug("Resumo da leitura local.", dev, code=CODE_SUMMARY, files=totals.file_count)
    msg = (
        f"Varredura local concluída. Total: {totals.file_count} arquivos ({totals.total_size / GIB:.2f} GB)."
    )
    inherited(logger, "success", msg, f"path='{path_str}', total_bytes={totals.total_size}", code=CODE_OK)
    return True, totals.total_size, totals.file_count, ""


def _add_file(logger: AppLogger, f_path: Path, totals: ScanTotals) -> None:
    """Soma um arquivo que existe e não é atalho (symlink); erro de leitura vira só um registro DEBUG."""
    try:
        if f_path.exists() and not f_path.is_symlink():
            totals.total_size += f_path.stat().st_size
            totals.file_count += 1
        else:
            totals.skipped += 1
    except Exception as e:
        dev = f"exception={str(e)}"
        inherited(logger, "debug", f"Erro ao obter stat do arquivo '{f_path}'", dev, code=CODE_STAT_FAIL)


def _progress(logger: AppLogger, totals: ScanTotals, scan_callback: ScanCallback | None) -> None:
    """Avisa o progresso parcial pelo callback (o legado também escrevia no terminal; aqui não)."""
    totals.ticks += 1
    if logger.is_enabled("trace"):
        dev = f"arquivos={totals.file_count}, bytes={totals.total_size}"
        logger.trace("Progresso da leitura local.", dev, code=CODE_TICK)
    if scan_callback:
        scan_callback(totals.file_count, totals.total_size)

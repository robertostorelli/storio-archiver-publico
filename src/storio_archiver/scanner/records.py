"""Registro de saída da varredura: status final, data, tamanho do archive e fita/job (scanner.py:531-656).

Preservado do legado (pendências do dono): item "Concluido"/"Logado" na planilha conta como arquivado mesmo
sem o P5 confirmar; item que não está arquivado sai pré-selecionado, inclusive os que já estão na planilha
como "Processar"; o tamanho do archive vem só do P5 (o da planilha aparece como texto "(Planilha)").
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from storio_archiver.core.formatting import format_bytes_br
from storio_archiver.core.winpath import win_basename

DASH = "--"
DATE_FORMAT = "%d/%m/%Y"
STATUS_LOGGED = "Logado"
STATUS_NOT_LOGGED = "Não Logado"
STATUS_NOT_IN_SHEET = "Não Cadastrado"
ERROR_PREFIX = "Erro P5: "
ERROR_MAX_CHARS = 25
CONCLUDED_STATUSES = ("concluido", "concluído")
LOGGED_STATUS = "logado"
SIZE_FROM_SHEET = " (Planilha)"
SIZE_OFFLINE = "-- (P5 Offline)"
SIZE_UNAVAILABLE = "-- (Tam. P5 N/D)"
_EDGE_PARENS_RE = re.compile(r"^[()]+|[()]+$")
_MANUAL_PREFIX_RE = re.compile(r"^\s*\(\s*manual\s*\)\s*", re.IGNORECASE)

Stats = tuple[int, int, float]


@dataclass(frozen=True)
class SheetFields:
    """Os campos da linha da planilha que casou com a pasta (vazios quando não casou)."""

    in_sheet: bool
    status: str
    job: str
    date: str
    size: str


def default_p5_info() -> dict[str, Any]:
    """Devolve o registro do P5 usado quando a consulta não trouxe o caminho (scanner.py:531)."""
    return {"indexed": False, "status": "unknown", "volumes": [], "btime": "", "size": "", "error": ""}


def sheet_fields(sheet_info: Mapping[str, Any] | None) -> SheetFields:
    """Extrai status, job, data e tamanho da linha da planilha; tudo vazio quando não há linha."""
    if not sheet_info:
        return SheetFields(False, "", "", "", "")
    info = sheet_info
    return SheetFields(True, info["status"], info["job_id"], info["date"], info["size"])


def p5_date_text(p5_btime: Any, from_timestamp: Callable[[float], datetime]) -> str:
    """Converte o btime do P5 (segundos) em dd/mm/aaaa na hora local; vazio se ausente, inválido ou <= 0."""
    if p5_btime:
        try:
            ts = int(p5_btime.split()[0])
            if ts > 0:
                return from_timestamp(ts).strftime(DATE_FORMAT)
        except Exception:
            pass
    return ""


def p5_size_bytes(p5_size_raw: Any) -> int:
    """Lê o tamanho devolvido pelo P5 como inteiro; 0 quando vazio ou inválido."""
    if p5_size_raw:
        try:
            return int(p5_size_raw.split()[0])
        except Exception:
            return 0
    return 0


def _sheet_logged_text(vols_str: str, sheet_job: str) -> str:
    """Monta "Logado (...)" para item concluído na planilha: volumes, senão o job sem parênteses sobrando."""
    if vols_str:
        clean_vols = _EDGE_PARENS_RE.sub("", vols_str.strip())
        return f"{STATUS_LOGGED} ({clean_vols})"
    if sheet_job:
        clean_job = _MANUAL_PREFIX_RE.sub("Manual ", sheet_job.strip())
        clean_job = _EDGE_PARENS_RE.sub("", clean_job.strip())
        return f"{STATUS_LOGGED} ({clean_job})"
    return STATUS_LOGGED


def final_status(
    is_indexed_p5: Any, vols_str: str, sheet_status: str, sheet_job: str, p5_err: Any
) -> tuple[str, bool, str]:
    """Aplica a regra de status final e devolve (texto, arquivado?, regra usada, para o log)."""
    sheet_status_clean = sheet_status.strip().lower()
    if is_indexed_p5:
        return (f"{STATUS_LOGGED} ({vols_str})" if vols_str else STATUS_LOGGED), True, "indexado no P5"
    if sheet_status_clean in CONCLUDED_STATUSES or sheet_status_clean == LOGGED_STATUS:
        return _sheet_logged_text(vols_str, sheet_job), True, "concluído ou logado na planilha"
    if p5_err:
        return f"{ERROR_PREFIX}{p5_err[:ERROR_MAX_CHARS]}", False, "erro na consulta ao P5"
    return STATUS_NOT_LOGGED, False, "não encontrado"


def archive_size_text(
    final_archive_bytes: int, is_final_logged: bool, sheet_size: str, p5_err: Any, p5_status_str: str
) -> str:
    """Formata o tamanho do archive: bytes do P5 ou a explicação de por que não há bytes exatos."""
    if final_archive_bytes > 0:
        return format_bytes_br(final_archive_bytes)
    if not is_final_logged:
        return DASH
    if sheet_size:
        return f"{sheet_size}{SIZE_FROM_SHEET}"
    if p5_err or "timeout" in str(p5_err).lower() or "erro" in p5_status_str.lower():
        return SIZE_OFFLINE
    return SIZE_UNAVAILABLE


def _final_values(
    is_final_logged: bool, p5_date_str: str, size_bytes: int, vols_str: str, sheet: SheetFields
) -> tuple[str, int, str]:
    """Escolhe data, bytes do archive e fita/job conforme o item esteja arquivado ou não."""
    if is_final_logged:
        final_date = p5_date_str or sheet.date or DASH
        final_bytes = size_bytes if size_bytes > 0 else 0
        return final_date, final_bytes, vols_str or sheet.job or DASH
    return (sheet.date if sheet.date else DASH), 0, (sheet.job if sheet.job else DASH)


def build_record(
    local_path: str,
    p5_path: str,
    p5_info: Mapping[str, Any],
    sheet_info: Mapping[str, Any] | None,
    stats: Stats,
    from_timestamp: Callable[[float], datetime] = datetime.fromtimestamp,
) -> tuple[dict[str, Any], str]:
    """Monta o registro de uma pasta com as MESMAS chaves e tipos do legado; devolve (registro, regra)."""
    is_indexed_p5 = p5_info.get("indexed", False)
    volumes_p5 = p5_info.get("volumes", [])
    vols_str = ", ".join(volumes_p5) if volumes_p5 else ""
    p5_err = p5_info.get("error", "")
    sheet = sheet_fields(sheet_info)
    p5_date_str = p5_date_text(p5_info.get("btime", ""), from_timestamp)
    size_from_p5 = p5_size_bytes(p5_info.get("size", ""))
    p5_status_str, is_final_logged, rule = final_status(
        is_indexed_p5, vols_str, sheet.status, sheet.job, p5_err
    )
    final_date, final_bytes, final_tape_job = _final_values(
        is_final_logged, p5_date_str, size_from_p5, vols_str, sheet
    )
    file_count, size_bytes, local_gb = stats
    record = {
        "selected": not is_final_logged,
        "local_path": local_path,
        "p5_path": p5_path,
        "folder_name": win_basename(local_path.rstrip("\\/")),
        "is_p5_indexed": is_final_logged,
        "p5_real_indexed": is_indexed_p5,
        "p5_status_str": p5_status_str,
        "p5_volumes": vols_str,
        "in_sheet": sheet.in_sheet,
        "sheet_status": sheet.status if sheet.in_sheet else STATUS_NOT_IN_SHEET,
        "archive_date": final_date,
        "archive_size": archive_size_text(final_bytes, is_final_logged, sheet.size, p5_err, p5_status_str),
        "archive_size_bytes": final_bytes,
        "lto_tape": final_tape_job,
        "file_count": file_count,
        "size": format_bytes_br(size_bytes) if size_bytes > 0 else DASH,
        "size_bytes": size_bytes,
        "size_gb": local_gb,
    }
    return record, rule

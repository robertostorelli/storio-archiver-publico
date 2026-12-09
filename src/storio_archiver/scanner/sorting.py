"""Ordenação da tabela da varredura com as mesmas chaves da tela do legado (gui.py:529-582).

A alternância entre crescente e decrescente é de quem chama; `toggle_sort` devolve o próximo estado com a
mesma regra da tela (clicar de novo na mesma coluna inverte; coluna nova começa crescente).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from storio_archiver.logs.api import get_logger

DATE_FORMATS = ("%d/%m/%Y %H:%M", "%d/%m/%Y", "%Y-%m-%d %H:%M", "%Y-%m-%d")
EMPTY_DATE = "--"
ARROW_ASCENDING = " ▲"
ARROW_DESCENDING = " ▼"

Record = dict[str, Any]


def _selected_key(record: Record) -> int:
    """Chave da coluna de seleção: 1 para marcada, 0 para desmarcada."""
    return 1 if record.get("selected") else 0


def _folder_key(record: Record) -> str:
    """Chave da coluna "Pasta / Projeto": o nome em minúsculas."""
    return record.get("folder_name", "").lower()


def _p5_status_key(record: Record) -> str:
    """Chave da coluna "Status no P5": o texto em minúsculas."""
    return record.get("p5_status_str", "").lower()


def _sheet_status_key(record: Record) -> str:
    """Chave da coluna "Status na Planilha": o texto em minúsculas."""
    return record.get("sheet_status", "").lower()


def _archive_date_key(record: Record) -> float:
    """Chave da coluna "Data Archive": o instante da data em um dos 4 formatos; 0.0 se vazia ou inválida."""
    d_str = record.get("archive_date", "")
    if not d_str or d_str == EMPTY_DATE:
        return 0.0
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(d_str.strip(), fmt).timestamp()
        except Exception:
            pass
    return 0.0


def _archive_size_key(record: Record) -> int:
    """Chave da coluna "Tam. Archive": os bytes do archive (vazio ou None valem 0)."""
    return int(record.get("archive_size_bytes", 0) or 0)


def _tape_key(record: Record) -> str:
    """Chave da coluna "Fita / Job": o texto em minúsculas."""
    return str(record.get("lto_tape", "")).lower()


def _size_key(record: Record) -> int:
    """Chave da coluna "Tam. Origem": os bytes da pasta local (vazio ou None valem 0)."""
    return int(record.get("size_bytes", 0) or 0)


def _path_key(record: Record) -> str:
    """Chave da coluna "Caminho Completo (Windows)": o caminho em minúsculas."""
    return record.get("local_path", "").lower()


def _unknown_key(record: Record) -> str:
    """Chave de coluna desconhecida: sempre vazia (a ordem não muda), como na tela do legado."""
    return ""


SORT_KEYS: dict[str, Callable[[Record], Any]] = {
    "sel": _selected_key,
    "folder": _folder_key,
    "p5_status": _p5_status_key,
    "sheet_status": _sheet_status_key,
    "archive_date": _archive_date_key,
    "archive_size": _archive_size_key,
    "tape": _tape_key,
    "size": _size_key,
    "path": _path_key,
}
COLUMNS = tuple(SORT_KEYS)


def sort_key(record: Record, column: str) -> Any:
    """Devolve a chave de ordenação do registro para a coluna pedida ("" para coluna desconhecida)."""
    return SORT_KEYS.get(column, _unknown_key)(record)


def sort_records(records: list[Record], column: str, descending: bool = False) -> list[Record]:
    """Ordena a própria lista (estável, como list.sort da tela) pela coluna e devolve a mesma lista."""
    records.sort(key=SORT_KEYS.get(column, _unknown_key), reverse=descending)
    dev = f"coluna={column}, decrescente={descending}, linhas={len(records)}"
    get_logger("scanner").debug("Tabela da varredura ordenada.", dev, code="SCAN-SORT")
    return records


def toggle_sort(current_column: str | None, current_descending: bool, column: str) -> tuple[str, bool]:
    """Devolve (coluna, decrescente) após um clique no cabeçalho: mesma coluna inverte, outra reinicia."""
    if current_column == column:
        return column, not current_descending
    return column, False


def sort_arrow(descending: bool) -> str:
    """Devolve a seta mostrada no cabeçalho da coluna ordenada (" ▼" decrescente, " ▲" crescente)."""
    return ARROW_DESCENDING if descending else ARROW_ASCENDING

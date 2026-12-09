"""Índice da planilha para a varredura: por caminho completo e por nome de pasta (scanner.py:445-484).

As colunas são achadas pela POSIÇÃO (A caminho, B status, C Job ID, D data, E tamanho) e lidas pelo rótulo
daquela posição, exatamente como o legado. Preservado (pendência do dono): o casamento pelo nome da pasta
fica com a primeira linha da planilha que tiver aquele nome; pelo caminho completo vale a última.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from storio_archiver.core.winpath import win_folder_key, win_normkey
from storio_archiver.scanner.journal import ScanLog

EMPTY_TEXTS = ("nan", "none")
EMPTY_STATUSES = ("nan", "none", "")
QUOTES = "'\""
MIN_COLUMNS = 2

SheetEntry = dict[str, Any]


@dataclass
class SheetIndex:
    """Os dois mapas da planilha: chave de caminho completo e chave de nome de pasta."""

    by_path: dict[str, SheetEntry] = field(default_factory=dict)
    by_folder: dict[str, SheetEntry] = field(default_factory=dict)

    def lookup(self, local_path: str) -> SheetEntry | None:
        """Procura o caminho na planilha: primeiro pelo caminho completo, depois pelo nome da pasta."""
        return self.by_path.get(win_normkey(local_path)) or self.by_folder.get(win_folder_key(local_path))

    def match_kind(self, local_path: str) -> str:
        """Diz, para o log, como o caminho casou com a planilha: "caminho", "nome da pasta" ou "nenhum"."""
        if self.by_path.get(win_normkey(local_path)):
            return "caminho"
        return "nome da pasta" if self.by_folder.get(win_folder_key(local_path)) else "nenhum"


@dataclass
class _Columns:
    """Rótulos das colunas A a E, achados pela posição (None quando a planilha não tem a coluna)."""

    path: Any
    status: Any
    job: Any
    date: Any
    size: Any


def _columns(df_sheet: pd.DataFrame) -> _Columns:
    """Pega os rótulos das cinco primeiras colunas pela posição."""
    cols = list(df_sheet.columns)
    return _Columns(
        path=cols[0],
        status=cols[1],
        job=cols[2] if len(cols) > 2 else None,
        date=cols[3] if len(cols) > 3 else None,
        size=cols[4] if len(cols) > 4 else None,
    )


def _optional_text(row: Any, column: Any) -> str:
    """Lê uma célula opcional como texto; coluna ausente, célula vazia, "nan" e "none" viram ""."""
    value = str(row[column]).strip() if column and pd.notna(row[column]) else ""
    return "" if value.lower() in EMPTY_TEXTS else value


def _row_entry(row: Any, columns: _Columns) -> tuple[str, SheetEntry]:
    """Lê uma linha da planilha: devolve o caminho sem aspas e os dados de status, job, data e tamanho."""
    raw_path = str(row[columns.path]).strip()
    clean_path = raw_path.strip(QUOTES).strip()
    entry = {
        "status": str(row[columns.status]).strip(),
        "job_id": _optional_text(row, columns.job),
        "date": _optional_text(row, columns.date),
        "size": _optional_text(row, columns.size),
    }
    return clean_path, entry


def _is_usable(clean_path: str, status: str) -> bool:
    """Diz se a linha entra no índice: precisa de caminho e de status diferente de vazio, "nan" e "none"."""
    return bool(clean_path and status and status.lower() not in EMPTY_STATUSES)


def has_sheet_data(df_sheet: pd.DataFrame | None) -> bool:
    """Diz se há planilha para indexar: não nula, não vazia e com pelo menos 2 colunas."""
    return df_sheet is not None and not df_sheet.empty and len(df_sheet.columns) >= MIN_COLUMNS


def build_sheet_index(df_sheet: pd.DataFrame | None, log: ScanLog) -> SheetIndex:
    """Monta os mapas da planilha por caminho (última linha vence) e por nome de pasta (primeira vence)."""
    index = SheetIndex()
    if not has_sheet_data(df_sheet):
        log.extra("debug", "Sem planilha para cruzar; índice vazio.", "", code="SCAN-SHEET-INDEX", rows=0)
        return index
    columns = _columns(df_sheet)
    rows = skipped = 0
    for _, row in df_sheet.iterrows():
        rows += 1
        clean_path, entry = _row_entry(row, columns)
        if not _is_usable(clean_path, entry["status"]):
            skipped += 1
            dev = f"linha_df={rows - 1}, path='{clean_path}', status='{entry['status']}'"
            log.extra("trace", "Linha da planilha fora do índice.", dev, code="SCAN-SHEET-ROW-SKIP")
            continue
        index.by_path[win_normkey(clean_path)] = entry
        folder_name = win_folder_key(clean_path)
        if folder_name and folder_name not in index.by_folder:
            index.by_folder[folder_name] = entry
    dev = (
        f"linhas={rows}, fora_do_indice={skipped}, por_caminho={len(index.by_path)}, "
        f"por_nome_de_pasta={len(index.by_folder)}"
    )
    log.extra("debug", "Índice da planilha montado.", dev, code="SCAN-SHEET-INDEX", rows=rows)
    return index

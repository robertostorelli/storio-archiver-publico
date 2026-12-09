"""Escritas célula a célula: status (pela linha ou procurando o caminho na coluna A) e Job ID."""

from __future__ import annotations

from typing import Any

from storio_archiver.sheets.calls import api_call
from storio_archiver.sheets.columns import job_id_column, status_column
from storio_archiver.sheets.state import SheetState


def update_status(state: SheetState, folder_path: str, status: str, row_number: int | None = None) -> bool:
    """Grava o status na linha informada; sem linha, grava na primeira cujo caminho é igual ao pedido."""
    log = state.log
    if not state.sheet:
        if not state.authenticate():
            log.warning(
                f"Sem credenciais para atualizar status para '{status}' na planilha.",
                f"folder='{folder_path}', row={row_number}",
                code="SHEETS-STATUS-NO-AUTH",
            )
            return False
    try:
        column = status_column(state)
        if row_number is not None:
            api_call(state, "update_cell", state.sheet.update_cell, row_number, column, status)
            log.success(
                f"Status atualizado na planilha para '{status}' (Linha {row_number}).",
                f"col_idx={column}, path='{folder_path}'",
                code="SHEETS-STATUS-OK",
            )
            return True
        return update_status_by_path(state, folder_path, status, column)
    except Exception as exc:
        log.error(
            "Falha ao atualizar status na planilha.",
            state.mask.text(f"folder='{folder_path}', target_status='{status}', exception={str(exc)}"),
            code="SHEETS-STATUS-FAIL",
        )
        return False


def update_status_by_path(state: SheetState, folder_path: str, status: str, column: int) -> bool:
    """Relê a aba inteira e grava o status na primeira linha (fora o cabeçalho) com o mesmo caminho."""
    log = state.log
    rows = api_call(state, "get_all_values", state.sheet.get_all_values)
    for idx, row in enumerate(rows):
        if idx == 0:
            continue
        if row[0].strip() == folder_path.strip():
            target_row = idx + 1
            log_match(state, rows, folder_path, target_row)
            api_call(state, "update_cell", state.sheet.update_cell, target_row, column, status)
            log.success(
                f"Status atualizado para '{status}' na linha {target_row}.",
                f"folder='{folder_path}'",
                code="SHEETS-STATUS-OK",
            )
            return True
    log.warning(
        f"Caminho '{folder_path}' não foi localizado na planilha.",
        f"searched_rows={len(rows)}",
        code="SHEETS-STATUS-NOT-FOUND",
    )
    return False


def log_match(state: SheetState, rows: Any, folder_path: str, target_row: int) -> None:
    """Registra qual linha foi escolhida pela busca do caminho e quantas outras também casam."""
    try:
        wanted = folder_path.strip()
        total = sum(1 for row in rows[1:] if len(row) > 0 and str(row[0]).strip() == wanted)
        searched = len(rows)
    except Exception:
        return
    state.log.debug(
        f"Busca do caminho: a linha {target_row} foi escolhida por ser a primeira com o caminho igual.",
        f"row={target_row}, linhas_iguais={total}, searched_rows={searched}",
        code="SHEETS-STATUS-MATCH",
        row=target_row,
        matches=total,
    )


def update_job_id(state: SheetState, job_id: str, row_number: int) -> bool:
    """Grava o Job ID (sempre como texto) na linha informada."""
    log = state.log
    if not state.sheet:
        if not state.authenticate():
            log.warning(
                f"Sem credenciais para atualizar Job ID para '{job_id}' na planilha.",
                f"row={row_number}",
                code="SHEETS-JOBID-NO-AUTH",
            )
            return False
    try:
        column = job_id_column(state)
        api_call(state, "update_cell", state.sheet.update_cell, row_number, column, str(job_id))
        log.success(
            f"Job ID '{job_id}' registrado na planilha (Linha {row_number}).",
            f"col_idx={column}",
            code="SHEETS-JOBID-OK",
        )
        return True
    except Exception as exc:
        log.error(
            f"Falha ao gravar Job ID '{job_id}' na planilha.",
            state.mask.text(f"row={row_number}, exception={str(exc)}"),
            code="SHEETS-JOBID-FAIL",
        )
        return False

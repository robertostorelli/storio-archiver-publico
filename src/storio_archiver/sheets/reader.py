"""Leitura da planilha: todas as células viram um DataFrame de texto; a linha 1 é o cabeçalho."""

from __future__ import annotations

from typing import Any

import pandas as pd

from storio_archiver.sheets.calls import api_call
from storio_archiver.sheets.columns import status_column
from storio_archiver.sheets.csv_fallback import read_public_csv, set_read_only
from storio_archiver.sheets.state import SheetState


def read_data(state: SheetState) -> pd.DataFrame | None:
    """Lê a aba autenticada; se não houver aba, se ela estiver vazia ou falhar, tenta o CSV público."""
    if not state.sheet:
        state.authenticate()
    if state.sheet:
        df = read_authenticated(state)
        if df is not None:
            set_read_only(state, False, "os dados vieram da leitura autenticada")
            return df
    return read_public_csv(state)


def read_authenticated(state: SheetState) -> pd.DataFrame | None:
    """Monta o DataFrame de get_all_values sem filtrar nada (índice + 2 = número da linha na planilha)."""
    log = state.log
    state.mask.track_id(state.spreadsheet_id)
    try:
        log.info(
            f"Lendo linhas da planilha '{state.page_name}'...",
            state.mask.text(f"spreadsheet_id={state.spreadsheet_id}"),
            code="SHEETS-READ-START",
        )
        rows = api_call(state, "get_all_values", state.sheet.get_all_values)
        if rows:
            headers = rows[0]
            data = rows[1:]
            df = pd.DataFrame(data, columns=headers)
            log.success(
                f"Planilha lida com sucesso. Total de linhas: {len(df)}.",
                f"columns={list(df.columns)}",
                code="SHEETS-READ-OK",
            )
            log_header_choice(state, headers, len(df))
            return df
        log.warning("A planilha consultada está vazia.", f"page={state.page_name}", code="SHEETS-READ-EMPTY")
    except Exception as exc:
        log.error(
            "Falha ao ler dados da planilha autenticada.",
            state.mask.text(f"exception={str(exc)}"),
            code="SHEETS-READ-FAIL",
        )
    return None


def log_header_choice(state: SheetState, headers: Any, rows: int) -> None:
    """Registra a decisão de leitura: a linha 1 virou cabeçalho; avisa de nomes vazios ou repetidos."""
    try:
        names = [str(name) for name in headers]
        empty = sum(1 for name in names if not name.strip())
        repeated = len(names) - len(set(names))
    except Exception:
        return
    state.log.debug(
        f"Linhas lidas da planilha: {rows} (origem: leitura autenticada). A linha 1 é o cabeçalho.",
        f"rows={rows}, columns={len(names)}, source=api, cabecalhos_vazios={empty}, repetidos={repeated}",
        code="SHEETS-READ-ROWS",
        rows=rows,
        columns=len(names),
        source="api",
        empty_headers=empty,
        repeated_headers=repeated,
    )


def get_status_of_row(state: SheetState, row_number: int) -> str | None:
    """Consulta na hora o status da linha: "" para célula vazia e None quando não dá para consultar."""
    if not state.sheet:
        if not state.authenticate():
            return None
    try:
        column = status_column(state)
        val = api_call(state, "cell", state.sheet.cell, row_number, column).value
        status = str(val).strip() if val is not None else ""
    except Exception as exc:
        state.log.warning(
            state.mask.text(
                f"Não foi possível consultar o status em tempo real da linha {row_number}: {exc}"
            ),
            f"row={row_number}",
            code="SHEETS-STATUS-READ-FAIL",
        )
        return None
    state.log.debug(
        f"Status atual da linha {row_number}: '{status}'.",
        f"row={row_number}, col_idx={column}, celula_vazia={val is None}",
        code="SHEETS-STATUS-READ",
        row=row_number,
        col_idx=column,
        status=status,
    )
    return status


def validate_data(state: SheetState, df: pd.DataFrame) -> bool:
    """Confere se o DataFrame serve para o fluxo: não é vazio e tem pelo menos 2 colunas."""
    log = state.log
    if df is None or df.empty:
        log.warning(
            "Validação da planilha falhou: DataFrame é Nulo ou Vazio.", "", code="SHEETS-VALIDATE-EMPTY"
        )
        return False
    valid = len(df.columns) >= 2
    if valid:
        log.info(
            "Estrutura da planilha validada com sucesso.",
            f"total_cols={len(df.columns)}, col_names={list(df.columns)[:3]}",
            code="SHEETS-VALIDATE-OK",
        )
    else:
        log.error(
            "Estrutura da planilha inválida: requer pelo menos 2 colunas (Caminho e Status).",
            f"found_cols={len(df.columns)}",
            code="SHEETS-VALIDATE-FAIL",
        )
    return valid

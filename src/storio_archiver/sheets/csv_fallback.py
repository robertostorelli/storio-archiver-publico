"""Leitura pública da planilha (CSV do gviz), usada quando a leitura autenticada não devolve dados."""

from __future__ import annotations

import pandas as pd

from storio_archiver.sheets.calls import api_call
from storio_archiver.sheets.state import SheetState


def public_csv_url(spreadsheet_id: str, page_name: str) -> str:
    """Monta a URL do CSV público; só os espaços do nome da aba são codificados (como no legado)."""
    sheet = page_name.replace(" ", "%20")
    return f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}/gviz/tq?tqx=out:csv&sheet={sheet}"


def read_public_csv(state: SheetState) -> pd.DataFrame | None:
    """Lê a aba como documento público; marca o cliente como somente leitura quando há dados."""
    log, mask = state.log, state.mask
    mask.track_id(state.spreadsheet_id)
    log.info(
        "Tentando leitura da planilha como documento público (modo somente leitura)...",
        mask.text(f"spreadsheet_id={state.spreadsheet_id}"),
        code="SHEETS-CSV-START",
    )
    url = public_csv_url(state.spreadsheet_id, state.page_name)
    try:
        df = api_call(state, "read_csv", state.deps.read_csv, url)
        log.success(
            f"Planilha pública lida com sucesso via CSV fallback. Linhas: {len(df)}.",
            mask.text(f"url={url}"),
            code="SHEETS-CSV-OK",
        )
    except Exception as exc:
        log.error(
            "Falha na leitura da planilha pública CSV.",
            mask.text(f"exception={str(exc)}, url={url}"),
            code="SHEETS-CSV-FAIL",
        )
        set_read_only(state, False, "a leitura pública falhou; não há dados")
        return None
    set_read_only(state, True, "os dados vieram do CSV público")
    log_csv_rows(state, df)
    return df


def set_read_only(state: SheetState, value: bool, reason: str) -> None:
    """Troca o indicador de somente leitura e registra a mudança (DEBUG, SHEETS-READ-ONLY)."""
    before = state.read_only
    state.read_only = value
    if before != value:
        state.log.debug(
            f"Modo somente leitura da planilha: {'ligado' if value else 'desligado'} ({reason}).",
            f"read_only={value}, antes={before}",
            code="SHEETS-READ-ONLY",
            read_only=value,
        )


def log_csv_rows(state: SheetState, df: pd.DataFrame) -> None:
    """Registra quantas linhas e colunas vieram do CSV público (DEBUG, SHEETS-READ-ROWS)."""
    try:
        rows, columns = len(df), len(df.columns)
    except Exception:
        return
    state.log.debug(
        f"Linhas lidas da planilha: {rows} (origem: CSV público).",
        f"rows={rows}, columns={columns}, source=csv",
        code="SHEETS-READ-ROWS",
        rows=rows,
        columns=columns,
        source="csv",
    )

"""Colunas "Status" e "Job ID": achadas pelo cabeçalho da linha 1, com reserva nas colunas B e C."""

from __future__ import annotations

from storio_archiver.sheets.calls import api_call, safe_str
from storio_archiver.sheets.state import SheetState

STATUS_HEADER = "Status"
STATUS_FALLBACK = 2  # coluna B
JOB_ID_HEADER = "Job ID"
JOB_ID_FALLBACK = 3  # coluna C
HEADER_ROW = 1

SOURCE_HEADER = "cabeçalho"
SOURCE_ABSENT = "reserva (cabeçalho ausente)"
SOURCE_ERROR = "reserva (falha ao ler o cabeçalho)"


def status_column(state: SheetState) -> int:
    """Devolve o índice da coluna de status; consulta a planilha só na primeira vez (como o legado)."""
    if state.columns.status is None:
        state.columns.status = resolve_column(state, STATUS_HEADER, STATUS_FALLBACK)
    return state.columns.status


def job_id_column(state: SheetState) -> int:
    """Devolve o índice da coluna de Job ID; consulta a planilha só na primeira vez (como o legado)."""
    if state.columns.job_id is None:
        state.columns.job_id = resolve_column(state, JOB_ID_HEADER, JOB_ID_FALLBACK)
    return state.columns.job_id


def resolve_column(state: SheetState, header: str, fallback: int) -> int:
    """Lê a linha 1 e devolve a posição (base 1) do cabeçalho exato; qualquer falha usa a reserva."""
    error = ""
    try:
        headers = api_call(state, "row_values", state.sheet.row_values, HEADER_ROW)
        if header in headers:
            index, source = headers.index(header) + 1, SOURCE_HEADER
        else:
            index, source = fallback, SOURCE_ABSENT
    except Exception as exc:
        index, source, error = fallback, SOURCE_ERROR, f"{type(exc).__name__}: {safe_str(exc)}"
    log_resolution(state, header, index, source, error)
    return index


def log_resolution(state: SheetState, header: str, index: int, source: str, error: str) -> None:
    """Registra de onde veio o índice da coluna (DEBUG, SHEETS-COLUMN-RESOLVED)."""
    detail = f"header='{header}', col_idx={safe_str(index)}, origem={source}"
    if error:
        detail += f", erro={state.mask.text(error)}"
    state.log.debug(
        f"Coluna '{header}' resolvida: índice {safe_str(index)} ({source}); fica guardado neste cliente.",
        detail,
        code="SHEETS-COLUMN-RESOLVED",
        header=header,
        col_idx=index,
        source=source,
    )

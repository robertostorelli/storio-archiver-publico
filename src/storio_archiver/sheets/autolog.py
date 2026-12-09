"""Inclusão de pastas com status "AutoLogagem": acha a primeira linha livre e grava as colunas A a H."""

from __future__ import annotations

from typing import Any

from storio_archiver.sheets.calls import api_call, safe_str
from storio_archiver.sheets.state import SheetState
from storio_archiver.sheets.statuses import AUTOLOGAGEM

FIRST_DATA_ROW = 2
DATE_FORMAT = "%d/%m/%Y"
INPUT_OPTION = "USER_ENTERED"
NO_ITEMS_MESSAGE = "Nenhum item selecionado para inserção."
AUTH_FAIL_MESSAGE = "Falha de autenticação no Google Sheets ao tentar adicionar linhas."


def find_next_available_row(state: SheetState) -> int:
    """Devolve a primeira linha (a partir da 2) com as colunas A e B vazias; sem aba, devolve 2."""
    if not state.sheet:
        state.authenticate()
    if not state.sheet:
        log_default_row(state, "não há aba autenticada")
        return FIRST_DATA_ROW
    try:
        all_rows = api_call(state, "get_all_values", state.sheet.get_all_values)
        if not all_rows or len(all_rows) <= 1:
            log_default_row(state, "a aba está vazia ou só tem o cabeçalho")
            return FIRST_DATA_ROW
        return first_free_row(state, all_rows)
    except Exception as exc:
        state.log.warning(
            state.mask.text(
                f"Erro ao buscar próxima linha disponível: {exc}. Usando fallback para o final da planilha."
            ),
            "",
            code="SHEETS-NEXT-ROW-FALLBACK",
        )
        return last_row_by_column_a(state)


def log_default_row(state: SheetState, reason: str) -> None:
    """Registra por que a linha 2 foi devolvida sem procurar (DEBUG, SHEETS-NEXT-ROW-DEFAULT)."""
    state.log.debug(
        f"Próxima linha disponível: Linha {FIRST_DATA_ROW} ({reason}).",
        f"row={FIRST_DATA_ROW}, motivo={reason}",
        code="SHEETS-NEXT-ROW-DEFAULT",
        row=FIRST_DATA_ROW,
    )


def first_free_row(state: SheetState, all_rows: Any) -> int:
    """Percorre as linhas de dados e devolve a primeira livre no meio; se não houver, a seguinte à última."""
    for idx, row in enumerate(all_rows[1:], start=FIRST_DATA_ROW):
        col_a = row[0].strip() if len(row) > 0 else ""
        col_b = row[1].strip() if len(row) > 1 else ""
        if not col_a and not col_b:
            state.log.info(
                f"Primeira linha disponível identificada na planilha: Linha {idx}.",
                f"total_rows_read={len(all_rows)}",
                code="SHEETS-NEXT-ROW-GAP",
            )
            return idx
    next_row = len(all_rows) + 1
    state.log.info(
        f"Nenhuma linha vazia encontrada no intervalo existente. Próxima linha disponível: Linha {next_row}.",
        "",
        code="SHEETS-NEXT-ROW-END",
    )
    return next_row


def last_row_by_column_a(state: SheetState) -> int:
    """Reserva da busca: conta a coluna A e devolve a linha seguinte; se isso também falhar, devolve 2."""
    try:
        col_a = api_call(state, "col_values", state.sheet.col_values, 1)
        return len(col_a) + 1
    except Exception:
        return FIRST_DATA_ROW


def append_autologagem_rows(state: SheetState, items: list) -> tuple[bool, int, str]:
    """Grava os itens a partir da primeira linha livre; devolve (sucesso, quantidade, mensagem)."""
    if not items:
        return True, 0, NO_ITEMS_MESSAGE
    if not state.sheet:
        if not state.authenticate():
            state.log.error(AUTH_FAIL_MESSAGE, "", code="SHEETS-APPEND-NO-AUTH")
            return False, 0, AUTH_FAIL_MESSAGE
    data_hoje = state.deps.clock.now().strftime(DATE_FORMAT)
    rows_to_insert = build_rows(state, items, data_hoje)
    try:
        return write_rows(state, rows_to_insert, data_hoje)
    except Exception as exc:
        msg_fail = f"Falha ao inserir linhas na planilha: {str(exc)}"
        state.log.error(
            state.mask.text(msg_fail), state.mask.text(f"exception={str(exc)}"), code="SHEETS-APPEND-FAIL"
        )
        return False, 0, msg_fail


def build_rows(state: SheetState, items: list, data_hoje: str) -> list[list[Any]]:
    """Monta uma linha A..H por item: caminho, "AutoLogagem", Job ID vazio, data, tamanho e 3 vazias."""
    rows_to_insert: list[list[Any]] = []
    for item in items:
        path = item.get("local_path", "")
        size_str, source = size_text(item)
        rows_to_insert.append([path, AUTOLOGAGEM, "", data_hoje, size_str, "", "", ""])
        state.log.trace(
            f"Linha montada para inclusão: tamanho '{size_str}' (origem: {source}).",
            f"path='{safe_str(path)}', size='{size_str}', origem={source}",
            code="SHEETS-APPEND-ROW",
            source=source,
        )
    return rows_to_insert


def size_text(item: Any) -> tuple[str, str]:
    """Devolve (tamanho em texto, origem): size_bytes; se "" ou None, size_gb; valor falso (0) vira ""."""
    size_bytes = item.get("size_bytes", "")
    source = "size_bytes"
    if size_bytes == "" or size_bytes is None:
        size_bytes = item.get("size_gb", "")
        source = "size_gb"
    text = str(size_bytes) if size_bytes else ""
    return text, source if text else "vazio"


def write_rows(state: SheetState, rows_to_insert: list[list[Any]], data_hoje: str) -> tuple[bool, int, str]:
    """Acha a linha inicial, aumenta o grid se preciso e grava tudo em uma chamada (USER_ENTERED)."""
    log, count = state.log, len(rows_to_insert)
    start_row = state.find_next_available_row()
    end_row = start_row + count - 1
    grow_grid_if_needed(state, end_row)
    log.info(
        f"Gravando {count} novas linhas na aba '{state.page_name}' a partir da Linha {start_row}...",
        f"items_count={count}, range=A{start_row}:H{end_row}",
        code="SHEETS-APPEND-START",
    )
    update = state.sheet.update
    api_call(
        state,
        "update",
        update,
        values=rows_to_insert,
        range_name=f"A{start_row}",
        value_input_option=INPUT_OPTION,
    )
    msg_succ = (
        f"{count} linha(s) adicionada(s) com sucesso à planilha "
        f"(Linha {start_row}{f' a {end_row}' if count > 1 else ''}) com status '{AUTOLOGAGEM}'."
    )
    log.success(
        msg_succ,
        f"page='{state.page_name}', start_row={start_row}, end_row={end_row}, date='{data_hoje}'",
        code="SHEETS-APPEND-OK",
    )
    return True, count, msg_succ


def grow_grid_if_needed(state: SheetState, end_row: int) -> None:
    """Chama add_rows só se a última linha passa do grid (row_count lido 1 ou 3 vezes, como no legado)."""
    if end_row > state.sheet.row_count:
        rows_needed = end_row - state.sheet.row_count
        state.log.info(
            f"Expandindo grid da planilha em {rows_needed} linha(s)...",
            f"current_rows={state.sheet.row_count}, needed={end_row}",
            code="SHEETS-APPEND-GROW",
        )
        api_call(state, "add_rows", state.sheet.add_rows, rows_needed)
        return
    state.log.debug(
        f"O grid da planilha já comporta a gravação até a Linha {safe_str(end_row)}; add_rows não é chamado.",
        f"needed={safe_str(end_row)}",
        code="SHEETS-APPEND-FITS",
        needed=end_row,
    )

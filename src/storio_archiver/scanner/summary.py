"""Resumo, classe da linha e seleção da tabela da varredura (gui.py:518-527, 593-677 e 1084-1135).

As funções de seleção alteram os próprios registros, como a tela do legado fazia.
"""

from __future__ import annotations

from typing import Any

from storio_archiver.logs.api import get_logger

ROW_INDEXED = "indexed"
ROW_ERROR = "error"
ROW_NOT_INDEXED = "not_indexed"
ERROR_MARK = "Erro"
SYMBOL_SELECTED = "[✓]"
SYMBOL_UNSELECTED = "[  ]"
AUTOLOG_STATUS = "AutoLogagem"
DASH = "--"
# Títulos das 9 colunas da tabela, na ordem da tela do legado (gui.py:56-66); a chave é a da ordenação.
TABLE_HEADINGS: dict[str, str] = {
    "sel": "[✓] Sel",
    "folder": "Pasta / Projeto",
    "p5_status": "Status no P5",
    "sheet_status": "Status na Planilha",
    "archive_date": "Data Archive",
    "archive_size": "Tam. Archive",
    "tape": "Fita / Job",
    "size": "Tam. Origem",
    "path": "Caminho Completo (Windows)",
}

Record = dict[str, Any]


def summary_counts(records: list[Record]) -> dict[str, int]:
    """Conta total, já arquivadas/logadas, pendentes e na planilha (gui.py:1088-1091)."""
    total = len(records)
    logged = sum(1 for record in records if record.get("is_p5_indexed"))
    in_sheet = sum(1 for record in records if record.get("in_sheet"))
    return {"total": total, "logged": logged, "pending": total - logged, "in_sheet": in_sheet}


def summary_text(records: list[Record]) -> str:
    """Devolve o texto "Varredura concluída: ..." mostrado ao fim da varredura (gui.py:1093-1095)."""
    counts = summary_counts(records)
    return (
        f"Varredura concluída: {counts['total']} pastas analisadas | "
        f"{counts['logged']} já arquivadas/logadas | "
        f"{counts['pending']} pendentes ({counts['in_sheet']} na planilha)."
    )


def scan_error_text(error: object) -> str:
    """Devolve o texto mostrado quando a varredura falha (gui.py:1107)."""
    return f"Erro na varredura: {error}"


def row_class(record: Record) -> str:
    """Devolve a classe de cor da linha: indexed, error (se "Erro" no status do P5) ou not_indexed."""
    if record.get("is_p5_indexed"):
        return ROW_INDEXED
    if ERROR_MARK in record.get("p5_status_str", ""):
        return ROW_ERROR
    return ROW_NOT_INDEXED


def row_cells(record: Record) -> tuple[Any, ...]:
    """Devolve as 9 células da linha na ordem das colunas da tabela (gui.py:603-613)."""
    return (
        SYMBOL_SELECTED if record.get("selected") else SYMBOL_UNSELECTED,
        record.get("folder_name", ""),
        record.get("p5_status_str", ""),
        record.get("sheet_status", ""),
        record.get("archive_date", DASH),
        record.get("archive_size", DASH),
        record.get("lto_tape", DASH),
        record.get("size", DASH),
        record.get("local_path", ""),
    )


def selection_counts(records: list[Record]) -> tuple[int, int]:
    """Devolve (selecionadas, total)."""
    return sum(1 for record in records if record.get("selected")), len(records)


def selection_text(records: list[Record]) -> str:
    """Devolve o texto do contador de seleção, ex.: "Selecionadas: 2 / 10" (gui.py:673)."""
    selected, total = selection_counts(records)
    return f"Selecionadas: {selected} / {total}"


def _log_selection(action: str, records: list[Record]) -> None:
    """Registra a troca de seleção com a contagem depois da mudança."""
    selected, total = selection_counts(records)
    dev = f"acao={action}, selecionadas={selected}, total={total}"
    get_logger("scanner").debug("Seleção da varredura alterada.", dev, code="SCAN-SELECT")


def toggle_selection(records: list[Record], index: int) -> bool:
    """Inverte a seleção de uma linha; índice fora da tabela não muda nada. Devolve se mudou."""
    if not 0 <= index < len(records):
        return False
    record = records[index]
    record["selected"] = not record.get("selected", False)
    _log_selection(f"alternar linha {index}", records)
    return True


def set_all_selected(records: list[Record], selected: bool) -> None:
    """Marca ou desmarca todas as linhas."""
    for record in records:
        record["selected"] = selected
    _log_selection("marcar todas" if selected else "desmarcar todas", records)


def toggle_all_selection(records: list[Record]) -> None:
    """Marca todas se houver alguma desmarcada; senão desmarca todas (gui.py:654-656)."""
    any_unselected = any(not record.get("selected") for record in records)
    set_all_selected(records, any_unselected)


def select_unlogged_p5(records: list[Record]) -> None:
    """SUBSTITUI a seleção: ficam marcadas só as linhas não arquivadas/logadas no P5 (gui.py:658-662)."""
    for record in records:
        record["selected"] = not record.get("is_p5_indexed", False)
    _log_selection("não logadas no P5", records)


def select_not_in_sheet(records: list[Record]) -> None:
    """SUBSTITUI a seleção: ficam marcadas só as linhas que não estão na planilha (gui.py:664-668)."""
    for record in records:
        record["selected"] = not record.get("in_sheet", False)
    _log_selection("não cadastradas na planilha", records)


def mark_inserted(records: list[Record]) -> int:
    """Atualização otimista após inserir: as selecionadas viram AutoLogagem na planilha e são desmarcadas."""
    changed = 0
    for record in records:
        if record.get("selected"):
            record["in_sheet"] = True
            record["sheet_status"] = AUTOLOG_STATUS
            record["selected"] = False
            changed += 1
    _log_selection(f"inseridas na planilha ({changed})", records)
    return changed


def insert_done_text(count: int) -> str:
    """Devolve o texto mostrado depois de inserir as linhas na planilha (gui.py:1124)."""
    return f"{count} linhas inseridas com status AutoLogagem com sucesso."


def insert_failed_text(message: object) -> str:
    """Devolve o texto mostrado quando a inserção na planilha falha (gui.py:1135)."""
    return f"Falha na inserção: {message}"

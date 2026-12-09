"""Exportação da varredura: CSV (";", UTF-8 com BOM) e texto tabulado para colar (gui.py:774-874)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from storio_archiver.logs.api import get_logger

CSV_HEADERS = (
    "Pasta / Projeto",
    "Status P5",
    "Status Planilha",
    "Data Archive",
    "Tam. Archive (Bytes)",
    "Fita / Job",
    "Tam. Origem (Bytes)",
    "Arquivos",
    "Caminho Completo (Windows)",
    "Caminho P5",
)
CSV_DELIMITER = ";"
CSV_ENCODING = "utf-8-sig"
LINE_END = "\n"
TAB = "\t"
QUOTE = '"'
FILENAME_PREFIX = "varredura_storio_"
FILENAME_TIME_FORMAT = "%Y%m%d_%H%M%S"

Record = dict[str, Any]


def rows_to_export(records: list[Record]) -> list[Record]:
    """Devolve o que será exportado: as linhas selecionadas ou, se nenhuma estiver marcada, todas."""
    selected_items = [record for record in records if record.get("selected")]
    return selected_items if selected_items else records


def export_description(records: list[Record]) -> str:
    """Descreve o que será exportado, com o mesmo texto do título do diálogo do legado."""
    selected_items = [record for record in records if record.get("selected")]
    if selected_items:
        return f"{len(selected_items)} item(ns) selecionado(s)"
    return f"todos os {len(records)} itens da varredura"


def default_csv_filename(now: datetime) -> str:
    """Devolve o nome sugerido para o arquivo: "varredura_storio_AAAAMMDD_HHMMSS.csv"."""
    return f"{FILENAME_PREFIX}{now.strftime(FILENAME_TIME_FORMAT)}.csv"


def _positive_or_empty(value: Any) -> str:
    """Devolve o número como texto quando ele é maior que zero; vazio para zero, negativo e None."""
    if value is None:
        return ""  # diferença declarada: o legado lançava TypeError ao comparar None com 0
    return str(value) if value > 0 else ""


def row_values(record: Record) -> list[Any]:
    """Monta as 10 células de uma linha exportada, na ordem dos cabeçalhos."""
    return [
        record.get("folder_name", ""),
        record.get("p5_status_str", ""),
        record.get("sheet_status", ""),
        record.get("archive_date", ""),
        _positive_or_empty(record.get("archive_size_bytes", 0)),
        record.get("lto_tape", ""),
        _positive_or_empty(record.get("size_bytes", 0)),
        str(record.get("file_count", 0)),
        record.get("local_path", ""),
        record.get("p5_path", ""),
    ]


def _csv_cell(value: Any) -> str:
    """Põe a célula entre aspas duplas, duplicando as aspas que ela tiver."""
    return QUOTE + str(value).replace(QUOTE, QUOTE + QUOTE) + QUOTE


def _tsv_cell(value: Any) -> str:
    """Troca tabulação e quebra de linha por espaço, para a célula caber em uma linha tabulada."""
    return str(value).replace(TAB, " ").replace("\n", " ")


def build_csv_text(records: list[Record]) -> str:
    """Monta o texto do CSV: cabeçalho e uma linha por registro, todas terminadas em "\\n"."""
    csv_rows = [CSV_DELIMITER.join(_csv_cell(header) for header in CSV_HEADERS)]
    for record in records:
        csv_rows.append(CSV_DELIMITER.join(_csv_cell(value) for value in row_values(record)))
    return LINE_END.join(csv_rows) + LINE_END


def build_csv_bytes(records: list[Record]) -> bytes:
    """Devolve os bytes do arquivo CSV (UTF-8 com BOM), iguais aos que a tela do legado gravava."""
    data = build_csv_text(records).encode(CSV_ENCODING)
    dev = f"linhas={len(records)}, bytes={len(data)}"
    get_logger("scanner").debug("CSV da varredura montado.", dev, code="SCAN-EXPORT", rows=len(records))
    return data


def build_tsv_text(records: list[Record]) -> str:
    """Devolve o texto tabulado para colar em planilha: cabeçalho sem aspas e sem quebra de linha no fim."""
    tab_rows = [TAB.join(CSV_HEADERS)]
    for record in records:
        tab_rows.append(TAB.join(_tsv_cell(value) for value in row_values(record)))
    return LINE_END.join(tab_rows)


def export_log_message(count: int, destination: str) -> str:
    """Devolve a linha de log da exportação concluída, com o texto da tela do legado."""
    return f"[VARREDURA] {count} linhas exportadas para CSV: {destination}."


def export_error_message(error: object) -> str:
    """Devolve a linha de log da exportação que falhou, com o texto da tela do legado."""
    return f"[ERRO] Falha ao exportar CSV: {str(error)}"

"""Estado da varredura no servidor, o retrato dele e as mudanças que cada evento faz (gui.py:1078-1135).

As funções `apply_*` alteram o próprio estado, que o serviço guarda sob uma trava; nenhuma lê relógio,
configuração ou disco. Os registros da varredura são os do scanner, sem cópia, como na tela do legado.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from storio_archiver.scanner import export, sorting, summary

PHASE_IDLE = "idle"
PHASE_SCANNING = "scanning"
PHASE_DONE = "done"
PHASE_ERROR = "error"
STATUS_READY = "Pronto para escanear."  # gui.py:408
STATUS_CONNECTING = "Conectando à planilha e catálogo P5..."  # gui.py:688
UNKNOWN_ERROR = "Erro desconhecido"  # gui.py:1106
LEVEL_OK = "ok"
LEVEL_ERROR = "erro"
TITLE_SCAN_ERROR = "Erro na varredura"
TITLE_INSERT_DONE = "AutoLogagem concluída"
TITLE_INSERT_ERROR = "Erro ao inserir"
SORT_NONE = ""
SORT_ASCENDING = "ascending"
SORT_DESCENDING = "descending"
DASH = "--"

Record = dict[str, Any]


@dataclass
class ScanState:
    """Tudo o que a página Varredura mostra: fase, progresso, linhas, ordem e o aviso da última operação."""

    busy: bool = False
    phase: str = PHASE_IDLE
    inserting: bool = False
    scan_no: int = 0
    rev: int = 0
    progress_pct: int = 0
    status_text: str = STATUS_READY
    text_input: str = ""
    expand_subdirs: bool = True  # gui.py:374
    results: list[Record] = field(default_factory=list)
    sort_column: str | None = None
    sort_descending: bool = False
    notice: dict[str, Any] | None = None


def is_unproven(record: Record) -> bool:
    """Diz se a linha consta como arquivada no P5 sem fita nem data (PEND-01: o P5 só devolveu um ID)."""
    indexed = bool(record.get("is_p5_indexed"))
    return indexed and record.get("archive_date", DASH) == DASH and record.get("lto_tape", DASH) == DASH


def selected_records(records: list[Record]) -> list[Record]:
    """Devolve os registros marcados (os mesmos objetos da lista), na ordem atual."""
    return [record for record in records if record.get("selected")]


def scan_to_dict(state: ScanState) -> dict[str, Any]:
    """Devolve o retrato da varredura, pronto para JSON e sem as linhas da tabela."""
    results = state.results
    selected, total = summary.selection_counts(results)
    return {
        "phase": state.phase,
        "busy": state.busy,
        "inserting": state.inserting,
        "scan_no": state.scan_no,
        "rev": state.rev,
        "progress_pct": state.progress_pct,
        "status_text": state.status_text,
        "text_input": state.text_input,
        "expand_subdirs": state.expand_subdirs,
        "total": total,
        "selected": selected,
        "selection_text": summary.selection_text(results),
        "can_insert": selected > 0 and not state.busy,
        "export_text": export.export_description(results) if results else "",
        "sort_column": state.sort_column or "",
        "sort_descending": state.sort_descending,
        "counts": summary.summary_counts(results),
        "unproven": sum(1 for record in results if is_unproven(record)),
        "notice": dict(state.notice) if state.notice else None,
    }


def row_view(index: int, record: Record) -> dict[str, Any]:
    """Devolve a linha da tabela para a tela: índice, seleção, as 8 células de texto, a classe e o PEND-01."""
    return {
        "index": index,
        "selected": bool(record.get("selected")),
        "cells": list(summary.row_cells(record)[1:]),
        "row_class": summary.row_class(record),
        "unproven": is_unproven(record),
    }


def column_sort(state: ScanState, key: str) -> str:
    """Devolve como a coluna está ordenada: "", "ascending" ou "descending"."""
    if state.sort_column != key:
        return SORT_NONE
    return SORT_DESCENDING if state.sort_descending else SORT_ASCENDING


def column_views(state: ScanState) -> list[dict[str, Any]]:
    """Devolve as 9 colunas da tabela, na ordem da tela do legado, com título, ordem e seta."""
    views = []
    for key in sorting.COLUMNS:
        sort = column_sort(state, key)
        arrow = sorting.sort_arrow(state.sort_descending) if sort else ""
        views.append({"key": key, "title": summary.TABLE_HEADINGS[key], "sort": sort, "arrow": arrow})
    return views


def make_notice(level: str, title: str, text: str) -> dict[str, Any]:
    """Monta o aviso da última operação (o "diálogo" do legado)."""
    return {"level": level, "title": title, "text": text}


def apply_scan_started(state: ScanState, text_input: str, expand_subdirs: bool) -> None:
    """Prepara o estado para uma varredura aceita: zera a tabela e guarda o que veio (gui.py:685-696)."""
    state.busy = True
    state.scan_no += 1
    state.rev += 1
    state.phase = PHASE_SCANNING
    state.progress_pct = 0
    state.status_text = STATUS_CONNECTING
    state.results = []
    state.text_input = text_input
    state.expand_subdirs = expand_subdirs
    state.notice = None


def apply_progress(state: ScanState, data: dict[str, Any]) -> None:
    """Aplica o SCAN_PROGRESS: a barra e a frase de andamento (gui.py:1078-1082)."""
    state.progress_pct = data.get("pct", 0)
    state.status_text = data.get("msg", "")


def apply_complete(state: ScanState, data: dict[str, Any]) -> None:
    """Aplica o SCAN_COMPLETE: guarda os registros, mostra o resumo e zera a ordem (gui.py:1084-1102)."""
    results = data.get("results", [])
    status_text = summary.summary_text(results)  # antes de guardar: resultado torto não fica no estado
    state.results = results
    state.progress_pct = 100
    state.status_text = status_text
    state.sort_column = None
    state.sort_descending = False
    state.phase = PHASE_DONE
    state.rev += 1


def apply_error(state: ScanState, data: dict[str, Any]) -> None:
    """Aplica o SCAN_ERROR: a frase e o aviso de erro com os textos do legado (gui.py:1104-1108)."""
    err = data.get("error", UNKNOWN_ERROR)
    state.phase = PHASE_ERROR
    state.status_text = summary.scan_error_text(err)
    text = f"Não foi possível completar a varredura:\n{err}"
    state.notice = make_notice(LEVEL_ERROR, TITLE_SCAN_ERROR, text)


def apply_scan_ended(state: ScanState) -> None:
    """Solta a marca no fim da thread da varredura; fase que ficou em "scanning" volta para ociosa."""
    state.busy = False
    if state.phase == PHASE_SCANNING:
        state.phase = PHASE_IDLE
        state.status_text = STATUS_READY


def apply_insert_started(state: ScanState, count: int) -> None:
    """Prepara o estado para uma inclusão aceita (gui.py:757-758)."""
    state.busy = True
    state.inserting = True
    state.status_text = f"Inserindo {count} linhas na planilha..."


def apply_insert_result(state: ScanState, payload: dict[str, Any]) -> None:
    """Aplica o resultado da inclusão: aviso, frase e atualização otimista da tabela (gui.py:1111-1135)."""
    count = payload.get("count", 0)
    msg = payload.get("msg", "")
    if payload.get("success", False):
        text = (
            f"Sucesso! {count} pasta(s) foram adicionadas à planilha com status 'AutoLogagem'.\n\n"
            "O fluxo de gravação automática já pode iniciar o arquivamento dessas pastas!"
        )
        state.notice = make_notice(LEVEL_OK, TITLE_INSERT_DONE, text)
        state.status_text = summary.insert_done_text(count)
        summary.mark_inserted(state.results)
    else:
        text = f"Falha ao adicionar linhas na planilha:\n\n{msg}"
        state.notice = make_notice(LEVEL_ERROR, TITLE_INSERT_ERROR, text)
        state.status_text = summary.insert_failed_text(msg)


def apply_insert_ended(state: ScanState) -> None:
    """Fecha a inclusão: solta a marca e soma a revisão (a tabela pode ter mudado)."""
    state.busy = False
    state.inserting = False
    state.rev += 1

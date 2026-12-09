"""Execução de uma varredura do começo ao fim, com os eventos que a tela do legado recebia (gui.py:679-741).

Ordem preservada: lê a planilha, cria o cliente P5, varre, publica SCAN_COMPLETE e SEMPRE fecha o cliente;
qualquer falha vira uma linha de erro no log e o evento SCAN_ERROR. Quem chama cuida da thread e da tela.
"""

from __future__ import annotations

import functools
from collections.abc import Callable
from typing import Any

from storio_archiver.scanner.journal import ScanLog
from storio_archiver.scanner.service import FolderScanner

EVENT_PROGRESS = "SCAN_PROGRESS"
EVENT_COMPLETE = "SCAN_COMPLETE"
EVENT_ERROR = "SCAN_ERROR"

EventCallback = Callable[[str, dict[str, Any]], None]


def _emit_progress(event_callback: EventCallback, pct: int, max_pct: int, msg: str) -> None:
    """Transforma o aviso de progresso do scanner no evento SCAN_PROGRESS (só pct e msg, como a tela)."""
    event_callback(EVENT_PROGRESS, {"pct": pct, "msg": msg})


def _close_quietly(writer: Any, log: ScanLog) -> None:
    """Fecha o cliente P5; falha ao fechar é ignorada (o legado engolia a exceção), mas fica no log."""
    try:
        writer.close()
    except Exception as exc:
        dev = f"erro={type(exc).__name__}: {exc}"
        log.extra("debug", "Falha ao fechar o cliente P5 da varredura.", dev, code="SCAN-CLOSE-FAIL")


def run_scan(
    text_input: str,
    expand_subdirs: bool,
    event_callback: EventCallback,
    *,
    read_sheet: Callable[[], Any],
    writer_factory: Callable[[], Any],
    scanner_cls: Callable[..., Any] = FolderScanner,
) -> bool:
    """Roda uma varredura e publica SCAN_PROGRESS, SCAN_COMPLETE ou SCAN_ERROR; False se o texto é vazio."""
    text_input = text_input.strip()
    if not text_input:
        return False  # a tela do legado avisava "Entrada Vazia" e não iniciava nada
    log = ScanLog()
    try:
        df_sheet = read_sheet()
        writer = writer_factory()
        try:
            scanner = scanner_cls(writer=writer, dry_run=False)
            results = scanner.scan_and_compare(
                text_input,
                df_sheet=df_sheet,
                progress_callback=functools.partial(_emit_progress, event_callback),
                expand_subdirs=expand_subdirs,
            )
            event_callback(EVENT_COMPLETE, {"results": results})
        finally:
            _close_quietly(writer, log)
    except Exception as e:
        msg = f"Erro durante varredura e comparação: {e}"
        log.inherited("error", msg, f"exception={str(e)}", code="SCAN-RUN-FAIL")
        event_callback(EVENT_ERROR, {"error": str(e)})
    return True

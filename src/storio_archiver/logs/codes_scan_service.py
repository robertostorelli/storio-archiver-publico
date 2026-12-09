"""Códigos estáveis de log do serviço de varredura e inclusão (SVC-SCAN-*, SVC-INSERT-*, SVC-EXPORT-*)."""

from __future__ import annotations


def _info(level: str, pt: str, en: str) -> dict[str, str]:
    """Monta a ficha de um código (mesmo formato de logs/codes.py)."""
    return {"level": level, "pt": pt, "en": en}


SCAN_SERVICE_CODES: dict[str, dict[str, str]] = {
    "SVC-EXPORT-CSV": _info("SUCCESS", "CSV da varredura exportado.", "Scan CSV exported."),
    "SVC-EXPORT-FAIL": _info("ERROR", "Falha ao exportar o CSV da varredura.", "Scan CSV export failed."),
    "SVC-INSERT-CRASH": _info("ERROR", "A inclusão na planilha quebrou.", "The sheet insertion crashed."),
    "SVC-INSERT-DONE": _info("SUCCESS", "Linhas incluídas na planilha.", "Rows added to the sheet."),
    "SVC-INSERT-FAIL": _info("WARNING", "A planilha recusou a inclusão.", "The sheet refused the rows."),
    "SVC-INSERT-START": _info("INFO", "Inclusão na planilha iniciada.", "Sheet insertion started."),
    "SVC-SCAN-CRASH": _info("ERROR", "A varredura quebrou com erro inesperado.", "The scan crashed."),
    "SVC-SCAN-END": _info("DEBUG", "Thread da varredura terminou.", "Scan thread finished."),
    "SVC-SCAN-START": _info("INFO", "Varredura iniciada pela tela.", "Scan started from the screen."),
    "SVC-SCAN-WATCH-FAIL": _info(
        "WARNING", "Falha ao avisar o estado da planilha.", "Failed to report the sheet state."
    ),
}

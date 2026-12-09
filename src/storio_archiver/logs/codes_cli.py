"""Códigos estáveis de log da linha de comando (CLI-*) e das fábricas do app, somados em codes.py."""

from __future__ import annotations


def _info(level: str, pt: str, en: str) -> dict[str, str]:
    """Monta a ficha de um código (mesmo formato de logs/codes.py)."""
    return {"level": level, "pt": pt, "en": en}


CLI_CODES: dict[str, dict[str, str]] = {
    "APP-FACTORIES": _info("DEBUG", "Fábricas do app montadas.", "App factories built."),
    "APP-FACTORY-FLOW": _info("DEBUG", "Dependências do fluxo montadas.", "Flow dependencies built."),
    "APP-FACTORY-READER": _info("DEBUG", "Leitor da planilha criado.", "Sheet reader created."),
    "APP-FACTORY-SCANNER": _info("DEBUG", "Varredura criada.", "Scanner created."),
    "APP-FACTORY-WRITER": _info("DEBUG", "Cliente P5 criado.", "P5 client created."),
    "CLI-END": _info("DEBUG", "Modo de terminal encerrado.", "Terminal mode ended."),
    "CLI-ERROR": _info("ERROR", "Erro inesperado na linha de comando.", "Unexpected command line error."),
    "CLI-FLOW": _info("DEBUG", "Etapa: fluxo de gravação pela CLI.", "Step: archive flow from the CLI."),
    "CLI-FLOW-CRASH": _info("ERROR", "O fluxo quebrou com erro inesperado.", "The flow crashed."),
    "CLI-FLOW-END": _info("DEBUG", "Fluxo da CLI terminou.", "CLI flow finished."),
    "CLI-FLOW-MODE": _info("DEBUG", "Modo do fluxo decidido pelos argumentos.", "Flow mode resolved."),
    "CLI-FLOW-START": _info("INFO", "Fluxo de gravação iniciado pela CLI.", "Archive flow started (CLI)."),
    "CLI-INTERRUPTED": _info("WARNING", "CLI encerrada por Ctrl+C.", "CLI ended by Ctrl+C."),
    "CLI-MODE": _info("DEBUG", "Modo de terminal escolhido.", "Terminal mode chosen."),
    "CLI-SCAN": _info("DEBUG", "Etapa: varredura pela CLI.", "Step: scan from the CLI."),
    "CLI-SCAN-AUTO-ADD": _info("DEBUG", "Inclusão automática na planilha.", "Automatic sheet insertion."),
    "CLI-SCAN-MODE": _info("DEBUG", "Modo da varredura decidido.", "Scan mode resolved."),
    "CLI-SCAN-TABLE": _info("DEBUG", "Tabela da varredura mostrada.", "Scan table shown."),
    "CLI-SIGNAL-SKIP": _info("DEBUG", "Tratador de Ctrl+C não instalado.", "Ctrl+C handler not installed."),
    "CLI-STOP-REQUESTED": _info("WARNING", "Parada pedida por Ctrl+C.", "Stop requested with Ctrl+C."),
}

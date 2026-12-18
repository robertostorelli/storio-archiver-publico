"""Códigos estáveis de log dos serviços do fluxo (SVC-*) e do encerramento do app, somados em codes.py."""

from __future__ import annotations


def _info(level: str, pt: str, en: str) -> dict[str, str]:
    """Monta a ficha de um código (mesmo formato de logs/codes.py)."""
    return {"level": level, "pt": pt, "en": en}


SERVICES_CODES: dict[str, dict[str, str]] = {
    "APP-CLOSE-ASKED": _info(
        "INFO", "Fechar a janela com gravação pediu confirmação.", "Closing with a running flow asked."
    ),
    "APP-CLOSE-WITH-FLOW": _info(
        "WARNING", "App encerrado com gravação em andamento.", "App closed with a running flow."
    ),
    "SVC-AUTOSTART": _info("SUCCESS", "Início automático pelo agendador.", "Automatic start (scheduler)."),
    "SVC-AUTOSTART-SKIP": _info(
        "WARNING", "Início automático pulado: sem config.ini.", "Automatic start skipped: no config.ini."
    ),
    "SVC-AWAKE-FAIL": _info(
        "WARNING", "Falha ao manter o computador acordado.", "Could not keep the computer awake."
    ),
    "SVC-FLOW-ABORT": _info("ERROR", "O fluxo foi interrompido à força.", "The flow was aborted."),
    "SVC-FLOW-CRASH": _info("ERROR", "O fluxo quebrou com erro inesperado.", "The flow crashed."),
    "SVC-FLOW-END": _info("DEBUG", "Thread do fluxo terminou.", "Flow thread ended."),
    "SVC-FLOW-EVENT-FAIL": _info(
        "ERROR", "Um evento do fluxo não pôde ser aplicado.", "A flow event could not be applied."
    ),
    "SVC-FLOW-READONLY-ACCEPTED": _info(
        "WARNING",
        "Gravação real aceita com a planilha em somente leitura.",
        "Live run accepted with a read-only sheet.",
    ),
    "SVC-FLOW-START": _info("INFO", "Fluxo de gravação iniciado.", "Archive flow started."),
    "SVC-FLOW-STOP": _info("WARNING", "Parada do fluxo pedida.", "Flow stop requested."),
    "SVC-SCHED-ARM": _info(
        "INFO", "Gravação programada pela tela (agendador).", "Recording scheduled from the screen."
    ),
    "SVC-SCHED-CANCEL": _info(
        "WARNING", "Gravação programada cancelada pela tela.", "Scheduled recording cancelled."
    ),
    "SVC-SCHED-RUN-NOW": _info(
        "WARNING",
        "Agendador desligado com gravação programada: segue agora.",
        "Scheduler turned off while armed: recording now.",
    ),
    "SVC-SCHED-SAVE-ONLY": _info(
        "INFO", "Agendador salvo sem programar a gravação.", "Scheduler saved without scheduling."
    ),
    "SVC-SNAPSHOT-FAIL": _info(
        "ERROR", "Uma parte do retrato do app falhou.", "A part of the app snapshot failed."
    ),
}

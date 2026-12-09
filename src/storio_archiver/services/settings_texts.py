"""Textos herdados de gui.py que as configurações e o Monitor P5 mostram e registram."""

from __future__ import annotations

from typing import Protocol

SSH_OFF_TEXT = "Inativa (Local / AWSock)"  # gui.py:219
LOGADO_ON = "'Processar', 'AutoLogagem' e 'Logado'"  # gui.py:887
LOGADO_OFF = "'Processar' e 'AutoLogagem'"
INVALID_TIME_NOTE = "[CONFIG] Horário inválido fornecido para o agendador."  # gui.py:907


class SshSettingsLike(Protocol):
    """O que o texto da conexão SSH lê da configuração (config.model.Settings atende)."""

    use_ssh: bool
    ssh_user: str
    ssh_host: str


def ssh_text(settings: SshSettingsLike) -> str:
    """Devolve o texto da conexão SSH como o cartão do legado (gui.py:219)."""
    if settings.use_ssh:
        return f"Ativa ({settings.ssh_user}@{settings.ssh_host})"
    return SSH_OFF_TEXT


def processar_logado_note(enabled: bool) -> str:
    """Monta a linha [CONFIG] do "Processar Logado" (gui.py:884-888)."""
    statuses = LOGADO_ON if enabled else LOGADO_OFF
    return f"[CONFIG] Opção 'Processar Logado' alterada para: {enabled}. Status considerados: {statuses}."


def scheduler_toggle_note(enabled: bool, start: str, end: str) -> str:
    """Monta a linha [CONFIG] de ligar ou desligar o agendador (gui.py:890-894)."""
    return f"[CONFIG] Agendador {'Ativado' if enabled else 'Desativado'}. Janela: {start} às {end}."


def scheduler_saved_note(enabled: bool, start: str, end: str) -> str:
    """Monta a linha [CONFIG] de salvar o horário do agendador (gui.py:899-905)."""
    return f"[CONFIG] Horário do Agendador salvo no config.ini: {start} às {end} (Ativo: {enabled})."

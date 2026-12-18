"""Ajustes nas linhas de bibliotecas de terceiros antes de irem para os arquivos de log."""

from __future__ import annotations

import logging

SSH_DROP_CODE = "LOG-SSH-IDLE"
SSH_DROP_TEXT = (
    "O servidor SSH fechou a conexão que estava parada. O app abre outra sozinho na próxima consulta; "
    "a gravação não é afetada."
)
_DROP_MARKERS: tuple[str, ...] = ("Socket exception", "10054", "Connection reset", "EOF in transport thread")


class SshDropFilter(logging.Filter):
    """Troca o ERROR do paramiko por queda de conexão ociosa por um WARNING que explica o que houve."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Reescreve a linha quando é queda de socket do paramiko; nunca descarta nada."""
        if not record.name.startswith("paramiko") or record.levelno < logging.ERROR:
            return True
        original = record.getMessage()
        if not any(marker in original for marker in _DROP_MARKERS):
            return True
        record.msg, record.args = SSH_DROP_TEXT, ()
        record.levelno, record.levelname = logging.WARNING, "WARNING"
        record.code = SSH_DROP_CODE
        record.dev = f"paramiko={original}"
        return True

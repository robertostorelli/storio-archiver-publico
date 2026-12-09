"""Estados da conexão SSH e da gravação, com os mesmos nomes e textos do legado."""

from __future__ import annotations

from enum import Enum


class SSHState(Enum):
    """Estado da conexão SSH com o servidor do P5 (lto_writer.py:13)."""

    DISCONNECTED = "Desconectado"
    CONNECTING = "Conectando"
    CONNECTED_USER = "Conectado (Usuário Comum)"
    CONNECTED_ROOT = "Conectado (ROOT)"


class LTOJobState(Enum):
    """Etapa da gravação em fita em que o cliente P5 está (lto_writer.py:19)."""

    IDLE = "Ocioso"
    CHECKING_CONNECTION = "Verificando Conexão P5"
    CHECKING_SPACE = "Verificando Espaço em Fita"
    SUBMITTING = "Submetendo Gravação"
    MONITORING = "Monitorando Gravação"
    COMPLETED = "Concluído"
    ERROR = "Erro"

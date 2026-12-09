"""Textos de status da planilha, exatamente como o legado grava e compara."""

from __future__ import annotations

# Gravados na coluna "Status" pelo fluxo (main.py e lto_writer.py do legado).
PROCESSANDO = "Processando"
CONCLUIDO = "Concluido"
CONCLUIDO_COM_ALERTA = "Concluido com Alerta"
ERRO = "Erro"
ERRO_CAMINHO_INVALIDO = "erro"  # em minúsculas: caminho vazio ou inválido (main.py:288)
ESTADO_NAO_IDENTIFICADO = "Estado não identificado"
# Gravado pela inclusão de pastas vindas da varredura (spreadsheet_reader.py:274).
AUTOLOGAGEM = "AutoLogagem"

WRITTEN_STATUSES: tuple[str, ...] = (
    PROCESSANDO,
    CONCLUIDO,
    CONCLUIDO_COM_ALERTA,
    ERRO,
    ERRO_CAMINHO_INVALIDO,
    ESTADO_NAO_IDENTIFICADO,
    AUTOLOGAGEM,
)

# Alvos do fluxo: a célula é comparada depois de strip().lower() (main.py:228-232 e 296-298).
TARGET_PROCESSAR = "processar"
TARGET_AUTOLOGAGEM = "autologagem"
TARGET_LOGADO = "logado"
BASE_TARGETS: tuple[str, ...] = (TARGET_PROCESSAR, TARGET_AUTOLOGAGEM)


def target_statuses(processar_logado: bool) -> list[str]:
    """Devolve os status que o fluxo processa; "logado" só entra com "Processar Logado" ligado."""
    targets = list(BASE_TARGETS)
    if processar_logado:
        targets.append(TARGET_LOGADO)
    return targets

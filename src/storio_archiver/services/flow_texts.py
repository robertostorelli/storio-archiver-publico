"""Textos e constantes do estado do fluxo, herdados de legado/Bufalos/src/gui.py (a linha vem citada)."""

from __future__ import annotations

PHASE_IDLE = "idle"
PHASE_PREPARING = "preparing"
PHASE_RUNNING = "running"
PHASE_WAITING = "waiting"

STEP_CONNECTION = "conexao"
STEP_SHEET = "planilha"
STEP_LOCAL = "leitura_local"
STEP_TAPE = "fita"
STEP_SUBMIT = "envio"
STEP_RECORDING = "gravando"
STEP_DONE = "conclusao"
STEPS: tuple[str, ...] = (
    STEP_CONNECTION,
    STEP_SHEET,
    STEP_LOCAL,
    STEP_TAPE,
    STEP_SUBMIT,
    STEP_RECORDING,
    STEP_DONE,
)

WAIT_OUTSIDE = "outside"
WAIT_PAUSED = "paused"
WAIT_IDLE = "idle"
WAIT_RETRY = "retry"

LEVEL_OK = "ok"
LEVEL_ALERT = "alerta"
LEVEL_ERROR = "erro"
LEVEL_INFO = "info"
LEVEL_STOPPED = "parado"

TITLE_IDLE = "Item Atual: Nenhum em execução"  # gui.py:276
TITLE_ITEM = "Item Atual: {name}"  # gui.py:990
TITLE_SCHEDULER = "Item Atual: Agendador Ativo (Monitoramento 24/7)"  # gui.py:1046
STATUS_IDLE = "Aguardando início do processo..."  # gui.py:279
STATUS_ITEM = "Item {index} de {total} sendo processado..."  # gui.py:991
STATUS_SCANNING = "Escaneando pasta local: {files} arquivos encontrados..."  # gui.py:1002
STATUS_JOB = "Arquivamento P5 iniciado. Monitorando Job: {job_id}"  # gui.py:1006
STATUS_PROGRESS = "Gravando para fita: {pct}% concluído (Decorridos: {elapsed}s)"  # gui.py:1017
STATUS_FINISHED = "Processamento finalizado."  # gui.py:1074
OVERALL_TEXT = "{done} / {total} ({pct}%)"  # gui.py:289, 985, 995 e 1034
OVERALL_IDLE = "0 / 0 (0%)"  # gui.py:289
SIZE_IDLE = "-- / --"  # gui.py:293
SIZE_TEXT = "{size} / {files} arq"  # gui.py:1001
SPEED_IDLE = "0.0 MB/s"  # gui.py:297
SPEED_TEXT = "{speed:.1f} MB/s"  # gui.py:1015
SPEED_WAITING = "Em Espera (Agendado)"  # gui.py:1055
ETA_IDLE = "Aguardando..."  # gui.py:301
ETA_DONE = "Finalizado"  # gui.py:1026
ETA_WAITING = "Início/Checagem às {start}"  # gui.py:1056
STATUS_TAPE_WAIT = (  # novo: o P5 pede fita ("Volumes required" no relatório do job)
    "P5 aguardando fita gravável do pool {pool} há {minutes} min (drive: {drive}; fita no drive: {volume}). "
    "Coloque uma fita desse pool no drive ou resolva o pedido no P5."
)
SPEED_TAPE_WAIT = "Parado: sem fita"
ETA_TAPE_WAIT = "Aguardando fita do pool {pool}"
STATUS_DRIVE_BUSY = (  # novo: "Cannot obtain stream" no relatório do job
    "P5 aguardando drive livre para o pool {pool} há {minutes} min "
    "(drive: {drive}; fita no drive: {volume}). "
    "Todos os drives estão em uso: veja no P5 qual trabalho está usando o drive."
)
SPEED_DRIVE_BUSY = "Parado: drive ocupado"
ETA_DRIVE_BUSY = "Aguardando drive livre"
INFERRED_LINE = "Item {index}: {name} (job {job_id})"

WAIT_START_DEFAULT = "21:00"  # gui.py:1037
WAIT_END_DEFAULT = "06:00"  # gui.py:1038
WAIT_TEXTS: dict[str, str] = {  # gui.py:1047-1054
    WAIT_PAUSED: "Horário limite ({end}) atingido. Aguardando retomada às {start}... ({now})",
    WAIT_IDLE: "Fila concluída ou vazia. Agendador ativo: vigiando planilha na janela {start}-{end} ({now}).",
    WAIT_RETRY: "Falha temporária de conexão/leitura. Agendador tentará reconectar em 5 minutos... ({now})",
    WAIT_OUTSIDE: "Fora da janela de gravação ({start} às {end}). Aguardando início às {start}... ({now})",
}

# Começo da mensagem do evento LOG -> passo (textos do legado, congelados pelos testes golden do M1).
LOG_STEPS: tuple[tuple[str, str], ...] = (
    ("Validando conectividade com o servidor Archiware P5...", STEP_CONNECTION),
    ("Lendo dados da planilha Google Sheets...", STEP_SHEET),
    ("Escaneando arquivos locais...", STEP_LOCAL),
    ("Validando espaço e status da fita no P5...", STEP_TAPE),
    ("Submetendo gravação ao plano Archiware P5...", STEP_SUBMIT),
)

ITEM_OK_STATUSES: tuple[str, ...] = ("Concluido", "Concluido com Alerta")  # gui.py:1028
ITEM_ALERT_STATUS = "Concluido com Alerta"

RESULT_SUCCESS = "success"
RESULT_NO_WORK = "no_work"
RESULT_STOPPED = "stopped"
RESULT_CRITICAL = "critical_error"
TITLE_SUCCESS = "Processo concluído"  # gui.py:1066 (só a primeira letra maiúscula, como pede a marca)
TEXT_SUCCESS = (
    "Gravação concluída com sucesso!\n\nItens arquivados: {success}\nErros encontrados: {errors}"  # 1066
)
TITLE_NO_WORK = "Sem pendências"  # gui.py:1069
TEXT_NO_WORK = "Não há nenhuma pasta ou arquivo pendente na planilha com status {status_desc}."  # 1069
STATUS_DESC_LOGADO = "'Processar', 'AutoLogagem' ou 'Logado'"  # gui.py:1068
STATUS_DESC_DEFAULT = "'Processar' ou 'AutoLogagem'"  # gui.py:1068
TITLE_STOPPED = "Gravação parada"
TEXT_STOPPED = "A gravação foi parada a pedido.\n\nItens arquivados: {success}\nErros encontrados: {errors}"
TITLE_CRITICAL = "Erro crítico"  # gui.py:1071
TEXT_CRITICAL = (
    "Ocorreu um erro impeditivo no processo.\n\n"
    "Itens salvos com sucesso: {success}\nItens com erro: {errors}"  # gui.py:1071
)

STOP_AFTER_ITEM = "Vai parar depois deste item."
STOP_SAFE_POINT = "Parando no próximo ponto seguro..."
STOP_REASON = "pedido pela tela ({origin})"
AWAKE_REASON = "gravação em andamento"
CRASH_MESSAGE = "Erro inesperado no fluxo principal da GUI: {error}"  # gui.py:951
CRASH_DETAIL = "exception={error}"  # gui.py:951
AUTOSTART_MESSAGE = (  # gui.py:81
    "[AGENDADOR 24/7] O agendador está ATIVO. O sistema entrou automaticamente em modo de vigilância e "
    "gravação LTO sem necessidade de clicar em 'Iniciar Gravação Real'."
)

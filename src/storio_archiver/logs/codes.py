"""Catálogo dos códigos estáveis de log (ex.: APP-START), com nível e descrição em dois idiomas."""

from __future__ import annotations

from typing import TypedDict

from storio_archiver.logs.codes_archive import ARCHIVE_CODES
from storio_archiver.logs.codes_cli import CLI_CODES
from storio_archiver.logs.codes_scan_service import SCAN_SERVICE_CODES
from storio_archiver.logs.codes_scanner import SCANNER_CODES
from storio_archiver.logs.codes_services import SERVICES_CODES
from storio_archiver.logs.codes_settings import SETTINGS_CODES
from storio_archiver.logs.codes_web import WEB_CODES


class CodeInfo(TypedDict):
    """Ficha de um código de log: nível usual e descrição em português e em inglês."""

    level: str
    pt: str
    en: str


def _info(level: str, pt: str, en: str) -> CodeInfo:
    """Monta a ficha de um código do catálogo."""
    return {"level": level, "pt": pt, "en": en}


CODES: dict[str, CodeInfo] = {
    "APP-START": _info("INFO", "O app foi aberto.", "The app started."),
    "APP-STOP": _info("INFO", "O app foi encerrado.", "The app stopped."),
    "APP-ERROR": _info("ERROR", "Erro inesperado no app.", "Unexpected app error."),
    "APP-UNCAUGHT": _info(
        "CRITICAL",
        "Exceção sem tratamento (o app pode ter caído).",
        "Unhandled exception (the app may have crashed).",
    ),
    "APP-PREV-UNCLEAN": _info(
        "WARNING",
        "A sessão anterior não terminou normalmente (queda, fechamento forçado ou desligamento).",
        "The previous session did not end normally (crash, forced close or shutdown).",
    ),
    "APP-PREV-CRASH": _info(
        "ERROR",
        "Falha nativa registrada na sessão anterior.",
        "Native crash recorded in the previous session.",
    ),
    "APP-ALIVE": _info(
        "DEBUG", "Sinal de vida do app (a cada 5 minutos).", "App alive signal (every 5 minutes)."
    ),
    "APP-WINDOW": _info("DEBUG", "Evento da janela própria.", "App window event."),
    "APP-INSTANCE-BUSY": _info(
        "WARNING",
        "Já existe uma instância aberta para esta pasta de dados.",
        "Another instance is already running for this data folder.",
    ),
    "CONFIG-LOADED": _info("INFO", "Configuração lida.", "Configuration loaded."),
    "CONFIG-MISSING": _info(
        "WARNING", "O arquivo config.ini não foi encontrado.", "The config.ini file was not found."
    ),
    "CONFIG-INVALID": _info(
        "WARNING",
        "Um valor do config.ini é inválido; o padrão foi usado.",
        "A config.ini value is invalid; the default was used.",
    ),
    "CONFIG-CHANGED": _info("INFO", "Configuração alterada.", "Configuration changed."),
    "CONFIG-UNREADABLE": _info(
        "WARNING", "O config.ini não pôde ser lido; valem os padrões.", "config.ini could not be read."
    ),
    "LOG-LEVEL-CHANGED": _info(
        "INFO", "Nível de log de um destino alterado.", "Log level of a destination changed."
    ),
    "LOG-ROTATE-FAIL": _info(
        "WARNING",
        "Não foi possível girar um arquivo de log; a gravação continua no mesmo arquivo.",
        "A log file could not be rotated; writing continues in the same file.",
    ),
    "LOG-WRITE-FAIL": _info(
        "WARNING",
        "Não foi possível gravar em um arquivo de log; as linhas deste destino estão sendo perdidas.",
        "A log file could not be written; lines for this destination are being lost.",
    ),
    "LOG-SETUP-WARN": _info("WARNING", "Problema ao montar o log.", "Problem while setting up logging."),
    "P5-BATCH": _info("DEBUG", "Lote Tcl executado no nsdchat.", "Tcl batch run on nsdchat."),
    "P5-BATCH-NOTE-FAIL": _info("DEBUG", "O registro do lote falhou.", "Batch logging failed."),
    "P5-BATCH-SIMULATED": _info("DEBUG", "Lote não enviado (simulação).", "Batch not sent (simulation)."),
    "P5-COMPLETION-CHECK": _info("INFO", "Consultando a conclusão do job.", "Fetching job completion."),
    "P5-COMPLETION-CODE": _info("INFO", "Código de conclusão recebido.", "Completion code received."),
    "P5-COMPLETION-FAILURE": _info("ERROR", "O job terminou com falha.", "The job failed."),
    "P5-COMPLETION-PARSE": _info("DEBUG", "Linha lida como conclusão.", "Line read as completion."),
    "P5-COMPLETION-QUERY-FAIL": _info("ERROR", "Consulta da conclusão falhou.", "Completion query failed."),
    "P5-COMPLETION-SUCCESS": _info("SUCCESS", "O job terminou com sucesso.", "The job succeeded."),
    "P5-COMPLETION-UNKNOWN": _info("ERROR", "Conclusão não identificada.", "Unrecognized completion."),
    "P5-COMPLETION-WARNING": _info("WARNING", "O job terminou com alertas.", "Job ended with warnings."),
    "P5-CONN-FAIL": _info("ERROR", "O servidor P5 não respondeu.", "The P5 server did not answer."),
    "P5-CONN-OK": _info("SUCCESS", "Conectado ao servidor P5.", "Connected to the P5 server."),
    "P5-CONN-PARSE": _info("DEBUG", "Linha lida como endereço do servidor.", "Line read as server address."),
    "P5-CONN-SIMULATED": _info("INFO", "Verificação de conexão simulada.", "Simulated connection check."),
    "P5-LOCAL-EXCEPTION": _info("ERROR", "Exceção ao executar o nsdchat local.", "Local nsdchat raised."),
    "P5-LOCAL-EXIT-ERROR": _info("ERROR", "O nsdchat local saiu com erro.", "Local nsdchat exit error."),
    "P5-LOCAL-RUN": _info("DEBUG", "Executando o nsdchat local.", "Running local nsdchat."),
    "P5-MON-CYCLE": _info("DEBUG", "Telemetria do ciclo calculada.", "Cycle telemetry computed."),
    "P5-MON-DONE": _info("INFO", "O job chegou ao estado final.", "The job reached a final state."),
    "P5-MON-PARSE": _info("TRACE", "Linha de telemetria interpretada.", "Telemetry line parsed."),
    "P5-MON-DRIVE-BUSY": _info(
        "WARNING", "P5 parado: drives do pool em uso.", "P5 stalled: pool drives in use."
    ),
    "P5-MON-RUNNING": _info("INFO", "Job gravando (aviso periódico).", "Job writing (periodic notice)."),
    "P5-MON-SIM-DONE": _info("SUCCESS", "Gravação simulada concluída.", "Simulated write finished."),
    "P5-MON-SIM-PROGRESS": _info("INFO", "Progresso da gravação simulada.", "Simulated write progress."),
    "P5-MON-SIM-START": _info("INFO", "Gravação simulada iniciada.", "Simulated write started."),
    "P5-MON-START": _info("INFO", "Monitoramento do job iniciado.", "Job monitoring started."),
    "P5-MON-STOPPED": _info("WARNING", "Job parado ou cancelado no P5.", "Job stopped or canceled in P5."),
    "P5-MON-TAPE-OK": _info(
        "INFO", "P5 voltou a gravar depois de parado.", "P5 writing again after stalling."
    ),
    "P5-MON-TAPE-WAIT": _info(
        "WARNING", "P5 parado pedindo fita gravável.", "P5 stalled asking for a writable tape."
    ),
    "P5-MON-TELEMETRY-FAIL": _info("WARNING", "Falha ao ler a telemetria.", "Telemetry read failed."),
    "P5-MON-UNKNOWN": _info("INFO", "Job em inicialização no P5.", "Job initializing in P5."),
    "P5-MON-UNKNOWN-LIMIT": _info("ERROR", "Job preso em estado desconhecido.", "Job stuck as unknown."),
    "P5-MON-WAITING": _info("INFO", "Job na fila, aguardando fita.", "Job queued, waiting for tape."),
    "P5-NSDCHAT-FALLBACK": _info("WARNING", "nsdchat local não encontrado.", "Local nsdchat not found."),
    "P5-NSDCHAT-FOUND": _info("INFO", "Executável nsdchat encontrado.", "nsdchat executable found."),
    "P5-NSDCHAT-PROBE": _info("TRACE", "Caminho do nsdchat testado.", "nsdchat path tested."),
    "P5-OUTPUT-CLEAN": _info("TRACE", "Prompts removidos da saída.", "Prompts removed from output."),
    "P5-PATH-CONVERTED": _info("DEBUG", "Caminho convertido para o P5.", "Path converted for P5."),
    "P5-PATH-KEPT": _info("DEBUG", "Caminho sem unidade mantido.", "Path without drive kept."),
    "P5-STATE-JOB": _info("DEBUG", "A etapa da gravação mudou.", "The write stage changed."),
    "P5-STEP": _info("DEBUG", "Início ou fim de uma etapa do P5.", "Start or end of a P5 step."),
    "P5-SUBMIT-FAIL": _info("ERROR", "Falha ao enviar a submissão.", "Failed to send the submission."),
    "P5-SUBMIT-JOBID-FALLBACK": _info("WARNING", "Job ID deduzido por regex.", "Job ID inferred by regex."),
    "P5-SUBMIT-NO-JOBID": _info("ERROR", "Submissão sem Job ID válido.", "Submission gave no Job ID."),
    "P5-SUBMIT-OK": _info("SUCCESS", "Job de arquivamento submetido.", "Archive job submitted."),
    "P5-SUBMIT-OK-INFERRED": _info("SUCCESS", "Job identificado na resposta.", "Job found in the answer."),
    "P5-SUBMIT-PARSE": _info("DEBUG", "Linha lida como Job ID.", "Line read as Job ID."),
    "P5-SUBMIT-SIMULATED": _info("INFO", "Submissão simulada.", "Simulated submission."),
    "P5-TAPE-NO-POOL": _info("INFO", "Plano sem pool; o P5 escolhe a mídia.", "No pool; P5 picks media."),
    "P5-TAPE-NO-SPACE": _info("ERROR", "Espaço insuficiente no pool.", "Not enough space in the pool."),
    "P5-TAPE-OK": _info("SUCCESS", "Fita e espaço verificados.", "Tape and space checked."),
    "P5-TAPE-PARSE": _info("DEBUG", "Campos lidos da lista do pool.", "Fields read from the pool list."),
    "P5-TAPE-POOL-DISABLED": _info("ERROR", "Pool desabilitado no P5.", "Pool disabled in P5."),
    "P5-TAPE-QUERY-FAIL": _info("WARNING", "Consulta do pool falhou.", "Pool query failed."),
    "P5-TAPE-SIMULATED": _info("INFO", "Checagem de fita simulada.", "Simulated tape check."),
    "P5-TRANSCRIPT-BATCH": _info("DEBUG", "Lote enviado e resposta crua.", "Batch sent and raw answer."),
    "P5-TRANSCRIPT-SAME": _info("DEBUG", "Ciclo do monitor sem mudança.", "Monitor cycle unchanged."),
    "P5-TRANSCRIPT-SIMULATED": _info("DEBUG", "Lote simulado, não enviado.", "Simulated batch, not sent."),
    "SHEETS-API-FAIL": _info("DEBUG", "Chamada à planilha falhou.", "Spreadsheet call failed."),
    "SHEETS-API-OK": _info("DEBUG", "Chamada à planilha concluída.", "Spreadsheet call finished."),
    "SHEETS-APPEND-FAIL": _info(
        "ERROR", "Falha ao incluir linhas na planilha.", "Failed to add rows to the sheet."
    ),
    "SHEETS-APPEND-FITS": _info(
        "DEBUG", "O grid já comporta as linhas novas.", "The grid already fits the new rows."
    ),
    "SHEETS-APPEND-GROW": _info("INFO", "Grid da planilha aumentado.", "Spreadsheet grid expanded."),
    "SHEETS-APPEND-NO-AUTH": _info(
        "ERROR", "Inclusão sem autenticação.", "Row insertion while not signed in."
    ),
    "SHEETS-APPEND-OK": _info("SUCCESS", "Linhas incluídas na planilha.", "Rows added to the spreadsheet."),
    "SHEETS-APPEND-ROW": _info("TRACE", "Linha montada para inclusão.", "Row built for insertion."),
    "SHEETS-APPEND-START": _info(
        "INFO", "Gravando linhas novas na planilha.", "Writing new rows to the sheet."
    ),
    "SHEETS-AUTH-FAIL": _info(
        "ERROR", "Falha ao autenticar ou abrir a planilha.", "Sign-in or sheet opening failed."
    ),
    "SHEETS-AUTH-FILE-MISSING": _info(
        "WARNING", "Arquivo de credenciais não existe.", "Credentials file is missing."
    ),
    "SHEETS-AUTH-INTERACTIVE-OFF": _info(
        "WARNING", "Autenticação pelo navegador desativada.", "Browser sign-in disabled."
    ),
    "SHEETS-AUTH-NO-FILE": _info(
        "INFO", "Nenhum arquivo de credenciais configurado.", "No credentials file set."
    ),
    "SHEETS-AUTH-OAUTH-BROWSER-OK": _info(
        "SUCCESS", "OAuth pelo navegador concluído.", "Browser OAuth finished."
    ),
    "SHEETS-AUTH-OAUTH-FILE-OK": _info(
        "SUCCESS", "OAuth com o arquivo concluído.", "OAuth with the file finished."
    ),
    "SHEETS-AUTH-OK": _info("SUCCESS", "Aba da planilha aberta.", "Worksheet opened."),
    "SHEETS-AUTH-ROUTE": _info("DEBUG", "Via de autenticação usada.", "Sign-in route used."),
    "SHEETS-AUTH-SA": _info("INFO", "Carregando a conta de serviço.", "Loading the service account."),
    "SHEETS-AUTH-SA-FAIL": _info(
        "WARNING", "Conta de serviço falhou; tentando OAuth.", "Service account failed; trying OAuth."
    ),
    "SHEETS-AUTH-SA-OK": _info("SUCCESS", "Conta de serviço autenticada.", "Service account signed in."),
    "SHEETS-AUTH-START": _info("INFO", "Autenticação na planilha iniciada.", "Spreadsheet sign-in started."),
    "SHEETS-COLUMN-RESOLVED": _info("DEBUG", "Índice de coluna resolvido.", "Column index resolved."),
    "SHEETS-CSV-FAIL": _info("ERROR", "Leitura pública (CSV) falhou.", "Public (CSV) read failed."),
    "SHEETS-CSV-OK": _info(
        "SUCCESS", "Planilha lida pelo CSV público.", "Spreadsheet read from the public CSV."
    ),
    "SHEETS-CSV-START": _info("INFO", "Tentando a leitura pública (CSV).", "Trying the public (CSV) read."),
    "SHEETS-JOBID-FAIL": _info("ERROR", "Falha ao gravar o Job ID.", "Failed to write the Job ID."),
    "SHEETS-JOBID-NO-AUTH": _info(
        "WARNING", "Job ID não gravado: sem autenticação.", "Job ID not written: not signed in."
    ),
    "SHEETS-JOBID-OK": _info("SUCCESS", "Job ID gravado na planilha.", "Job ID written to the spreadsheet."),
    "SHEETS-NEXT-ROW-DEFAULT": _info("DEBUG", "Linha 2 usada sem procurar.", "Row 2 used without searching."),
    "SHEETS-NEXT-ROW-END": _info(
        "INFO", "Próxima linha livre no fim da tabela.", "Next free row is at the table end."
    ),
    "SHEETS-NEXT-ROW-FALLBACK": _info("WARNING", "Busca da linha livre falhou.", "Free row search failed."),
    "SHEETS-NEXT-ROW-GAP": _info(
        "INFO", "Linha livre achada no meio da tabela.", "Free row found inside the table."
    ),
    "SHEETS-READ-EMPTY": _info("WARNING", "A planilha está vazia.", "The spreadsheet is empty."),
    "SHEETS-READ-FAIL": _info(
        "ERROR", "Falha ao ler a planilha autenticada.", "Failed to read the signed-in sheet."
    ),
    "SHEETS-READ-OK": _info("SUCCESS", "Planilha lida.", "Spreadsheet read."),
    "SHEETS-READ-ONLY": _info("DEBUG", "Modo somente leitura mudou.", "Read-only mode changed."),
    "SHEETS-READ-ROWS": _info("DEBUG", "Quantidade de linhas lidas.", "Number of rows read."),
    "SHEETS-READ-START": _info("INFO", "Lendo a planilha.", "Reading the spreadsheet."),
    "SHEETS-STATUS-FAIL": _info("ERROR", "Falha ao gravar o status.", "Failed to write the status."),
    "SHEETS-STATUS-MATCH": _info(
        "DEBUG", "Linha escolhida pela busca do caminho.", "Row chosen by the path search."
    ),
    "SHEETS-STATUS-NO-AUTH": _info(
        "WARNING", "Status não gravado: sem autenticação.", "Status not written: not signed in."
    ),
    "SHEETS-STATUS-NOT-FOUND": _info(
        "WARNING", "Caminho não encontrado na planilha.", "Path not found in the sheet."
    ),
    "SHEETS-STATUS-OK": _info("SUCCESS", "Status gravado na planilha.", "Status written to the spreadsheet."),
    "SHEETS-STATUS-READ": _info("DEBUG", "Status atual da linha consultado.", "Current row status fetched."),
    "SHEETS-STATUS-READ-FAIL": _info(
        "WARNING", "Consulta do status da linha falhou.", "Row status lookup failed."
    ),
    "SHEETS-STEP": _info(
        "DEBUG", "Início ou fim de uma etapa da planilha.", "Start or end of a spreadsheet step."
    ),
    "SHEETS-STEP-RESULT": _info(
        "DEBUG", "Resultado de uma etapa da planilha.", "Result of a spreadsheet step."
    ),
    "SHEETS-VALIDATE-EMPTY": _info(
        "WARNING", "Planilha sem dados para validar.", "No spreadsheet data to validate."
    ),
    "SHEETS-VALIDATE-FAIL": _info(
        "ERROR", "Planilha com menos de 2 colunas.", "Spreadsheet has fewer than 2 columns."
    ),
    "SHEETS-VALIDATE-OK": _info(
        "INFO", "Estrutura da planilha validada.", "Spreadsheet structure validated."
    ),
    "SSH-CLOSED": _info("INFO", "Conexão SSH encerrada.", "SSH connection closed."),
    "SSH-CONNECT-OK": _info("DEBUG", "Conexão SSH aberta.", "SSH connection opened."),
    "SSH-CONNECTED-ROOT": _info("SUCCESS", "SSH conectado como root.", "SSH connected as root."),
    "SSH-CONNECTED-USER": _info("SUCCESS", "SSH conectado como usuário comum.", "SSH connected as a user."),
    "SSH-CONNECTING": _info("INFO", "Abrindo a conexão SSH.", "Opening the SSH connection."),
    "LOG-SSH-IDLE": _info(
        "WARNING", "Servidor SSH fechou a conexão parada.", "SSH server closed the idle connection."
    ),
    "SSH-DROP": _info("DEBUG", "Conexão SSH inativa descartada.", "Inactive SSH connection dropped."),
    "SSH-EXCEPTION": _info("ERROR", "Exceção nos comandos por SSH.", "Exception in SSH commands."),
    "SSH-KEY-SKIP": _info("DEBUG", "Tipo de chave sem suporte pulado.", "Unsupported key type skipped."),
    "SSH-KEY-TRY": _info("DEBUG", "Tentativa de ler a chave privada.", "Private key read attempt."),
    "SSH-RETURN": _info("DEBUG", "Retorno do nsdchat remoto.", "Remote nsdchat returned."),
    "SSH-REUSE": _info("TRACE", "Conexão SSH reaproveitada.", "SSH connection reused."),
    "SSH-ROOT-CHECK": _info("DEBUG", "Verificação de sessão root.", "Root session check."),
    "SSH-RUN-DIRECT": _info("DEBUG", "nsdchat remoto sem sudo.", "Remote nsdchat without sudo."),
    "SSH-RUN-SEND": _info("DEBUG", "Enviando comandos Tcl por SSH.", "Sending Tcl commands over SSH."),
    "SSH-STATE": _info("DEBUG", "O estado do SSH mudou.", "The SSH state changed."),
    "SSH-SUDO-IGNORED": _info("INFO", "Opção de sudo ignorada.", "Sudo option ignored."),
    "SSH-UID-FAIL": _info("DEBUG", "UID não verificado por SSH.", "UID not checked over SSH."),
    "WEB-START": _info("INFO", "Servidor web iniciado.", "Web server started."),
    "WEB-STOP": _info("INFO", "Servidor web encerrado.", "Web server stopped."),
    "WEB-LOGIN-OK": _info("INFO", "Entrada com senha aceita.", "Password sign-in accepted."),
    "WEB-LOGIN-FAIL": _info("WARNING", "Entrada com senha recusada.", "Password sign-in rejected."),
    "WEB-LOGOUT": _info("INFO", "Sessão encerrada.", "Signed out."),
    "WEB-DENIED": _info("WARNING", "Acesso negado a uma rota.", "Access to a route was denied."),
    "WEB-ACTION": _info("INFO", "Ação feita na tela.", "Action performed on screen."),
    "WEB-REQUEST": _info("DEBUG", "Requisição web atendida.", "Web request served."),
    **ARCHIVE_CODES,  # type: ignore[dict-item]  # FLOW-* e SCHED-*: logs/codes_archive.py
    **CLI_CODES,  # type: ignore[dict-item]  # CLI-* e APP-FACTOR*: logs/codes_cli.py
    **SCANNER_CODES,  # type: ignore[dict-item]  # SCAN-*: logs/codes_scanner.py
    **SCAN_SERVICE_CODES,  # type: ignore[dict-item]  # SVC-SCAN-*, SVC-INSERT-*, SVC-EXPORT-*
    **SERVICES_CODES,  # type: ignore[dict-item]  # SVC-FLOW-*, SVC-AUTOSTART*, APP-CLOSE-*: codes_services.py
    **SETTINGS_CODES,  # type: ignore[dict-item]  # SVC-CONFIG-*, SVC-IMPORT*, SVC-TLS-*, SVC-SUPPORT-ZIP
    **WEB_CODES,  # type: ignore[dict-item]  # WEB-* novos do M2: logs/codes_web.py
}


def is_known(code: str) -> bool:
    """Diz se o código está no catálogo."""
    return code in CODES


def level_of(code: str) -> str:
    """Devolve o nível usual do código; vazio se ele não estiver no catálogo."""
    info = CODES.get(code)
    return info["level"] if info else ""


def describe(code: str, lang: str = "pt-BR") -> str:
    """Devolve a descrição do código no idioma pedido ("pt-BR" ou "en-US"); vazio se desconhecido."""
    info = CODES.get(code)
    if info is None:
        return ""
    return info["en"] if str(lang).strip().lower().startswith("en") else info["pt"]

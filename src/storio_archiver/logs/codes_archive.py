"""Códigos estáveis de log do fluxo de gravação (FLOW-*) e do agendador (SCHED-*), somados em codes.py."""

from __future__ import annotations


def _info(level: str, pt: str, en: str) -> dict[str, str]:
    """Monta a ficha de um código (mesmo formato de logs/codes.py)."""
    return {"level": level, "pt": pt, "en": en}


ARCHIVE_CODES: dict[str, dict[str, str]] = {
    "FLOW-CALL": _info("DEBUG", "Início ou fim de uma chamada externa.", "Start or end of an external call."),
    "FLOW-CALL-RESULT": _info("DEBUG", "Retorno de uma chamada externa.", "External call result."),
    "FLOW-CLOSE": _info("DEBUG", "Recurso do ciclo fechado.", "Cycle resource closed."),
    "FLOW-CLOSE-FAIL": _info("DEBUG", "Falha ao fechar um recurso do ciclo.", "Cycle resource close failed."),
    "FLOW-CONFIG-SEEN": _info("DEBUG", "Mudança de configuração percebida.", "Configuration change noticed."),
    "FLOW-CONN-FAIL-END": _info("ERROR", "Sem conexão com o P5; fluxo encerrado.", "No P5 link; flow ended."),
    "FLOW-CONN-FAIL-RETRY": _info(
        "WARNING", "Sem conexão com o P5; nova tentativa.", "No P5 link; retrying."
    ),
    "FLOW-CONN-SIMULATED": _info(
        "WARNING", "Falha de conexão ignorada na simulação.", "Link failure ignored."
    ),
    "FLOW-CONN-START": _info("INFO", "Validando a conexão com o P5.", "Checking the P5 connection."),
    "FLOW-CYCLE": _info("DEBUG", "Início ou fim de um ciclo.", "Start or end of a cycle."),
    "FLOW-CYCLE-DONE": _info("SUCCESS", "Lote concluído.", "Batch finished."),
    "FLOW-CYCLE-PAUSED": _info("INFO", "Lote pausado pelo agendador.", "Batch paused by the scheduler."),
    "FLOW-CYCLE-SUMMARY": _info("DEBUG", "Resumo do ciclo.", "Cycle summary."),
    "FLOW-EVENT": _info("TRACE", "Evento do fluxo emitido.", "Flow event emitted."),
    "FLOW-FILTER": _info("DEBUG", "Linhas escolhidas para o lote.", "Rows chosen for the batch."),
    "FLOW-FINAL-STATUS": _info("INFO", "Gravando o status final do item.", "Writing the item final status."),
    "FLOW-IDLE-RETRY": _info(
        "INFO", "Fila vazia; nova checagem em 5 minutos.", "Empty queue; checking again."
    ),
    "FLOW-ITEM": _info("DEBUG", "Início ou fim de um item.", "Start or end of an item."),
    "FLOW-ITEM-INVALID": _info(
        "ERROR", "Caminho vazio ou inválido na linha.", "Empty or invalid path in row."
    ),
    "FLOW-ITEM-PARSE": _info("DEBUG", "Linha da tabela lida como item.", "Table row read as an item."),
    "FLOW-ITEM-SKIPPED": _info("WARNING", "Item pulado: status alterado.", "Item skipped: status changed."),
    "FLOW-ITEM-START": _info("INFO", "Processando um item da fila.", "Processing a queue item."),
    "FLOW-ITEM-SUMMARY": _info("DEBUG", "Resumo do item.", "Item summary."),
    "FLOW-JOBID-INFERRED": _info("WARNING", "Job ID deduzido da resposta do P5.", "Job ID inferred from P5."),
    "FLOW-LIVE-STATUS": _info("DEBUG", "Decisão da revalidação do status.", "Live status check decision."),
    "FLOW-LOAD-CONFIG": _info("INFO", "Carregando a configuração do ciclo.", "Loading the cycle settings."),
    "FLOW-LOCAL-FAIL": _info("ERROR", "A validação local falhou.", "Local validation failed."),
    "FLOW-LOCAL-OK": _info("SUCCESS", "Pasta local lida.", "Local folder read."),
    "FLOW-LOCAL-START": _info("INFO", "Lendo os arquivos locais.", "Reading the local files."),
    "FLOW-MARK-PROCESSING": _info(
        "INFO", "Marcando o item como Processando.", "Marking the item in progress."
    ),
    "FLOW-NO-WORK": _info("SUCCESS", "Nenhum item para processar.", "No item to process."),
    "FLOW-PATH-CONVERTED": _info("INFO", "Caminho convertido para o P5.", "Path converted for P5."),
    "FLOW-PENDING": _info("INFO", "Itens pendentes encontrados.", "Pending items found."),
    "FLOW-RUN": _info("DEBUG", "Início ou fim do fluxo.", "Start or end of the flow."),
    "FLOW-SCAN-MAPPED": _info("DEBUG", "Caminho ajustado para este disco.", "Path adjusted for this disk."),
    "FLOW-SCAN-MISSING": _info("ERROR", "A pasta local não existe.", "The local folder does not exist."),
    "FLOW-SCAN-MOCK": _info("INFO", "Pasta ausente simulada (250 GB).", "Missing folder simulated (250 GB)."),
    "FLOW-SCAN-OK": _info("SUCCESS", "Leitura local concluída.", "Local scan finished."),
    "FLOW-SCAN-START": _info("INFO", "Leitura local iniciada.", "Local scan started."),
    "FLOW-SCAN-STAT-FAIL": _info("DEBUG", "Falha ao ler um arquivo local.", "Failed to stat a local file."),
    "FLOW-SCAN-SUMMARY": _info("DEBUG", "Resumo da leitura local.", "Local scan summary."),
    "FLOW-SCAN-TICK": _info("TRACE", "Progresso da leitura local.", "Local scan progress."),
    "FLOW-SHEET-CONNECT": _info("INFO", "Conectando à planilha.", "Connecting to the spreadsheet."),
    "FLOW-SHEET-INVALID-END": _info(
        "ERROR", "Planilha ilegível; fluxo encerrado.", "Unreadable sheet; ended."
    ),
    "FLOW-SHEET-INVALID-RETRY": _info(
        "WARNING", "Planilha ilegível; nova tentativa.", "Bad sheet; retrying."
    ),
    "FLOW-SHEET-READ": _info("INFO", "Lendo a planilha no ciclo.", "Reading the sheet in the cycle."),
    "FLOW-SHEET-SIMULATED": _info("INFO", "Escrita na planilha simulada.", "Simulated spreadsheet write."),
    "FLOW-SHEET-WRITE-FAIL": _info("WARNING", "Escrita na planilha falhou.", "Spreadsheet write failed."),
    "FLOW-SSH-STATE": _info("INFO", "Estado do SSH no ciclo.", "SSH state in the cycle."),
    "FLOW-START": _info("INFO", "Fluxo de gravação iniciado.", "Archive flow started."),
    "FLOW-STATE": _info("DEBUG", "O estado do fluxo mudou.", "The flow state changed."),
    "FLOW-STEP": _info("DEBUG", "Início ou fim de uma etapa do item.", "Start or end of an item step."),
    "FLOW-STOPPED": _info("WARNING", "Fluxo encerrado por pedido de parada.", "Flow stopped on request."),
    "FLOW-SUBMIT-FAIL": _info("ERROR", "A submissão ao P5 falhou.", "The P5 submission failed."),
    "FLOW-SUBMIT-OK": _info("SUCCESS", "Gravação iniciada no P5.", "Write started in P5."),
    "FLOW-SUBMIT-START": _info("INFO", "Submetendo a gravação ao P5.", "Submitting the write to P5."),
    "FLOW-TAPE-FAIL": _info("ERROR", "Fita ou espaço reprovados.", "Tape or space check failed."),
    "FLOW-TAPE-OK": _info("SUCCESS", "Fita validada.", "Tape validated."),
    "FLOW-TAPE-START": _info("INFO", "Validando fita e espaço.", "Checking tape and space."),
    "FLOW-WAIT-RETRY": _info("DEBUG", "Espera de 5 minutos iniciada.", "Five-minute wait started."),
    "SCHED-CHECK": _info("TRACE", "Janela do agendador conferida.", "Scheduler window checked."),
    "SCHED-CHECK-ERROR": _info("DEBUG", "Horário do agendador inválido.", "Invalid scheduler time."),
    "SCHED-CYCLE-WAIT": _info("INFO", "Lote concluído; agendador segue ativo.", "Batch done; scheduler on."),
    "SCHED-DISABLED": _info("DEBUG", "Agendador desligado durante a espera.", "Scheduler turned off."),
    "SCHED-LIMIT": _info("WARNING", "Fim da janela; gravação pausada.", "Window ended; writing paused."),
    "SCHED-RESUME": _info("SUCCESS", "Janela aberta; execução retomada.", "Window open; run resumed."),
    "SCHED-TICK": _info("TRACE", "Batida do agendador fora da janela.", "Scheduler tick outside window."),
    "SCHED-WAITING": _info("INFO", "Fora da janela; aguardando o início.", "Outside window; waiting."),
}

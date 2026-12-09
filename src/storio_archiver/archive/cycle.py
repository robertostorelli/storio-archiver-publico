"""Um ciclo do fluxo: espera da janela, conexão, leitura da planilha, lote de itens e fim de ciclo."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from storio_archiver.archive import events
from storio_archiver.archive.context import CycleState, FlowRun, Step
from storio_archiver.archive.endings import (
    Branch,
    connection_branch,
    cycle_wait_line,
    finish_stopped,
    idle_branch,
    retry_or_finish,
    sheet_branch,
)
from storio_archiver.archive.item import (
    COUNT_ERROR,
    COUNT_SUCCESS,
    ItemRef,
    ItemResult,
    clean_path,
    process_item,
)
from storio_archiver.archive.schedule import is_within_schedule, wait_for_window
from storio_archiver.archive.sheet_updater import SheetUpdater
from storio_archiver.p5.client import P5Client
from storio_archiver.sheets.client import SheetClient
from storio_archiver.sheets.statuses import target_statuses

ROW_OFFSET = 2  # linha da planilha = índice do DataFrame + 2 (cabeçalho na linha 1)
STATUS_LABELS: tuple[str, ...] = ("'Processar'", "'AutoLogagem'")
STATUS_LABEL_LOGADO = "'Logado'"
STOP_AT_WINDOW = "na espera do agendador"
STOP_AT_ITEM = "antes do próximo item"


@dataclass(frozen=True)
class Pending:
    """Os itens pendentes do ciclo: a tabela filtrada, a coluna do caminho e o total."""

    frame: Any
    col_path_name: Any
    total: int


def run_cycle(run: FlowRun) -> bool:
    """Roda um ciclo completo; devolve True para recomeçar (o `continue` do legado) e False para encerrar."""
    if not wait_for_window(run):
        finish_stopped(run, 0, 0, STOP_AT_WINDOW)
        return False
    reader = _create_reader(run)
    writer, p5_config = _create_writer(run, reader)
    updater = SheetUpdater(reader, run.dry_run, run.sheet_write, run.log)
    cycle = CycleState(reader=reader, writer=writer, updater=updater, p5_config=p5_config)
    try:
        return _cycle_body(run, cycle) is Step.NEXT_CYCLE
    finally:
        _close_quietly(run, writer, "cliente P5")
        dev = f"sucesso={cycle.success_count}, erro={cycle.error_count}, pulados={cycle.skipped_count}"
        run.log.extra("debug", "Resumo do ciclo.", f"{dev}, total={cycle.total}", code="FLOW-CYCLE-SUMMARY")


def _create_reader(run: FlowRun) -> SheetClient:
    """Registra a carga da configuração e cria o leitor NOVO da planilha deste ciclo (main.py:136-143)."""
    settings = run.settings()
    dev = (
        f"config_path='{run.config_path}', use_ssh={settings.use_ssh}, "
        f"ssh_host='{settings.ssh_host}', ssh_user='{settings.ssh_user}'"
    )
    msg = "Carregando configurações do arquivo de ambiente."
    run.log.legacy(msg, dev, "info", code="FLOW-LOAD-CONFIG")
    settings = run.settings()
    dev = (
        f"spreadsheet_id='{settings.spreadsheet_id}', page='{settings.spreadsheet_page}', "
        f"creds_path='{settings.google_creds_path}'"
    )
    run.log.legacy("Conectando à planilha do Google Sheets.", dev, "info", code="FLOW-SHEET-CONNECT")
    return run.log.call("fábrica do leitor da planilha", run.deps.reader_factory, run.settings())


def _create_writer(run: FlowRun, reader: SheetClient) -> tuple[P5Client, dict[str, Any]]:
    """Monta o p5_config e cria o cliente P5 NOVO deste ciclo; se falhar, nada fica aberto e o erro sobe."""
    p5_config = run.settings().p5_config()
    try:
        writer = run.log.call("fábrica do cliente P5", run.deps.writer_factory, p5_config, run.dry_run)
    except BaseException:
        _close_quietly(run, reader, "leitor da planilha")
        raise
    return writer, p5_config


def _close_quietly(run: FlowRun, resource: object, name: str) -> None:
    """Fecha um recurso que tenha close(); exceção no fechamento é engolida, como no finally do legado."""
    close = getattr(resource, "close", None)
    if close is None:
        return
    try:
        close()
    except Exception as exc:
        dev = f"recurso={name}, erro={type(exc).__name__}: {exc}"
        run.log.extra("debug", "Falha ao fechar um recurso do ciclo (ignorada).", dev, code="FLOW-CLOSE-FAIL")
    else:
        run.log.extra("debug", "Recurso do ciclo fechado.", f"recurso={name}", code="FLOW-CLOSE")


def _cycle_body(run: FlowRun, cycle: CycleState) -> Step:
    """O trecho do ciclo que o legado roda dentro do try (main.py:182-403)."""
    step = _check_connection(run, cycle)
    if step is not Step.PROCEED:
        return step
    state = cycle.writer.ssh_state
    msg = f"Máquina de Estado SSH: {state.value}"
    run.log.legacy(msg, f"ssh_state={state.name}", "info", code="FLOW-SSH-STATE")
    df = _read_sheet(run, cycle)
    if df is None:
        return retry_or_finish(run, sheet_branch(True))
    if not run.log.call("planilha.validate_data", cycle.reader.validate_data, df):
        return retry_or_finish(run, sheet_branch(False))
    pending = _pending_items(run, df)
    cycle.total = pending.total
    if pending.total == 0:
        return retry_or_finish(run, idle_branch())
    run.emit(events.START, events.start_payload(pending.total))
    return _process_batch(run, cycle, pending)


def _check_connection(run: FlowRun, cycle: CycleState) -> Step:
    """Valida a conexão com o P5 (main.py:183-202); em simulação a falha só gera aviso."""
    run.set_state("conectando")
    settings = run.settings()
    dev = f"p5_ip='{settings.p5_ip}', use_ssh={settings.use_ssh}"
    msg = "Validando conectividade com o servidor Archiware P5..."
    run.log.legacy(msg, dev, "info", code="FLOW-CONN-START")
    if run.log.call("p5.check_connection", cycle.writer.check_connection):
        return Step.PROCEED
    if run.dry_run:
        msg = "Aviso: Falha de conexão simulada, prosseguindo no modo Simulação."
        run.log.legacy(msg, "dry_run=True", "warning", code="FLOW-CONN-SIMULATED")
        return Step.PROCEED
    return retry_or_finish(run, connection_branch(run, cycle))


def _read_sheet(run: FlowRun, cycle: CycleState) -> Any:
    """Lê a planilha pelo leitor do ciclo (main.py:206-207); devolve o DataFrame ou None."""
    run.set_state("lendo_planilha")
    dev = f"spreadsheet_id='{run.settings().spreadsheet_id}'"
    run.log.legacy("Lendo dados da planilha Google Sheets...", dev, "info", code="FLOW-SHEET-READ")
    return run.log.call("planilha.read_data", cycle.reader.read_data)


def _pending_items(run: FlowRun, df: Any) -> Pending:
    """Filtra as linhas com status alvo (main.py:225-239): colunas por posição, comparação sem caixa."""
    col_path_name = df.columns[0]
    col_status_name = df.columns[1]
    settings = run.settings()
    targets = target_statuses(settings.processar_logado)
    df_todo = df[df[col_status_name].astype(str).str.strip().str.lower().isin(targets)]
    total_todo = len(df_todo)
    labels = [*STATUS_LABELS, STATUS_LABEL_LOGADO] if settings.processar_logado else list(STATUS_LABELS)
    status_desc = ", ".join(labels[:-1]) + " ou " + labels[-1]
    msg = f"Encontrados {total_todo} arquivos/pastas pendentes com status {status_desc}."
    dev = f"total_rows={len(df)}, total_todo={total_todo}, processar_logado={settings.processar_logado}"
    run.log.legacy(msg, dev, "info", code="FLOW-PENDING")
    if run.log.enabled("debug"):
        # Só o rótulo do índice (linha = índice + 2): converter aqui poderia falhar antes do legado.
        dev = (
            f"coluna_caminho={col_path_name!r}, coluna_status={col_status_name!r}, alvos={targets}, "
            f"indices={list(df_todo.index)}"
        )
        run.log.extra("debug", "Linhas escolhidas para o lote e por quê.", dev, code="FLOW-FILTER")
    return Pending(df_todo, col_path_name, total_todo)


def _process_batch(run: FlowRun, cycle: CycleState, pending: Pending) -> Step:
    """Percorre os itens pendentes (main.py:260-373), com a parada e a janela conferidas antes de cada um."""
    run.set_state("processando")
    settings = run.deps.store.current()
    cycle.plan_id, cycle.client_name = settings.p5_plan_id, settings.p5_client
    paused_by_schedule = False
    for idx, (df_idx, row) in enumerate(pending.frame.iterrows(), 1):
        if run.stop_requested():
            finish_stopped(run, cycle.success_count, cycle.error_count, STOP_AT_ITEM)
            return Step.END
        if _window_closed(run):
            paused_by_schedule = True
            break
        _count(cycle, process_item(run, cycle, _item_ref(run, pending, idx, df_idx, row)))
    return _finish_cycle(run, cycle, paused_by_schedule)


def _item_ref(run: FlowRun, pending: Pending, idx: int, df_idx: Any, row: Any) -> ItemRef:
    """Monta o item a partir da linha da tabela: caminho limpo e linha da planilha (índice + 2)."""
    cell = row[pending.col_path_name]
    path = clean_path(cell)
    item = ItemRef(index=idx, total=pending.total, path=path, row=int(df_idx) + ROW_OFFSET)
    if run.log.enabled("debug"):
        dev = f"celula={cell!r}, caminho='{path}', indice={df_idx!r}, linha_da_planilha={item.row}"
        run.log.extra("debug", "Linha da tabela lida como item da fila.", dev, code="FLOW-ITEM-PARSE")
    return item


def _count(cycle: CycleState, result: ItemResult) -> None:
    """Soma o item na contagem do ciclo (item pulado por mudança manual não conta em sucesso nem erro)."""
    if result.counted == COUNT_SUCCESS:
        cycle.success_count += 1
    elif result.counted == COUNT_ERROR:
        cycle.error_count += 1
    else:
        cycle.skipped_count += 1


def _window_closed(run: FlowRun) -> bool:
    """Confere, antes de cada item, se a janela do agendador fechou (main.py:268-273)."""
    settings = run.settings()
    if not (settings.scheduler_enabled and not run.ignore_schedule):
        return False
    now = run.deps.clock.now()
    active, sched_msg = is_within_schedule(settings.scheduler_start, settings.scheduler_end, now)
    if active:
        return False
    settings = run.settings()
    msg = (
        f"Horário limite do agendador alcançado ({settings.scheduler_end}). Pausando gravação até o "
        f"próximo período operacional ({settings.scheduler_start})."
    )
    run.log.legacy(msg, sched_msg, "warning", code="SCHED-LIMIT")
    return True


def _finish_cycle(run: FlowRun, cycle: CycleState, paused_by_schedule: bool) -> Step:
    """Fecha o lote (main.py:375-403): pausa pelo agendador, nova espera de 300 s ou FINISHED."""
    success, error = cycle.success_count, cycle.error_count
    if paused_by_schedule:
        msg = (
            f"Processamento interrompido pelo agendador. Itens processados neste ciclo: Sucesso={success} "
            f"| Erro={error}. Retornando ao modo de espera do agendador."
        )
        run.log.legacy(msg, f"success={success}, error={error}", "info", code="FLOW-CYCLE-PAUSED")
        run.emit_waiting(events.FLAG_PAUSED_IN_LOOP)
        return Step.NEXT_CYCLE
    msg = f"Processamento concluído. Sucesso: {success} | Erro: {error}"
    dev = f"total_processed={cycle.total}, successes={success}, errors={error}"
    run.log.legacy(msg, dev, "success", code="FLOW-CYCLE-DONE")
    branch = Branch(events.FLAG_CYCLE_COMPLETE, cycle_wait_line, None, events.STATUS_SUCCESS)
    return retry_or_finish(run, branch, success, error)

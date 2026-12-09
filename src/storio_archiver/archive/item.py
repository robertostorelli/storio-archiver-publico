"""Processamento de um item da fila: do caminho na planilha ao status final (main.py:275-373)."""

from __future__ import annotations

from dataclasses import dataclass

from storio_archiver.archive import events
from storio_archiver.archive.context import CycleState, FlowRun
from storio_archiver.logs.context import log_context
from storio_archiver.sheets.statuses import ERRO, ERRO_CAMINHO_INVALIDO, PROCESSANDO, target_statuses

INVALID_PATHS: tuple[str, ...] = ("nan", "none", "null", "")
GIB = 1024**3
COUNT_SUCCESS = "success"
COUNT_ERROR = "error"
COUNT_SKIPPED = "skipped"
CODE_STEP = "FLOW-STEP"


@dataclass(frozen=True)
class ItemRef:
    """Um item da fila: posição no lote, total do lote, caminho limpo e linha na planilha."""

    index: int
    total: int
    path: str
    row: int


@dataclass(frozen=True)
class ItemResult:
    """Como o item terminou: o status do ITEM_COMPLETE e em qual contagem ele entra."""

    status: str
    counted: str


def clean_path(cell: object) -> str:
    """Limpa a célula do caminho como o legado: espaços, aspas simples ou duplas e espaços de novo."""
    return str(cell).strip().strip("'\"").strip()


def is_invalid_path(local_path: str) -> bool:
    """Diz se o caminho é vazio ou um dos textos de célula vazia ("nan", "none", "null")."""
    return not local_path or local_path.lower() in INVALID_PATHS


def process_item(run: FlowRun, cycle: CycleState, item: ItemRef) -> ItemResult:
    """Processa um item: START_ITEM, validações, "Processando", P5 e status final, com ITEM_COMPLETE."""
    with log_context(item=item.index, row=item.row, path=item.path, job_id=None):
        run.emit(events.START_ITEM, events.start_item_payload(item.index, item.total, item.path))
        msg = f"Processando item [{item.index}/{item.total}]: '{item.path}'"
        run.log.legacy(msg, f"spreadsheet_row={item.row}", "info", code="FLOW-ITEM-START")
        with run.log.timed("Item da fila", code="FLOW-ITEM", index=item.index, row=item.row):
            result = _run_steps(run, cycle, item)
        dev = f"index={item.index}, row={item.row}, status='{result.status}', contagem={result.counted}"
        run.log.extra("debug", "Resumo do item.", dev, code="FLOW-ITEM-SUMMARY", counted=result.counted)
        return result


def _run_steps(run: FlowRun, cycle: CycleState, item: ItemRef) -> ItemResult:
    """Encadeia as etapas do item; a primeira que falha encerra o item pelo bloco de erro único."""
    if is_invalid_path(item.path):
        msg = f"Caminho vazio ou inválido na linha [{item.row}]. Marcando como erro."
        run.log.legacy(msg, f"invalid_path='{item.path}'", "error", code="FLOW-ITEM-INVALID")
        return _fail(run, cycle, item, ERRO_CAMINHO_INVALIDO)
    live_status = _changed_live_status(run, cycle, item)
    if live_status is not None:
        payload = events.item_complete_payload(item.index, item.path, live_status)
        run.emit(events.ITEM_COMPLETE, payload)
        return ItemResult(live_status, COUNT_SKIPPED)
    _mark_processing(run, cycle, item)
    scanned = _scan_local(run, item)
    if scanned is None:
        return _fail(run, cycle, item, ERRO)
    size_bytes, file_count = scanned
    p5_path = _convert_path(run, cycle, item)
    if not _check_tape(run, cycle, size_bytes):
        return _fail(run, cycle, item, ERRO)
    submitted, job_id = _submit(run, cycle, p5_path)
    if not submitted:
        return _fail(run, cycle, item, ERRO)
    return _monitor_and_finish(run, cycle, item, job_id, size_bytes, file_count)


def _fail(run: FlowRun, cycle: CycleState, item: ItemRef, status: str) -> ItemResult:
    """Bloco único de erro no item: grava o status, conta o erro e emite ITEM_COMPLETE."""
    cycle.updater.update_status(item.path, status, item.row)
    run.emit(events.ITEM_COMPLETE, events.item_complete_payload(item.index, item.path, status))
    return ItemResult(status, COUNT_ERROR)


def _changed_live_status(run: FlowRun, cycle: CycleState, item: ItemRef) -> str | None:
    """Relê o status da linha na planilha; devolve o texto vivo se ele deixou de ser um alvo."""
    current_target_statuses = target_statuses(run.settings().processar_logado)
    live_status = run.log.call("planilha.get_status_of_row", cycle.reader.get_status_of_row, item.row)
    decision = f"row={item.row}, status_vivo={live_status!r}, alvos={current_target_statuses}"
    if live_status is not None and live_status != "":
        live_status_clean = live_status.strip().lower()
        if live_status_clean not in current_target_statuses:
            msg = (
                f"Status da linha [{item.row}] foi alterado na planilha para '{live_status}'. "
                "Ignorando gravação conforme alteração manual."
            )
            dev = f"path='{item.path}', new_status='{live_status}'"
            run.log.legacy(msg, dev, "warning", code="FLOW-ITEM-SKIPPED")
            run.log.extra("debug", "Revalidação: item pulado.", decision, code="FLOW-LIVE-STATUS")
            return live_status
    msg = "Revalidação: item segue (status ainda é alvo, está vazio ou não pôde ser lido)."
    run.log.extra("debug", msg, decision, code="FLOW-LIVE-STATUS")
    return None


def _mark_processing(run: FlowRun, cycle: CycleState, item: ItemRef) -> None:
    """Grava "Processando" na planilha (a partir daqui o item vai até o status final, sem parada)."""
    msg = "Atualizando status na planilha para 'Processando'..."
    run.log.legacy(msg, f"row={item.row}", "info", code="FLOW-MARK-PROCESSING")
    cycle.updater.update_status(item.path, PROCESSANDO, item.row)


def _scan_local(run: FlowRun, item: ItemRef) -> tuple[int, int] | None:
    """Lê a pasta local (tamanho e arquivos); devolve None quando a validação local falha."""
    run.log.legacy(
        "Escaneando arquivos locais...", f"local_path='{item.path}'", "info", code="FLOW-LOCAL-START"
    )
    with run.log.timed("Leitura da pasta local", code=CODE_STEP, step="local_scan"):
        success, size_bytes, file_count, err_msg = run.deps.local_info(item.path, run.dry_run, run.on_scan)
    if not success:
        msg = f"Validação local falhou: {err_msg}"
        run.log.legacy(msg, f"path='{item.path}', err='{err_msg}'", "error", code="FLOW-LOCAL-FAIL")
        return None
    msg = f"Pasta escaneada com sucesso. Total: {file_count} arquivos | {size_bytes / GIB:.2f} GB"
    run.log.legacy(msg, f"bytes={size_bytes}, files={file_count}", "success", code="FLOW-LOCAL-OK")
    return size_bytes, file_count


def _convert_path(run: FlowRun, cycle: CycleState, item: ItemRef) -> str:
    """Converte o caminho do Windows para o caminho no servidor P5."""
    p5_path = run.log.call("p5.convert_path", cycle.writer.convert_path, item.path)
    msg = f"Caminho convertido para servidor P5: '{p5_path}'"
    dev = f"windows_path='{item.path}', p5_path='{p5_path}'"
    run.log.legacy(msg, dev, "info", code="FLOW-PATH-CONVERTED")
    return p5_path


def _check_tape(run: FlowRun, cycle: CycleState, size_bytes: int) -> bool:
    """Valida fita e espaço no plano; devolve False quando o P5 reprova."""
    plan_id = cycle.plan_id
    msg = "Validando espaço e status da fita no P5..."
    run.log.legacy(msg, f"plan_id='{plan_id}', req_bytes={size_bytes}", "info", code="FLOW-TAPE-START")
    check = cycle.writer.check_tape_space
    success, space_msg = run.log.call("p5.check_tape_space", check, plan_id, size_bytes)
    if not success:
        msg = f"Validação de espaço/fita falhou: {space_msg}"
        dev = f"plan_id='{plan_id}', space_msg='{space_msg}'"
        run.log.legacy(msg, dev, "error", code="FLOW-TAPE-FAIL")
        return False
    msg = f"Fita validada: {space_msg}"
    run.log.legacy(msg, f"space_msg='{space_msg}'", "success", code="FLOW-TAPE-OK")
    return True


def _submit(run: FlowRun, cycle: CycleState, p5_path: str) -> tuple[bool, str]:
    """Submete o arquivamento; com sucesso, emite JOB_SUBMITTED e devolve (True, Job ID)."""
    plan_id, client_name = cycle.plan_id, cycle.client_name
    dev = f"plan_id='{plan_id}', client='{client_name}', src='{p5_path}'"
    msg = "Submetendo gravação ao plano Archiware P5..."
    run.log.legacy(msg, dev, "info", code="FLOW-SUBMIT-START")
    archive = cycle.writer.archive_folder
    success, job_id_or_err = run.log.call("p5.archive_folder", archive, plan_id, client_name, p5_path)
    if not success:
        msg = f"Falha ao submeter arquivamento: {job_id_or_err}"
        run.log.legacy(msg, f"err='{job_id_or_err}'", "error", code="FLOW-SUBMIT-FAIL")
        return False, job_id_or_err
    job_id = job_id_or_err
    inferred = getattr(cycle.writer, "last_job_id_inferred", False) is True
    msg = f"Gravação iniciada com sucesso. Job ID: {job_id}"
    run.log.legacy(msg, f"job_id='{job_id}'", "success", code="FLOW-SUBMIT-OK")
    if inferred:
        msg = "Job ID deduzido da resposta do P5 (não veio um número limpo): confira o job no P5."
        run.log.extra("warning", msg, f"job_id='{job_id}'", code="FLOW-JOBID-INFERRED", job_id=job_id)
    run.emit(events.JOB_SUBMITTED, events.job_submitted_payload(job_id, inferred))
    return True, job_id


def _monitor_and_finish(
    run: FlowRun, cycle: CycleState, item: ItemRef, job_id: str, size_bytes: int, file_count: int
) -> ItemResult:
    """Grava o Job ID, acompanha o job até o fim e grava o status final (main.py:353-373)."""
    with log_context(job_id=job_id):
        cycle.updater.update_job_id(job_id, item.row)
        settings = run.settings()
        with run.log.timed("Acompanhamento do job no P5", code=CODE_STEP, step="monitor", job_id=job_id):
            success, final_status = cycle.writer.monitor_job(
                job_id=job_id,
                total_bytes=size_bytes,
                file_count=file_count,
                write_speed_mb=settings.lto_write_speed_mb,
                overhead_per_file=settings.lto_file_overhead,
                progress_callback=run.on_progress,
            )
        msg = f"Atualizando status na planilha para '{final_status}'..."
        dev = f"row={item.row}, final_status='{final_status}'"
        run.log.legacy(msg, dev, "success" if success else "error", code="FLOW-FINAL-STATUS")
        cycle.updater.update_status(item.path, final_status, item.row)
        run.emit(events.ITEM_COMPLETE, events.item_complete_payload(item.index, item.path, final_status))
        return ItemResult(final_status, COUNT_SUCCESS if success else COUNT_ERROR)

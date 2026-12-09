"""Consulta ao catálogo do P5 em um lote único, com o modo simulado do legado (scanner.py:213-384).

Preservado do legado (pendências do dono): a proc check_entry marca "indexed" quando obtém o identificador
da pasta, sem consultar o status no catálogo, e também quando o job da planilha tem totalkbytes.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from time import perf_counter
from typing import Any

from storio_archiver.p5.tcl.catalog import (
    KIND_ERROR,
    KIND_INDEXED,
    KIND_NOT_FOUND,
    KIND_OUTPUT,
    KIND_SHORT,
    CatalogLine,
    parse_catalog_lines,
)
from storio_archiver.p5.tcl.scripts import catalog_commands
from storio_archiver.p5.tracker import P5Tracker
from storio_archiver.scanner.journal import ScanLog

MOCK_MARKERS = ("cliente_b", "concluido")
MOCK_VOLUME = "LTO_MOCK_001"
MOCK_BTIME = "1758500000"
MOCK_SIZE = "140660178944"
PROGRESS_QUERY = 15
PROGRESS_MAX = 100
LINE_CODES = {
    KIND_INDEXED: "SCAN-CATALOG-INDEXED",
    KIND_NOT_FOUND: "SCAN-CATALOG-NOT-FOUND",
    KIND_ERROR: "SCAN-CATALOG-ENTRY-ERROR",
    KIND_OUTPUT: "SCAN-CATALOG-OUTPUT",
}

ProgressCallback = Callable[[int, int, str], None]
CatalogResults = dict[str, dict[str, Any]]


def default_entry() -> dict[str, Any]:
    """Devolve o registro padrão de um caminho: não indexado, status "unknown" e campos vazios."""
    return {"indexed": False, "status": "unknown", "volumes": [], "btime": "", "size": "", "error": ""}


def mock_entry(p5_path: str) -> dict[str, Any]:
    """Devolve o registro simulado: caminhos com "cliente_b" ou "concluido" contam como indexados."""
    lowered = p5_path.lower()
    is_mock_indexed = any(marker in lowered for marker in MOCK_MARKERS)
    return {
        "indexed": is_mock_indexed,
        "status": "indexed" if is_mock_indexed else "unknown",
        "volumes": [MOCK_VOLUME] if is_mock_indexed else [],
        "btime": MOCK_BTIME if is_mock_indexed else "",
        "size": MOCK_SIZE if is_mock_indexed else "",
        "error": "",
    }


def action_text(total: int) -> str:
    """Devolve a ação mostrada no Monitor P5 durante a consulta ao catálogo."""
    return f"Consultando catálogo P5 para {total} item(ns)"


def _set_action(tracker: P5Tracker, total: int, log: ScanLog) -> None:
    """Troca a ação atual do rastreador e registra a troca."""
    action = action_text(total)
    tracker.set_action(action)
    log.extra("trace", "Ação do rastreador P5 trocada.", f"action='{action}'", code="SCAN-TRACKER-ACTION")


def _mock_results(p5_paths: list[str], path_to_job: Mapping[str, Any] | None, log: ScanLog) -> CatalogResults:
    """Monta o resultado do modo Simulação/Mock (sem falar com o P5)."""
    log.inherited(
        "info",
        "Consulta P5 executada em modo Simulação/Mock.",
        f"total_paths={len(p5_paths)}",
        code="SCAN-CATALOG-MOCK",
    )
    results: CatalogResults = {}
    for p5_path in p5_paths:
        if path_to_job:
            path_to_job.get(p5_path, "")  # o legado lê o Job ID aqui e não usa (mapa inválido falha igual)
        results[p5_path] = mock_entry(p5_path)
    return results


def _run_query(writer: Any, commands: list[str], log: ScanLog) -> tuple[bool, str]:
    """Envia o lote ao P5 por writer.run_commands e registra a chamada externa com a duração."""
    started = perf_counter()
    success, stdout = writer.run_commands(commands)
    duration_ms = round((perf_counter() - started) * 1000, 3)
    dev = (
        f"metodo=run_commands, comandos={len(commands)}, sucesso={success}, "
        f"caracteres_resposta={len(stdout) if isinstance(stdout, str) else 'n/d'}"
    )
    log.extra(
        "debug",
        "Consulta ao catálogo enviada ao P5.",
        dev,
        code="SCAN-CATALOG-CALL",
        duration_ms=duration_ms,
        success=bool(success),
        commands=len(commands),
    )
    return success, stdout


def _apply_line(item: CatalogLine, results: CatalogResults, log: ScanLog) -> None:
    """Registra a decisão tomada para uma linha da resposta e sobrepõe o registro do caminho."""
    if item.kind == KIND_SHORT:
        dev = f"linha={item.line!r}, motivo=menos de 3 campos"
        log.extra("debug", "Linha RESULT incompleta ignorada.", dev, code="SCAN-CATALOG-SHORT")
        return
    if item.log_level:
        log.inherited(item.log_level, item.log_msg, item.log_dev, code=LINE_CODES.get(item.kind, ""))
    if item.record is None:
        return
    known = item.path in results
    dev = f"path='{item.path}', tipo={item.kind}, pedido={known}, linha={item.line!r}"
    log.extra("trace", "Linha RESULT interpretada.", dev, code="SCAN-CATALOG-LINE")
    if not known:
        dev = f"path='{item.path}'"
        log.extra("debug", "O P5 respondeu um caminho que não foi pedido.", dev, code="SCAN-CATALOG-EXTRA")
    results[item.path] = item.record


def _fail_all(p5_paths: list[str], results: CatalogResults, stdout: str, log: ScanLog) -> CatalogResults:
    """Marca o erro em todos os caminhos quando o lote falha (a saída do transporte vira o erro)."""
    log.inherited(
        "warning",
        "Falha ao executar consulta de índices no P5.",
        f"output={stdout}",
        code="SCAN-CATALOG-FAIL",
    )
    for p5_path in p5_paths:
        results[p5_path]["error"] = stdout
    return results


def query_p5_indexing(
    p5_paths: list[str],
    path_to_job: Mapping[str, Any] | None = None,
    progress_callback: ProgressCallback | None = None,
    *,
    writer: Any,
    dry_run: bool,
    tracker: P5Tracker,
    log: ScanLog,
) -> CatalogResults:
    """Consulta o catálogo do P5 para todos os caminhos em um único lote e devolve caminho -> registro."""
    total_paths = len(p5_paths)
    _set_action(tracker, total_paths, log)
    results: CatalogResults = {p5_path: default_entry() for p5_path in p5_paths}
    if dry_run or not writer:
        return _mock_results(p5_paths, path_to_job, log)
    _set_action(tracker, total_paths, log)
    if progress_callback:
        progress_callback(PROGRESS_QUERY, PROGRESS_MAX, f"{action_text(total_paths)}...")
    success, stdout = _run_query(writer, catalog_commands(p5_paths, path_to_job), log)
    if not success:
        return _fail_all(p5_paths, results, stdout, log)
    for item in parse_catalog_lines(stdout):
        _apply_line(item, results, log)
    indexed_count = sum(1 for record in results.values() if record.get("indexed"))
    msg = f"Consulta de índices no P5 concluída com sucesso para {total_paths} caminhos."
    log.inherited("success", msg, f"indexed_count={indexed_count}", code="SCAN-CATALOG-OK")
    return results

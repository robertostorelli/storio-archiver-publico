"""Leitura das linhas "RESULT|..." da consulta ao catálogo do P5 (scanner.py:326-381), em funções puras."""

from __future__ import annotations

import ntpath
from typing import Any, NamedTuple

from storio_archiver.p5.tcl.scripts import RESULT_PREFIX

PROMPT = "%"
KIND_INDEXED = "indexed"
KIND_NOT_FOUND = "not_found"
KIND_ERROR = "error"
KIND_SHORT = "short"
KIND_OUTPUT = "output"
DEFAULT_ERROR = "Erro no P5"


class CatalogLine(NamedTuple):
    """Uma linha da resposta já interpretada, com o registro e a mensagem de log que o legado gerava."""

    kind: str
    line: str
    path: str
    record: dict[str, Any] | None
    log_level: str
    log_msg: str
    log_dev: str


def _field(parts: list[str], index: int) -> str:
    """Devolve o campo pedido sem espaços nas pontas; vazio quando a linha tem menos campos."""
    return parts[index].strip() if len(parts) > index else ""


def _error_line(line: str, parts: list[str], res_path: str, folder_name: str) -> CatalogLine:
    """Monta o resultado de uma linha com status "error" (o 4º campo é a mensagem do P5)."""
    err_msg = parts[3].strip() if len(parts) > 3 else DEFAULT_ERROR
    record = {"indexed": False, "status": "error", "volumes": [], "btime": "", "size": "", "error": err_msg}
    msg = f"P5 Consulta: '{folder_name}' -> ERRO: {err_msg}"
    return CatalogLine(KIND_ERROR, line, res_path, record, "error", msg, f"path='{res_path}'")


def _result_line(line: str, parts: list[str]) -> CatalogLine:
    """Interpreta uma linha "RESULT|caminho|status|volumes|btime|tamanho" com 3 campos ou mais."""
    res_path = parts[1].strip()
    res_status = parts[2].strip().lower()
    res_vol, res_btime, res_size = _field(parts, 3), _field(parts, 4), _field(parts, 5)
    # O legado usa os.path.basename depois de trocar "/" por "\\": a referência é o Windows (ntpath).
    folder_name = ntpath.basename(res_path.replace("/", "\\"))
    if res_status == "error":
        return _error_line(line, parts, res_path, folder_name)
    is_indexed = res_status == "indexed"
    record = {
        "indexed": is_indexed,
        "status": res_status,
        "volumes": res_vol.split() if (is_indexed and res_vol) else [],
        "btime": res_btime,
        "size": res_size,
        "error": "",
    }
    if is_indexed:
        msg = f"P5 Consulta: '{folder_name}' -> INDEXED, Bytes={res_size}, Fitas='{res_vol}'"
        return CatalogLine(KIND_INDEXED, line, res_path, record, "info", msg, f"path='{res_path}'")
    msg = f"P5 Consulta: '{folder_name}' -> NÃO ENCONTRADO NO CATÁLOGO (status={res_status})"
    return CatalogLine(KIND_NOT_FOUND, line, res_path, record, "info", msg, f"path='{res_path}'")


def parse_catalog_lines(stdout: str) -> list[CatalogLine]:
    """Interpreta cada linha não vazia da resposta, na ordem, como o laço do legado."""
    parsed: list[CatalogLine] = []
    for raw in stdout.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith(PROMPT):
            line = line[1:].strip()
        if not line.startswith(RESULT_PREFIX):
            parsed.append(CatalogLine(KIND_OUTPUT, line, "", None, "debug", f"P5 saída nsdchat: {line}", ""))
            continue
        parts = line.split("|")
        if len(parts) >= 3:
            parsed.append(_result_line(line, parts))
        else:
            # O legado ignora em silêncio a linha RESULT com menos de 3 campos (nem log, nem registro).
            parsed.append(CatalogLine(KIND_SHORT, line, "", None, "", "", ""))
    return parsed


def parse_catalog_results(stdout: str) -> dict[str, dict[str, Any]]:
    """Devolve caminho -> registro para sobrepor aos padrões; em caminho repetido a última linha vence."""
    results: dict[str, dict[str, Any]] = {}
    for item in parse_catalog_lines(stdout):
        if item.record is not None:
            results[item.path] = item.record
    return results

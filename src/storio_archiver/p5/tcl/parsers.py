"""Leitura das respostas do nsdchat: funções puras, com as mesmas regras (e fragilidades) do legado."""

from __future__ import annotations

import re
from typing import NamedTuple

from storio_archiver.p5.tcl.catalog import CatalogLine, parse_catalog_lines, parse_catalog_results
from storio_archiver.p5.tcl.scripts import MONITOR_PREFIX

__all__ = [
    "AddressParse",
    "CatalogLine",
    "CompletionParse",
    "JobIdParse",
    "MonitorReading",
    "PoolInfo",
    "clean_tcl_output",
    "parse_catalog_lines",
    "parse_catalog_results",
    "parse_completion",
    "parse_job_id",
    "parse_monitor_output",
    "parse_pool_list",
    "parse_server_address",
    "useful_lines",
]

PROMPT = "%"
ECHO_PREFIXES: tuple[str, ...] = ("set ", "catch ", "if ")
NO_CHANNEL = "can not find channel"
EMPTY_POOL_NAMES: tuple[str, ...] = ("<empty>", '""')
STATUS_WORDS: tuple[str, ...] = (
    "running",
    "completed",
    "finished",
    "started",
    "stopped",
    "canceled",
    "terminated",
    "waiting",
    "scheduled",
    "pending",
)
FALLBACK_STATUSES: tuple[str, ...] = ("unknown", "waiting", "")
UNKNOWN_COMPLETION = "unknown"
_JOB_ID_FALLBACK_RE = re.compile(r"\b(\d{4,8})\b")


class AddressParse(NamedTuple):
    """Endereço do servidor escolhido na resposta e o motivo da escolha."""

    address: str
    reason: str


class PoolInfo(NamedTuple):
    """Campos lidos da lista Tcl do pool (por split() simples, como o legado)."""

    pool_name: str
    enabled: str
    mediatype: str
    usage: str
    totalsize: int
    usedsize: int
    last_line: str
    parts: int


class JobIdParse(NamedTuple):
    """Job ID lido da resposta do submit; `inferred` diz se veio do fallback por regex."""

    job_id: str
    inferred: bool
    line: str
    reason: str


class MonitorReading(NamedTuple):
    """Telemetria lida de um ciclo do monitor; `source` diz de onde saiu o status."""

    status: str
    current_kb: int
    current_files: int
    report_text: str
    source: str
    line: str


class CompletionParse(NamedTuple):
    """Código de conclusão do job (minúsculas); `found` é False quando a resposta veio sem linha útil."""

    code: str
    found: bool


def clean_tcl_output(stdout: str) -> str:
    """Remove as linhas que são só "%" e o "%" do começo das demais (lto_writer.py:186)."""
    lines = []
    for line in stdout.splitlines():
        cleaned = line.strip()
        if cleaned == PROMPT:
            continue
        if cleaned.startswith(PROMPT):
            cleaned = cleaned[1:].strip()
        lines.append(cleaned)
    return "\n".join(lines).strip()


def useful_lines(stdout: str) -> list[str]:
    """Devolve as linhas não vazias, sem espaços nas pontas, que não começam com "%"."""
    return [
        line.strip() for line in stdout.splitlines() if line.strip() and not line.strip().startswith(PROMPT)
    ]


def _is_address_candidate(line: str) -> bool:
    """Diz se a linha pode ser o endereço: não é eco de comando, nem "exit", nem erro de canal."""
    if not line or line.startswith(ECHO_PREFIXES):
        return False
    return line != "exit" and NO_CHANNEL not in line


def parse_server_address(stdout: str) -> AddressParse:
    """Escolhe o endereço pela última linha útil; sem nenhuma, usa a última linha (lto_writer.py:404)."""
    for line in reversed(stdout.strip().splitlines()):
        candidate = line.strip()
        if _is_address_candidate(candidate):
            return AddressParse(candidate, "última linha que não é eco de comando")
    return AddressParse(stdout.strip().splitlines()[-1].strip(), "nenhuma linha útil; usada a última linha")


def parse_pool_list(stdout: str) -> PoolInfo:
    """Lê pool, enabled, mediatype, usage e os dois últimos números da última linha (lto_writer.py:459)."""
    lines = useful_lines(stdout)
    last_line = lines[-1] if lines else ""
    parts = last_line.split() if last_line else []
    pool_name = parts[0] if parts and parts[0] not in EMPTY_POOL_NAMES else ""
    enabled = parts[1] if len(parts) >= 2 else "1"
    mediatype = parts[2] if len(parts) >= 3 else ""
    usage = parts[3] if len(parts) >= 4 else ""
    totalsize, usedsize = _pool_sizes(parts)
    return PoolInfo(pool_name, enabled, mediatype, usage, totalsize, usedsize, last_line, len(parts))


def _pool_sizes(parts: list[str]) -> tuple[int, int]:
    """Lê totalsize e usedsize dos dois últimos campos; com menos de 6 campos ficam em zero."""
    totalsize = 0
    usedsize = 0
    if len(parts) >= 6:
        try:
            totalsize = int(parts[-2])
            usedsize = int(parts[-1])
        except ValueError:
            pass  # como no legado: se só o último falhar, o totalsize já lido é mantido
    return totalsize, usedsize


def parse_job_id(stdout: str) -> JobIdParse:
    """Lê o Job ID da última linha; se não for só dígitos, procura 4 a 8 dígitos de trás para frente."""
    job_lines = useful_lines(stdout)
    job_id = job_lines[-1] if job_lines else ""
    if job_id and (job_id.isdigit() or re.match(r"^\d+$", job_id)):
        return JobIdParse(job_id, False, job_id, "última linha útil só com dígitos")
    for line in reversed(job_lines):
        match = _JOB_ID_FALLBACK_RE.search(line)
        if match:
            return JobIdParse(match.group(1), True, line, "regex de 4 a 8 dígitos em linha com outro texto")
    return JobIdParse("", False, job_id, "nenhuma linha com número de 4 a 8 dígitos")


def _safe_int(text: str) -> int:
    """Converte para inteiro; qualquer falha vale 0 (como o legado)."""
    try:
        return int(text.strip())
    except Exception:
        return 0


def _monitor_line(out_mon: str) -> str:
    """Devolve a primeira linha que começa com "P5_MON|" (já sem o "%" da frente); vazio se não houver."""
    for line in out_mon.splitlines():
        line_s = line.strip()
        if line_s.startswith(PROMPT):
            line_s = line_s[1:].strip()
        if line_s.startswith(MONITOR_PREFIX):
            return line_s
    return ""


def _status_word(out_mon: str) -> str:
    """Devolve a primeira linha que é só uma palavra de status conhecida; vazio se não houver."""
    for line in out_mon.splitlines():
        l_clean = line.strip().lower()
        if l_clean in STATUS_WORDS:
            return l_clean
    return ""


def parse_monitor_output(out_mon: str) -> MonitorReading:
    """Lê status, KB, arquivos e report da linha P5_MON; status fraco usa a saída inteira como report."""
    status, current_kb, current_files, report_text = "waiting", 0, 0, ""
    line = _monitor_line(out_mon)
    source = "sem linha P5_MON"
    if line:
        parts = line.split("|", 4)
        source = "linha P5_MON"
        if len(parts) >= 2:
            status = parts[1].strip().lower()
        if len(parts) >= 3:
            current_kb = _safe_int(parts[2])
        if len(parts) >= 4:
            current_files = _safe_int(parts[3])
        if len(parts) >= 5:
            report_text = parts[4].strip()
    if status in FALLBACK_STATUSES:
        word = _status_word(out_mon)
        if word:
            status = word
            source += " + palavra de status solta"
        report_text = out_mon
        source += " (report = saída inteira)"
    return MonitorReading(status, current_kb, current_files, report_text, source, line)


def parse_completion(out_comp: str) -> CompletionParse:
    """Devolve a última linha útil em minúsculas; sem linha útil, "unknown" (lto_writer.py:761)."""
    comp_lines = useful_lines(out_comp)
    if not comp_lines:
        return CompletionParse(UNKNOWN_COMPLETION, False)
    return CompletionParse(comp_lines[-1].lower(), True)

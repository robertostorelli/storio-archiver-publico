"""Contas do monitor: velocidade, bytes gravados, percentual e tempo restante (funções puras)."""

from __future__ import annotations

import re
from typing import NamedTuple

DONE_STATUSES: tuple[str, ...] = ("completed", "finished")
_SPEED_RE = re.compile(r"([\d.,]+)\s*([KMG]B/(?:s|sec))", re.IGNORECASE)
_TRANSFERRED_RE = re.compile(r"([\d.,]+)\s*(TB|GB|MB)(?!\s*/(?:s|sec))", re.IGNORECASE)
_PERCENT_SIGN_RE = re.compile(r"(\d+)%")
_PERCENT_DONE_RE = re.compile(r"percent\s+done:\s*(\d+)", re.IGNORECASE)
_UNIT_BYTES = (("TB", 1024**4), ("GB", 1024**3), ("MB", 1024**2))


class Sample(NamedTuple):
    """Números de um ciclo do monitor e de onde cada um saiu (para o log de decisão)."""

    elapsed: float
    speed_mb: float
    speed_source: str
    current_bytes: int
    bytes_source: str
    pct: int
    pct_source: str
    eta: int
    eta_source: str


def base_duration(
    total_bytes: int, file_count: int, write_speed_mb: float, overhead_per_file: float
) -> float:
    """Estima a duração total pela velocidade configurada; velocidade zero levanta ZeroDivisionError."""
    return (total_bytes / (write_speed_mb * 1024 * 1024)) + (file_count * overhead_per_file)


def simulated_eta(est_total: float, pct: int) -> float:
    """Tempo restante da gravação simulada, proporcional ao que falta (lto_writer.py:566)."""
    return (est_total * (100 - pct) / 100) if pct > 0 else est_total


def speed_from_text(out_mon: str) -> float:
    """Lê a velocidade do texto do P5 (ex.: "198.38 MB/sec") em MB/s; sem número válido, 0."""
    match = _SPEED_RE.search(out_mon)
    if not match:
        return 0.0
    try:
        num_val = float(match.group(1).replace(",", "."))
        unit = match.group(2).upper()
        if "GB" in unit:
            return num_val * 1024.0
        if "KB" in unit:
            return num_val / 1024.0
        return num_val
    except Exception:
        return 0.0


def measure_speed(
    out_mon: str, current_kb: int, last_kb: int | None, last_kb_time: float | None, now: float, elapsed: float
) -> tuple[float, str]:
    """Escolhe a velocidade: texto do P5, depois variação de KB entre ciclos, depois média desde o início."""
    p5_speed_mb = speed_from_text(out_mon)
    source = "texto do P5" if p5_speed_mb > 0.0 else "sem dado"
    if p5_speed_mb <= 0.0 and current_kb > 0:
        if last_kb is not None and last_kb_time is not None:
            dt = now - last_kb_time
            dkb = current_kb - last_kb
            if dt > 0 and dkb > 0:
                p5_speed_mb = (dkb / 1024.0) / dt
                source = "variação de KB entre ciclos"
        if p5_speed_mb <= 0.0 and elapsed > 0:
            p5_speed_mb = (current_kb / 1024.0) / elapsed
            source = "média desde o início"
    return p5_speed_mb, source


def bytes_from_report(report_text: str) -> int:
    """Lê do report um volume como "151.34 GB" (nunca uma velocidade) em bytes; sem número válido, 0."""
    match = _TRANSFERRED_RE.search(report_text)
    if not match:
        return 0
    try:
        val_tr = float(match.group(1).replace(",", "."))
        u_tr = match.group(2).upper()
        for unit, factor in _UNIT_BYTES:
            if unit in u_tr:
                return int(val_tr * factor)
    except Exception:
        pass
    return 0


def measure_bytes(current_kb: int, report_text: str) -> tuple[int, str]:
    """Bytes gravados: KB do job vezes 1024; com zero KB, tenta o volume escrito no report."""
    current_bytes = current_kb * 1024 if current_kb > 0 else 0
    if current_bytes != 0:
        return current_bytes, "totalkbytes do job"
    from_report = bytes_from_report(report_text)
    return from_report, "texto do report" if from_report else "sem dado"


def measure_percent(total_bytes: int, current_bytes: int, report_text: str, status: str) -> tuple[int, str]:
    """Percentual: bytes/total com teto 99, depois o maior "%" do report; job concluído vale 100."""
    pct = 0
    source = "sem dado"
    if total_bytes > 0 and current_bytes > 0:
        pct = int((current_bytes / total_bytes) * 100)
        pct = min(99, max(0, pct))
        source = "bytes gravados / total (teto 99)"
    m_pct = _PERCENT_SIGN_RE.search(report_text) or _PERCENT_DONE_RE.search(report_text)
    if m_pct:
        explicit = int(m_pct.group(1))
        if explicit > pct:
            source = "percentual escrito no report"
        pct = max(pct, explicit)
    if status in DONE_STATUSES:
        return 100, "status de conclusão"
    return pct, source


def estimate_eta(
    speed_mb: float, total_bytes: int, current_bytes: int, pct: int, elapsed: float, base: float
) -> tuple[int, str]:
    """Tempo restante: pelo que falta e pela velocidade; senão pelo percentual; senão pela estimativa."""
    if speed_mb > 0 and total_bytes > 0:
        rem_bytes = max(0, total_bytes - current_bytes)
        return int(rem_bytes / (speed_mb * 1024 * 1024)), "bytes restantes / velocidade"
    if pct > 0 and elapsed > 0:
        return int((elapsed / pct) * (100 - pct)), "proporção do percentual"
    return max(0, int(base - elapsed)), "duração estimada pela configuração"


def compute_sample(
    out_mon: str,
    report_text: str,
    status: str,
    current_kb: int,
    last_kb: int | None,
    last_kb_time: float | None,
    now: float,
    elapsed: float,
    total_bytes: int,
    base: float,
) -> Sample:
    """Faz as contas de um ciclo na mesma ordem do legado (lto_writer.py:647-716)."""
    speed_mb, speed_source = measure_speed(out_mon, current_kb, last_kb, last_kb_time, now, elapsed)
    current_bytes, bytes_source = measure_bytes(current_kb, report_text)
    pct, pct_source = measure_percent(total_bytes, current_bytes, report_text, status)
    eta, eta_source = estimate_eta(speed_mb, total_bytes, current_bytes, pct, elapsed, base)
    return Sample(
        elapsed, speed_mb, speed_source, current_bytes, bytes_source, pct, pct_source, eta, eta_source
    )

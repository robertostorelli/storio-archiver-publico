"""Formatações que o legado fazia na tela e na varredura: tempo restante, GB e bytes com ponto de milhar."""

from __future__ import annotations

BYTES_PER_GB = 1024**3
ETA_DONE = "Finalizado"
BYTES_SUFFIX = " B"


def format_eta(seconds: float) -> str:
    """Formata o tempo restante como "HH:MM:SS", "MM:SS" ou "Finalizado" (gui.py:957-964)."""
    if seconds <= 0:
        return ETA_DONE
    hours, remainder = divmod(int(seconds), 3600)
    minutes, secs = divmod(remainder, 60)
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def format_gb(size_bytes: float) -> str:
    """Formata bytes como GB com uma casa decimal, ex.: "12.3 GB" (gui.py:1000-1001)."""
    return f"{size_bytes / BYTES_PER_GB:.1f} GB"


def format_thousands_br(value: int) -> str:
    """Formata o número com ponto como separador de milhar, ex.: 1234567 vira "1.234.567"."""
    return f"{value:,}".replace(",", ".")


def format_bytes_br(value: int) -> str:
    """Formata bytes com ponto de milhar e o sufixo " B", ex.: "1.234.567 B" (scanner.py:621 e 632)."""
    return format_thousands_br(value) + BYTES_SUFFIX

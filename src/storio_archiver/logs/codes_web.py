"""Códigos estáveis de log das rotas da web acrescentados no M2 (WEB-*), somados em codes.py."""

from __future__ import annotations


def _info(level: str, pt: str, en: str) -> dict[str, str]:
    """Monta a ficha de um código (mesmo formato de logs/codes.py)."""
    return {"level": level, "pt": pt, "en": en}


WEB_CODES: dict[str, dict[str, str]] = {
    "WEB-EXPORT-FAIL": _info(
        "WARNING",
        "A exportação da varredura falhou ao montar o CSV.",
        "The scan export failed while building the CSV.",
    ),
}

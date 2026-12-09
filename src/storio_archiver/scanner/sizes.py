"""Leitura de tamanhos escritos por pessoas ("152 GB", "51,4 GB", "1518.5") em bytes (scanner.py:14-70).

O legado define esta função e não a usa em lugar nenhum; ela foi portada para nada se perder.
"""

from __future__ import annotations

import re
from typing import Any

EMPTY_TEXTS = ("nan", "none", "--", "")
UNITS = (("TB", 1024**4), ("GB", 1024**3), ("MB", 1024**2), ("KB", 1024))
BARE_NUMBER_GB_LIMIT = 50000
_NOT_NUMBER_RE = re.compile(r"[^\d.,]")
_NOT_DIGIT_RE = re.compile(r"[^\d]")


def _scaled(text: str, factor: int) -> int | None:
    """Lê o número de um texto com unidade (vírgula vale ponto) e multiplica pelo fator; None se inválido."""
    num_str = _NOT_NUMBER_RE.sub("", text).replace(",", ".")
    try:
        return int(float(num_str) * factor)
    except Exception:
        return None


def _plain_bytes(text: str) -> int | None:
    """Lê um texto em bytes ("123 B"): junta só os dígitos; None se não houver nenhum."""
    try:
        return int(_NOT_DIGIT_RE.sub("", text))
    except Exception:
        return None


def _bare_number(text: str) -> int | None:
    """Lê um número sem unidade: abaixo de 50000 é tratado como GB; daí para cima, como bytes."""
    clean_num = text.replace(" ", "")
    if clean_num.isdigit():
        val = int(clean_num)
        return int(val * (1024**3)) if val < BARE_NUMBER_GB_LIMIT else val
    try:
        val_float = float(clean_num.replace(",", "."))
    except Exception:
        return None
    try:
        return int(val_float * (1024**3)) if val_float < BARE_NUMBER_GB_LIMIT else int(val_float)
    except Exception:
        return None


def parse_size_to_bytes(size_val: Any) -> int | None:
    """Interpreta um tamanho em TB, GB, MB, KB, B ou número puro e devolve bytes; None se não der."""
    if size_val is None:
        return None
    text = str(size_val).strip()
    if not text or text.lower() in EMPTY_TEXTS:
        return None
    upper = text.upper()
    for unit, factor in UNITS:
        if unit in upper:
            return _scaled(text, factor)
    if "B" in upper:
        return _plain_bytes(text)
    return _bare_number(text)

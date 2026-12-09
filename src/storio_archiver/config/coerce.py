"""Conversões tolerantes de texto para número: valor inválido vira o padrão, com aviso."""

from __future__ import annotations

import logging

LOG = logging.getLogger("storio.archiver.config")
CODE_INVALID = "CONFIG-INVALID"


def warn_invalid(message: str) -> None:
    """Registra um aviso de valor inválido com o código estável CONFIG-INVALID."""
    LOG.warning(message, extra={"code": CODE_INVALID})


def to_int(value: str, default: int, key: str, minimum: int | None = None, maximum: int | None = None) -> int:
    """Converte com int() como o legado; inválido ou fora da faixa cai no padrão com aviso."""
    try:
        number = int(value)
    except ValueError:
        warn_invalid(f"Valor inválido em '{key}' ({value!r}): usando o padrão {default}.")
        return default
    if (minimum is not None and number < minimum) or (maximum is not None and number > maximum):
        warn_invalid(f"Valor fora da faixa em '{key}' ({value!r}): usando o padrão {default}.")
        return default
    return number


def to_float(value: str, default: float, key: str) -> float:
    """Converte com float() como o legado; inválido cai no padrão com aviso."""
    try:
        return float(value)
    except ValueError:
        warn_invalid(f"Valor inválido em '{key}' ({value!r}): usando o padrão {default}.")
        return default

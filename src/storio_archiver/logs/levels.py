"""Níveis de log do Storio-Archiver: os do Python mais TRACE e SUCCESS."""

from __future__ import annotations

import logging

TRACE = 5
SUCCESS = 25

LEVELS: dict[str, int] = {
    "TRACE": TRACE,
    "DEBUG": logging.DEBUG,
    "INFO": logging.INFO,
    "SUCCESS": SUCCESS,
    "WARNING": logging.WARNING,
    "ERROR": logging.ERROR,
    "CRITICAL": logging.CRITICAL,
}
ALIASES: dict[str, str] = {"WARN": "WARNING", "FATAL": "CRITICAL"}
LEVEL_NAMES: tuple[str, ...] = tuple(LEVELS)


def register_levels() -> None:
    """Registra TRACE e SUCCESS no logging do Python (pode ser chamada mais de uma vez)."""
    logging.addLevelName(TRACE, "TRACE")
    logging.addLevelName(SUCCESS, "SUCCESS")


def level_from_name(name: str) -> int:
    """Converte o nome de um nível ("trace", "SUCCESS", "warning"...) no número dele."""
    key = str(name).strip().upper()
    key = ALIASES.get(key, key)
    if key not in LEVELS:
        raise ValueError(f"Nível de log desconhecido: {name!r}. Use um de: {', '.join(LEVEL_NAMES)}.")
    return LEVELS[key]


def level_name(level: int) -> str:
    """Devolve o nome oficial do nível: o maior nível conhecido que não passa do número dado."""
    chosen = "TRACE"
    for name, number in LEVELS.items():
        if number <= level:
            chosen = name
    return chosen

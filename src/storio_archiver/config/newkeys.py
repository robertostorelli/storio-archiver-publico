"""Chaves novas do config.ini (web_*, log_*, p5_plan_id, p5_client, path_map_*); o legado as ignora."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from storio_archiver.config.coerce import to_int, warn_invalid
from storio_archiver.config.model import Settings

NEW_TRUE = ("true", "1", "yes", "on")
LANGUAGES = ("pt-BR", "en-US")
UI_SCALES = (90, 100, 115, 130, 150)
LOG_LEVELS = ("TRACE", "DEBUG", "INFO", "SUCCESS", "WARNING", "ERROR", "CRITICAL")
PATH_MAP_PREFIX = "path_map_"


def new_fields(flat: Mapping[str, str]) -> dict[str, Any]:
    """Monta os campos novos de Settings; chave ausente, vazia ou inválida usa o padrão."""
    return {
        "p5_plan_id": _text(flat, "p5_plan_id", Settings.p5_plan_id),
        "p5_client": _text(flat, "p5_client", Settings.p5_client),
        "web_port": _number(flat, "web_port", Settings.web_port, 1, 65535),
        "web_lan_access": _flag(flat, "web_lan_access", Settings.web_lan_access),
        "web_lan_allow_control": _flag(flat, "web_lan_allow_control", Settings.web_lan_allow_control),
        "web_password_hash": flat.get("web_password_hash", Settings.web_password_hash),
        "web_https": _flag(flat, "web_https", Settings.web_https),
        "web_language": _choice(flat, "web_language", Settings.web_language, LANGUAGES),
        "web_ui_scale": _ui_scale(flat),
        "log_level_ingest": _choice(flat, "log_level_ingest", Settings.log_level_ingest, LOG_LEVELS),
        "log_level_jsonl": _choice(flat, "log_level_jsonl", Settings.log_level_jsonl, LOG_LEVELS),
        "log_level_transcript": _choice(
            flat, "log_level_transcript", Settings.log_level_transcript, LOG_LEVELS
        ),
        "log_max_mb": _number(flat, "log_max_mb", Settings.log_max_mb, 1, 10240),
        "log_backups": _number(flat, "log_backups", Settings.log_backups, 0, 1000),
        "path_map": parse_path_map(flat),
    }


def parse_path_map(flat: Mapping[str, str]) -> dict[str, str]:
    """Lê as chaves path_map_<letra> como {"<LETRA>:": caminho no servidor}."""
    result: dict[str, str] = {}
    for key in sorted(flat):
        if not key.startswith(PATH_MAP_PREFIX):
            continue
        letter, target = key[len(PATH_MAP_PREFIX) :], flat[key].strip()
        if len(letter) != 1 or not letter.isascii() or not letter.isalpha():
            warn_invalid(f"Chave '{key}' ignorada: use path_map_<letra da unidade>.")
        elif target:
            result[letter.upper() + ":"] = target
    return result


def _text(flat: Mapping[str, str], key: str, default: str) -> str:
    """Lê um texto; ausente ou vazio usa o padrão."""
    return flat.get(key, "").strip() or default


def _flag(flat: Mapping[str, str], key: str, default: bool) -> bool:
    """Lê um sim/não ("true", "1", "yes", "on"); ausente ou vazio usa o padrão."""
    value = flat.get(key, "").strip()
    return value.lower() in NEW_TRUE if value else default


def _number(flat: Mapping[str, str], key: str, default: int, minimum: int, maximum: int) -> int:
    """Lê um inteiro dentro da faixa; ausente, vazio ou inválido usa o padrão."""
    value = flat.get(key, "").strip()
    return to_int(value, default, key, minimum, maximum) if value else default


def _choice(flat: Mapping[str, str], key: str, default: str, options: tuple[str, ...]) -> str:
    """Lê uma opção de uma lista fechada, sem diferenciar maiúsculas; inválida usa o padrão."""
    value = flat.get(key, "").strip()
    if not value:
        return default
    for option in options:
        if option.lower() == value.lower():
            return option
    warn_invalid(f"Valor inválido em '{key}' ({value!r}): usando o padrão {default}.")
    return default


def _ui_scale(flat: Mapping[str, str]) -> int:
    """Lê o tamanho da interface (90, 100, 115, 130 ou 150); outro valor usa 100."""
    scale = _number(flat, "web_ui_scale", Settings.web_ui_scale, 1, 1000)
    if scale in UI_SCALES:
        return scale
    warn_invalid(f"Valor inválido em 'web_ui_scale' ({scale!r}): usando o padrão {Settings.web_ui_scale}.")
    return Settings.web_ui_scale

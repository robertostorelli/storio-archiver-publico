"""Apoio das configurações: formato do runtime, conferência de valores, retrato e abertura de pasta."""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

from storio_archiver.config.model import Settings
from storio_archiver.config.newkeys import LANGUAGES, LOG_LEVELS, UI_SCALES
from storio_archiver.config.store import ConfigStore, bool_text, valid_time
from storio_archiver.core.events import EventBus
from storio_archiver.services.settings_texts import ssh_text

SECTION_WEB = "Web"
SECTION_LOG = "Log"
LOG_DESTINATIONS = ("ingest", "jsonl", "transcript", "screen")
UNSAVED_DESTINATIONS = ("screen",)  # a tela não tem chave no config.ini
LEVEL_TRACE = "TRACE"
HASH_PREFIX = "scrypt"
HASH_PARTS = 6
HEX_DIGITS = frozenset("0123456789abcdefABCDEF")

SAVED = "saved"
UNCHANGED = "unchanged"
INVALID = "invalid"
NO_CONFIG = "no_config"
WRITE_FAILED = "write_failed"
OPENED = "ok"


class PathsLike(Protocol):
    """Os caminhos do app como as configurações os enxergam (core.paths.AppPaths atende)."""

    data_dir: Path
    config_file: Path
    portable: bool


class ClockLike(Protocol):
    """O relógio do app (core.clock.Clock atende)."""

    def now(self) -> datetime:
        """Devolve a hora local atual."""
        ...


class LoggingLike(Protocol):
    """O log montado nesta execução (logs.setup.LoggingRuntime atende)."""

    def set_level(self, destination: str, level: str) -> None:
        """Troca na hora o nível de um destino."""
        ...

    def levels(self) -> dict[str, str]:
        """Devolve o nível atual de cada destino ligado."""
        ...


class ServiceRuntime(Protocol):
    """O runtime do app como as configurações o enxergam (app.bootstrap.Runtime atende)."""

    paths: PathsLike
    store: ConfigStore
    bus: EventBus
    clock: ClockLike
    logging: LoggingLike


def clean_times(start: str, end: str) -> tuple[str, str] | None:
    """Confere os dois horários (HH:MM, sem espaços nas pontas); um vazio ou fora do formato dá None."""
    first, last = (start or "").strip(), (end or "").strip()
    if not first or not last:
        return None
    try:
        return valid_time(first), valid_time(last)
    except ValueError:
        return None


def valid_language(language: str) -> bool:
    """Diz se o idioma é um dos dois aceitos ("pt-BR" ou "en-US")."""
    return language in LANGUAGES


def valid_scale(scale: object) -> bool:
    """Diz se o tamanho da interface é um dos cinco aceitos (número inteiro de verdade)."""
    return isinstance(scale, int) and not isinstance(scale, bool) and scale in UI_SCALES


def valid_hash(hashed: object) -> bool:
    """Confere o formato do hash da senha: "scrypt$n$r$p$salt$hash", números e hexadecimais."""
    parts = hashed.split("$") if isinstance(hashed, str) else []
    if len(parts) != HASH_PARTS or parts[0] != HASH_PREFIX:
        return False
    numbers_ok = all(part.isascii() and part.isdigit() for part in parts[1:4])
    return numbers_ok and all(part and set(part) <= HEX_DIGITS for part in parts[4:])


def clean_level(level: object, debug: bool) -> str:
    """Devolve o nível em maiúsculas se ele é aceito ("" se não for; TRACE só com o debug ligado)."""
    name = str(level or "").strip().upper()
    if name not in LOG_LEVELS or (name == LEVEL_TRACE and not debug):
        return ""
    return name


def level_key(destination: str) -> str:
    """Devolve a chave do config.ini que guarda o nível do destino ("" para a tela, que não tem)."""
    return "" if destination in UNSAVED_DESTINATIONS else f"log_level_{destination}"


def stored_text(settings: Settings, key: str) -> str:
    """Devolve o valor atual de uma chave nova como ele é gravado no config.ini (sim/não em minúsculas)."""
    value = getattr(settings, key)
    return bool_text(value) if isinstance(value, bool) else str(value)


def base_snapshot(settings: Settings, portable: bool) -> dict[str, Any]:
    """Monta a parte do retrato que vem só da configuração (sem caminho, sem hash e sem texto de erro)."""
    return {
        "config_exists": bool(settings.config_exists),
        "portable": bool(portable),
        "p5_ip": settings.p5_ip,
        "p5_volume": settings.p5_volume,
        "use_ssh": bool(settings.use_ssh),
        "ssh_text": ssh_text(settings),
        "spreadsheet_page": settings.spreadsheet_page,
        "spreadsheet_id": settings.masked()["spreadsheet_id"],
        "processar_logado": bool(settings.processar_logado),
        "scheduler_enabled": bool(settings.scheduler_enabled),
        "scheduler_start": settings.scheduler_start,
        "scheduler_end": settings.scheduler_end,
        "debug": bool(settings.debug),
        "language": settings.web_language,
        "ui_scale": int(settings.web_ui_scale),
        "port": int(settings.web_port),
        "lan_access": bool(settings.web_lan_access),
        "lan_allow_control": bool(settings.web_lan_allow_control),
        "password_set": bool(settings.web_password_hash),
        "https": bool(settings.web_https),
    }


def clean_source(source: object) -> str:
    """Limpa o caminho digitado na importação: sem espaços nem aspas nas pontas."""
    return str(source or "").strip().strip("\"'").strip()


def open_folder(path: Path) -> None:
    """Abre a pasta no gerenciador de arquivos do sistema (Windows, Mac ou xdg-open)."""
    if sys.platform == "win32":
        os.startfile(str(path))  # type: ignore[attr-defined]  # noqa: S606 - pasta do próprio app
        return
    command = "open" if sys.platform == "darwin" else "xdg-open"
    subprocess.Popen(  # noqa: S603 - comando fixo; o caminho é a pasta de dados do app
        [command, str(path)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


Opener = Callable[[Path], None]
Addresses = Callable[[], list[str]]

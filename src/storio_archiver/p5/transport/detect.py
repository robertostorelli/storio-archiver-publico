"""Descoberta do executável nsdchat local: configuração, ambiente, caminhos padrão e, por fim, o PATH."""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from typing import Any

from storio_archiver.p5.journal import P5Log

ENV_VAR = "NSDCHAT_PATH"
FALLBACK = "nsdchat"
WINDOWS_PATHS: tuple[str, ...] = (
    r"C:\Program Files\ARCHIWARE\Data_Lifecycle_Management_Suite\bin\nsdchat.exe",
    r"C:\Program Files\ARCHIWARE\P5\bin\nsdchat.exe",
    r"C:\Program Files\ARCHIWARE\P5\bin\nsdchat-64.exe",
)
UNIX_PATHS: tuple[str, ...] = (
    "/usr/local/aw/bin/nsdchat",
    "/usr/local/bin/nsdchat",
)
_FOUND_IN_CONFIG = "Executável nsdchat local encontrado pelo caminho configurado."
_FOUND_IN_ENV = "Executável nsdchat local encontrado via variável de ambiente NSDCHAT_PATH."
_FOUND_WINDOWS = "Executável nsdchat local detectado em caminho padrão do Windows."
_FOUND_UNIX = "Executável nsdchat local detectado em caminho padrão Unix."
_NOT_FOUND = "Utilitário nsdchat local não foi encontrado em caminhos padrão."
_NOT_FOUND_DEV = "Fallback usando 'nsdchat' genérico no PATH"


def detect_nsdchat(
    config: Mapping[str, Any],
    env: Mapping[str, str],
    exists: Callable[[str], bool] = os.path.exists,
    os_name: str = os.name,
) -> str:
    """Devolve o nsdchat local, na mesma ordem de busca do legado (lto_writer.py:128)."""
    log = P5Log(config)
    config_path = config.get("nsdchat_path")
    if config_path and _probe(log, exists, config_path, "config"):
        log.inherited("info", _FOUND_IN_CONFIG, f"path={config_path}", code="P5-NSDCHAT-FOUND")
        return config_path
    env_path = env.get(ENV_VAR)
    if env_path and _probe(log, exists, env_path, "ambiente"):
        log.inherited("info", _FOUND_IN_ENV, f"path={env_path}", code="P5-NSDCHAT-FOUND")
        return env_path
    windows = os_name == "nt"
    for path in WINDOWS_PATHS if windows else UNIX_PATHS:
        if _probe(log, exists, path, "padrão"):
            message = _FOUND_WINDOWS if windows else _FOUND_UNIX
            log.inherited("info", message, f"path={path}", code="P5-NSDCHAT-FOUND")
            return path
    log.inherited("warning", _NOT_FOUND, _NOT_FOUND_DEV, code="P5-NSDCHAT-FALLBACK")
    return FALLBACK


def _probe(log: P5Log, exists: Callable[[str], bool], path: str, source: str) -> bool:
    """Testa um caminho candidato e registra o resultado (uma chamada a `exists`, como o legado)."""
    found = bool(exists(path))
    log.extra(
        "trace",
        "Caminho candidato do nsdchat testado.",
        f"origem={source}, path={path}, existe={found}",
        code="P5-NSDCHAT-PROBE",
        source=source,
        found=found,
    )
    return found

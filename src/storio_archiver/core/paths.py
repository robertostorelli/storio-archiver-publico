"""Onde ficam os arquivos: pasta de dados gravável e recursos somente leitura do pacote."""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

APP_DIR_NAME = "Storio-Archiver"
ENV_HOME = "STORIO_ARCHIVER_HOME"
CONFIG_NAME = "config.ini"


@dataclass(frozen=True)
class AppPaths:
    """Caminhos usados pelo app nesta execução."""

    data_dir: Path
    logs_dir: Path
    resource_dir: Path
    config_file: Path
    ingest_log: Path
    lock_file: Path
    portable: bool


def is_frozen() -> bool:
    """Diz se o app roda como executável empacotado."""
    return bool(getattr(sys, "frozen", False))


def package_dir() -> Path:
    """Devolve a pasta do pacote storio_archiver (no executável, dentro da pasta de extração)."""
    bundle = getattr(sys, "_MEIPASS", None)
    if is_frozen() and bundle:
        return Path(bundle) / "storio_archiver"
    return Path(__file__).resolve().parent.parent


def resource_dir() -> Path:
    """Devolve a pasta de recursos somente leitura (templates, static, locales)."""
    return package_dir() / "web"


def executable_dir() -> Path:
    """Devolve a pasta do executável; no Mac, a pasta que contém o .app."""
    exe = Path(sys.executable).resolve()
    for parent in exe.parents:
        if parent.suffix == ".app":
            return parent.parent
    return exe.parent


def user_data_dir(env: Mapping[str, str]) -> Path:
    """Devolve a pasta de dados do usuário conforme o sistema."""
    home = Path(env.get("HOME") or Path.home())
    if sys.platform == "win32":
        base = env.get("APPDATA") or str(home / "AppData" / "Roaming")
        return Path(base) / APP_DIR_NAME
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / APP_DIR_NAME
    base = env.get("XDG_DATA_HOME") or str(home / ".local" / "share")
    return Path(base) / APP_DIR_NAME.lower()


def dev_root() -> Path | None:
    """Devolve a raiz do repositório quando o app roda do código-fonte."""
    if is_frozen():
        return None
    root = Path(__file__).resolve().parents[3]
    return root if (root / "pyproject.toml").is_file() else None


def resolve_data_dir(cli_value: str | None, env: Mapping[str, str]) -> tuple[Path, bool]:
    """Escolhe a pasta de dados: (pasta, modo portátil)."""
    if cli_value:
        return Path(cli_value).expanduser().resolve(), False
    if env.get(ENV_HOME):
        return Path(env[ENV_HOME]).expanduser().resolve(), False
    if is_frozen() and (executable_dir() / CONFIG_NAME).is_file():
        return executable_dir(), True
    root = dev_root()
    if root is not None:
        return root, True
    return user_data_dir(env), False


def build_paths(cli_value: str | None = None, env: Mapping[str, str] | None = None) -> AppPaths:
    """Monta todos os caminhos do app sem criar nada no disco."""
    data_dir, portable = resolve_data_dir(cli_value, env if env is not None else os.environ)
    return AppPaths(
        data_dir=data_dir,
        logs_dir=data_dir / "logs",
        resource_dir=resource_dir(),
        config_file=data_dir / CONFIG_NAME,
        ingest_log=data_dir / "ingest.log",
        lock_file=data_dir / ".storio-archiver.lock",
        portable=portable,
    )


def resolve_relative(base: Path, value: str) -> Path:
    """Resolve um caminho relativo contra `base`; caminho absoluto fica como está."""
    candidate = Path(value).expanduser()
    return candidate if candidate.is_absolute() else base / candidate


def ensure_dirs(paths: AppPaths) -> None:
    """Cria a pasta de dados e a de logs (único ponto do app que cria pastas)."""
    paths.data_dir.mkdir(parents=True, exist_ok=True)
    paths.logs_dir.mkdir(parents=True, exist_ok=True)

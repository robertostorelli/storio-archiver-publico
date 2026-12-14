"""O .zip de suporte: os três logs (com as cópias giradas), a configuração mascarada e a versão."""

from __future__ import annotations

import platform
import zipfile
from collections.abc import Callable, Iterable, Iterator
from datetime import datetime
from pathlib import Path
from typing import Any

from storio_archiver.services.log_history import rotated_number

SUPPORT_DIR = "suporte"
ZIP_PREFIX = "storio-archiver-suporte-"
ZIP_SUFFIX = ".zip"
PARTIAL_SUFFIX = ".parcial"
ZIP_TIME_FORMAT = "%Y%m%d-%H%M%S"
LOGS_FOLDER = "logs"
JSONL_NAME = "storio-archiver.jsonl"
TRANSCRIPT_NAME = "p5-transcricao.log"
CRASH_NAME = "falhas.log"  # pilha das threads numa queda nativa (app/diagnostics.py)
CONFIG_ENTRY = "configuracao.txt"
VERSION_ENTRY = "versao.txt"

Redact = Callable[[str], str]


def zip_name(now: datetime) -> str:
    """Monta o nome do arquivo: storio-archiver-suporte-AAAAMMDD-HHMMSS.zip."""
    return f"{ZIP_PREFIX}{now.strftime(ZIP_TIME_FORMAT)}{ZIP_SUFFIX}"


def rotated(base: str, name: str) -> bool:
    """Diz se `name` é uma cópia girada de `base` ("ingest.log.3")."""
    return rotated_number(base, name) is not None


def family(current: Path) -> list[Path]:
    """Lista um arquivo de log e as cópias giradas dele (só arquivos comuns, com o nome exato)."""
    try:
        siblings = sorted(current.parent.iterdir())
    except OSError:
        return []
    wanted = [p for p in siblings if p.name == current.name or rotated(current.name, p.name)]
    return [path for path in wanted if path.is_file() and not path.is_symlink()]


def log_entries(ingest_log: Path, logs_dir: Path) -> Iterator[tuple[str, Path]]:
    """Devolve (nome dentro do zip, arquivo) dos três logs e do falhas.log; nada além deles entra."""
    for path in family(ingest_log):
        yield path.name, path
    for name in (JSONL_NAME, TRANSCRIPT_NAME, CRASH_NAME):
        for path in family(logs_dir / name):
            yield f"{LOGS_FOLDER}/{path.name}", path


def clear_old(folder: Path) -> None:
    """Apaga os .zip antigos (e restos de uma exportação interrompida) da pasta de suporte."""
    for path in list(folder.iterdir()):
        if path.name.startswith(ZIP_PREFIX) and path.name.endswith((ZIP_SUFFIX, PARTIAL_SUFFIX)):
            try:
                path.unlink(missing_ok=True)
            except OSError:  # no Windows, um download ainda em curso prende o arquivo: fica para a próxima
                continue


def add_log(archive: zipfile.ZipFile, entry: str, path: Path, redact: Redact) -> bool:
    """Copia um log para dentro do zip linha a linha, mascarando cada uma; arquivo ilegível fica de fora."""
    try:
        source = open(path, encoding="utf-8", errors="replace", newline="")
    except OSError:
        return False
    with source, archive.open(entry, "w", force_zip64=True) as target:
        for line in source:
            target.write(redact(line).encode("utf-8", "replace"))
    return True


def config_text(masked: dict[str, Any], redact: Redact) -> str:
    """Escreve a configuração mascarada, uma chave por linha, em ordem alfabética."""
    return "".join(redact(f"{key} = {masked[key]}") + "\n" for key in sorted(masked))


def version_text(version: str, mode: str) -> str:
    """Escreve a versão do app, o sistema, o Python e o modo de abertura."""
    lines = (
        f"versao = {version}",
        f"sistema = {platform.platform()}",
        f"python = {platform.python_version()}",
        f"modo = {mode}",
    )
    return "\n".join(lines) + "\n"


def write_zip(
    target: Path, logs: Iterable[tuple[str, Path]], texts: dict[str, str], redact: Redact
) -> list[str]:
    """Grava o zip em disco (primeiro com nome provisório) e devolve os nomes do que entrou."""
    partial = target.with_name(target.name + PARTIAL_SUFFIX)
    added: list[str] = []
    try:
        with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED) as archive:
            for entry, path in logs:
                if add_log(archive, entry, path, redact):
                    added.append(entry)
            for entry, text in texts.items():
                archive.writestr(entry, text)
                added.append(entry)
        partial.replace(target)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    return added

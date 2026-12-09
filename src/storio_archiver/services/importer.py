"""Importação do Bufalos: copia o config.ini, a chave que ele cita e o .env, sem sobrescrever nada."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any, Protocol

from storio_archiver.config.loader import CREDENTIAL_ALIASES, DOTENV_NAME, parse_ini_flat
from storio_archiver.logs.api import get_logger

LOG_AREA = "services"
CONFIG_NAME = "config.ini"
CODE_IMPORTED = "imported"
CODE_EXISTS = "exists"
CODE_NOT_FOUND = "not_found"
CODE_FAILED = "failed"


class PathsLike(Protocol):
    """Os caminhos do app como a importação os enxerga (core.paths.AppPaths atende)."""

    data_dir: Path
    config_file: Path


class CopyFailed(Exception):
    """Erro de disco ao copiar um arquivo da importação (guarda só o nome do arquivo e o tipo do erro)."""

    def __init__(self, name: str, cause: Exception) -> None:
        """Guarda o nome do arquivo que não pôde ser copiado e o erro original."""
        super().__init__(f"{name}: {type(cause).__name__}")
        self.name = name
        self.cause = cause


def import_bufalos(source: Path, paths: PathsLike) -> dict[str, Any]:
    """Copia a configuração do Bufalos para a pasta de dados; devolve {"code", "copied", "detail"}."""
    log = get_logger(LOG_AREA)
    if paths.config_file.exists():
        return _result(log, CODE_EXISTS, [], "")
    origin = _source_config(source)
    if origin is None:
        return _result(log, CODE_NOT_FOUND, [], "")
    copied: list[str] = []
    notes: list[str] = []
    try:
        _run(origin, paths, copied, notes)
    except CopyFailed as failure:
        dev = f"arquivo={failure.name} erro={type(failure.cause).__name__}: {failure.cause}"
        log.error("A importação do Bufalos parou no meio.", dev, code="SVC-IMPORT-FAIL")
        notes.append(f"Não foi possível copiar {failure.name} ({type(failure.cause).__name__}).")
        return _result(log, CODE_FAILED, copied, " ".join(notes))
    if CONFIG_NAME not in copied:
        return _result(log, CODE_EXISTS, copied, " ".join(notes))
    return _result(log, CODE_IMPORTED, copied, " ".join(notes))


def _result(log: Any, code: str, copied: list[str], detail: str) -> dict[str, Any]:
    """Registra o resultado (só nomes de arquivo, nunca o conteúdo) e monta a resposta."""
    dev = f"resultado={code} copiados={', '.join(copied) or '-'}"
    log.info("Importação do Bufalos avaliada.", dev, code="SVC-IMPORT", result=code, files=len(copied))
    return {"code": code, "copied": list(copied), "detail": detail}


def _source_config(source: Path) -> Path | None:
    """Acha o config.ini da origem (a pasta do Bufalos ou o próprio arquivo); None se não existir."""
    try:
        candidate = source / CONFIG_NAME if source.is_dir() else source
        return candidate if candidate.is_file() else None
    except (OSError, ValueError):
        return None


def _run(origin: Path, paths: PathsLike, copied: list[str], notes: list[str]) -> None:
    """Copia, nesta ordem, o config.ini, a credencial relativa e o .env; anota em `copied` o que entrou."""
    _make_dir(paths.data_dir, CONFIG_NAME)
    if not _copy_new(origin, paths.config_file, CONFIG_NAME):
        return
    copied.append(CONFIG_NAME)
    _copy_credential(origin, paths, copied, notes)
    dotenv = origin.parent / DOTENV_NAME
    if dotenv.is_file() and _copy_new(dotenv, paths.data_dir / DOTENV_NAME, DOTENV_NAME):
        copied.append(DOTENV_NAME)


def _copy_credential(origin: Path, paths: PathsLike, copied: list[str], notes: list[str]) -> None:
    """Copia a credencial citada no config.ini quando o caminho é relativo e fica dentro da pasta."""
    cited = _cited_credential(parse_ini_flat(origin))
    if not cited:
        return
    relative = Path(os.path.normpath(cited))
    name = relative.name
    if relative.is_absolute() or _has_drive(cited) or ".." in relative.parts:
        notes.append(f"A credencial {name} não foi copiada: o config.ini aponta para fora da pasta.")
        return
    found = origin.parent / relative
    if not found.is_file():
        notes.append(f"A credencial {name} citada no config.ini não foi achada na origem.")
        return
    target = paths.data_dir / relative
    _make_dir(target.parent, name)
    if _copy_new(found, target, name):
        copied.append(relative.as_posix())
    else:
        notes.append(f"A credencial {name} já existia na pasta de dados e foi mantida.")


def _cited_credential(flat: dict[str, str]) -> str:
    """Devolve a credencial citada pelos 4 apelidos, na ordem do legado ("" se nenhum estiver preenchido)."""
    for alias in CREDENTIAL_ALIASES:
        value = flat.get(alias, "").strip()
        if value:
            return value
    return ""


def _has_drive(text: str) -> bool:
    """Diz se o caminho tem unidade ou raiz do Windows (C:\\..., \\\\servidor\\...), em qualquer sistema."""
    return (len(text) > 1 and text[1] == ":" and text[0].isalpha()) or text.startswith(("\\", "/"))


def _make_dir(folder: Path, name: str) -> None:
    """Cria a pasta de destino; erro de disco vira CopyFailed com o nome do arquivo que iria para lá."""
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except (OSError, ValueError) as exc:  # ValueError: caminho com caractere nulo vindo do config.ini
        raise CopyFailed(name, exc) from exc


def _copy_new(source: Path, target: Path, name: str) -> bool:
    """Copia byte a byte só se o destino não existir (criação exclusiva); False = já existia, nada mudou."""
    try:
        with open(source, "rb") as reader:
            try:
                writer = open(target, "xb")
            except FileExistsError:
                return False
            try:
                with writer:
                    shutil.copyfileobj(reader, writer)
            except BaseException:
                _discard(target)  # cópia pela metade não fica: um config.ini truncado travaria a próxima
                raise
    except (OSError, ValueError) as exc:  # ValueError: caminho com caractere nulo vindo do config.ini
        raise CopyFailed(name, exc) from exc
    return True


def _discard(target: Path) -> None:
    """Apaga um arquivo que ficou pela metade; se nem isso der, segue (o erro original é o que importa)."""
    try:
        target.unlink(missing_ok=True)
    except OSError:
        return

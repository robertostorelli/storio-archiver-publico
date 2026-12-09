"""Resolução dos caminhos digitados: raiz de unidade, pasta de categoria ou projeto (scanner.py:83-195).

O texto dos caminhos segue a semântica do Windows em qualquer sistema (`core/winpath.py`); o disco é
acessado pelo caminho local (`ScanDeps.local`) e o resultado volta sempre na forma Windows original.
"""

from __future__ import annotations

import errno
import re
from pathlib import Path
from typing import NamedTuple

from storio_archiver.core.winpath import (
    WINDOWS_OS_NAME,
    win_child,
    win_name,
    win_parts,
    win_sort_key,
    win_str,
)
from storio_archiver.scanner.deps import ScanDeps
from storio_archiver.scanner.journal import ScanLog

DRIVE_ROOT_RE = re.compile(r"^[a-zA-Z]:[\\/]*$")
PROJECT_NAME_RE = re.compile(r"^\d{6}_")
BARE_ROOTS = ("/", "\\")
HIDDEN_PREFIXES = (".", "$")
SYSTEM_FOLDERS = ("System Volume Information", "$RECYCLE.BIN")
PROJECT_MIN_PARTS = 3
QUOTES = "'\""
TOO_LONG = "SCAN-RESOLVE-NAME-TOO-LONG"


class _Folder(NamedTuple):
    """Uma subpasta listada: o texto na forma Windows, o nome e o caminho local para acessar o disco."""

    text: str
    name: str
    local: Path


def is_drive_root(path_str: str) -> bool:
    """Verifica se o caminho informado é a raiz de uma unidade (ex.: "Y:\\", "Y:/", "Y:", "/" ou "\\")."""
    clean = path_str.strip()
    return bool(DRIVE_ROOT_RE.match(clean)) or clean in BARE_ROOTS


def is_project_folder(path_str: str) -> bool:
    """Diz se o caminho já é um projeto: nome começa com AAMMDD_ ou tem 3 partes ou mais (unidade inclusa)."""
    if PROJECT_NAME_RE.match(win_name(path_str)):
        return True
    return len(win_parts(path_str)) >= PROJECT_MIN_PARTS


def clean_input_path(path_str: str) -> str:
    """Tira espaços e aspas simples ou duplas das pontas do caminho digitado."""
    return path_str.strip().strip(QUOTES).strip()


def _is_visible(name: str) -> bool:
    """Diz se o nome da pasta entra na varredura (nomes que começam com "." ou "$" ficam de fora)."""
    return not name.startswith(HIDDEN_PREFIXES)


def _exists_and_is_dir(local: Path, deps: ScanDeps, log: ScanLog) -> bool:
    """Consulta o disco como o legado no Windows: lá, nome longo demais é só um caminho que não existe."""
    try:
        return local.exists() and local.is_dir()
    except OSError as exc:
        # Fora do Windows o sistema responde ENAMETOOLONG e o pathlib deixa o erro subir (derrubaria a
        # varredura inteira por causa de uma linha colada por engano). No Windows o pathlib ignora os
        # erros desse caso (nome inválido, caminho não achado) e devolve False; qualquer outro erro sobe.
        if deps.os_name == WINDOWS_OS_NAME or exc.errno != errno.ENAMETOOLONG:
            raise
        dev = f"erro={type(exc).__name__}: errno={exc.errno}, caracteres={len(str(local))}"
        log.extra("debug", "Nome longo demais para o disco; tratado como inexistente.", dev, code=TOO_LONG)
        return False


def _existing_dir(clean_path: str, deps: ScanDeps, log: ScanLog) -> Path | None:
    """Devolve o caminho local quando ele existe e é pasta; None quando não (offline ou simulação)."""
    local_text = deps.local(clean_path)
    local = deps.path_factory(local_text)
    found = _exists_and_is_dir(local, deps, log)
    dev = f"path='{clean_path}', local='{local_text}', existe_e_pasta={found}"
    log.extra("trace", "Caminho local consultado no disco.", dev, code="SCAN-RESOLVE-LOCAL")
    return local if found else None


def _subfolders(parent_text: str, parent_local: Path, with_system: bool) -> list[_Folder]:
    """Lista as subpastas visíveis de uma pasta (is_dir antes do filtro de nome, como o legado)."""
    found: list[_Folder] = []
    for child in parent_local.iterdir():
        name = child.name
        if not child.is_dir() or not _is_visible(name):
            continue
        if with_system and name in SYSTEM_FOLDERS:
            continue
        found.append(_Folder(win_child(parent_text, name), name, child))
    return found


def _root_projects(clean_path: str, root_local: Path, log: ScanLog) -> list[str]:
    """Percorre as categorias da raiz em ordem e junta os projetos de cada uma (scanner.py:140-156)."""
    found_projects: list[str] = []
    try:
        categories = _subfolders(win_str(clean_path), root_local, with_system=True)
        for category in sorted(categories, key=lambda item: win_sort_key(item.text)):
            try:
                projects = [item.text for item in _subfolders(category.text, category.local, False)]
                found_projects.extend(sorted(projects))
            except Exception as e_cat:
                msg = f"Não foi possível acessar a pasta de categoria '{category.name}': {e_cat}"
                log.inherited("warning", msg, "", code="SCAN-RESOLVE-CATEGORY-FAIL")
    except Exception as e_root:
        msg = f"Erro ao listar a raiz '{clean_path}': {e_root}"
        log.inherited("error", msg, "", code="SCAN-RESOLVE-ROOT-FAIL")
    return found_projects


def _resolve_root(clean_path: str, deps: ScanDeps, log: ScanLog) -> list[str]:
    """Caso 1: raiz de unidade; devolve os projetos de 2º nível ou a própria raiz se nada for achado."""
    msg = (
        f"Caminho identificado como Raiz de Unidade: '{clean_path}'. "
        "Varrendo categorias e projetos a partir do 1º nível..."
    )
    log.inherited("info", msg, f"root='{clean_path}'", code="SCAN-RESOLVE-ROOT")
    root_local = _existing_dir(clean_path, deps, log)
    if root_local is not None:
        found_projects = _root_projects(clean_path, root_local, log)
        if found_projects:
            count = len(found_projects)
            msg = f"Varredura da raiz '{clean_path}' concluída: {count} projetos encontrados."
            log.inherited("info", msg, f"count={count}", code="SCAN-RESOLVE-ROOT-DONE")
            return found_projects
    dev = f"path='{clean_path}', motivo={'sem projetos' if root_local is not None else 'raiz inacessível'}"
    log.extra("debug", "Raiz mantida como item único.", dev, code="SCAN-RESOLVE-KEPT")
    return [clean_path]


def _resolve_category(clean_path: str, deps: ScanDeps, log: ScanLog) -> list[str]:
    """Caso 2: pasta de categoria; devolve as subpastas em ordem ou o próprio caminho se não houver."""
    category_local = _existing_dir(clean_path, deps, log)
    reason = "não existe no disco"
    if category_local is not None:
        reason = "sem subpastas visíveis"
        try:
            subdirs = [item.text for item in _subfolders(win_str(clean_path), category_local, False)]
            if subdirs:
                count = len(subdirs)
                msg = (
                    f"Pasta de categoria identificada: '{clean_path}'. Encontrados {count} projetos contidos."
                )
                dev = f"category='{clean_path}', count={count}"
                log.inherited("info", msg, dev, code="SCAN-RESOLVE-CATEGORY")
                return sorted(subdirs)
        except Exception as e_sub:
            reason = "falha ao listar"
            msg = f"Erro ao listar subpastas de '{clean_path}': {e_sub}"
            log.inherited("warning", msg, "", code="SCAN-RESOLVE-SUBDIRS-FAIL")
    dev = f"path='{clean_path}', motivo={reason}"
    log.extra("debug", "Caminho mantido como item único.", dev, code="SCAN-RESOLVE-KEPT")
    return [clean_path]


def _project_reason(clean_path: str) -> str:
    """Explica, para o log, por qual critério o caminho foi tratado como projeto."""
    if PROJECT_NAME_RE.match(win_name(clean_path)):
        return "nome começa com AAMMDD_"
    return f"{len(win_parts(clean_path))} partes (3 ou mais)"


def resolve_single_path(
    path_str: str, expand_subdirs: bool = True, *, deps: ScanDeps, log: ScanLog
) -> list[str]:
    """Resolve um caminho pela hierarquia raiz → categoria → projeto e devolve a lista de projetos."""
    clean_path = clean_input_path(path_str)
    if not clean_path:
        return []
    if not expand_subdirs:
        dev = f"path='{clean_path}', motivo=expand_subdirs desligado"
        log.extra("trace", "Caminho usado sem expandir.", dev, code="SCAN-RESOLVE-DECISION")
        return [clean_path]
    if is_project_folder(clean_path):
        msg = f"Caminho identificado como Projeto individual: '{clean_path}'. Analisando projeto diretamente."
        log.inherited("info", msg, f"path='{clean_path}'", code="SCAN-RESOLVE-PROJECT")
        dev = f"path='{clean_path}', regra=projeto, motivo={_project_reason(clean_path)}"
        log.extra("trace", "Regra de resolução escolhida.", dev, code="SCAN-RESOLVE-DECISION")
        return [clean_path]
    is_root = is_drive_root(clean_path)
    dev = f"path='{clean_path}', regra={'raiz' if is_root else 'categoria'}"
    log.extra("trace", "Regra de resolução escolhida.", dev, code="SCAN-RESOLVE-DECISION")
    if is_root:
        return _resolve_root(clean_path, deps, log)
    return _resolve_category(clean_path, deps, log)


def parse_input_paths(
    text_input: str, expand_subdirs: bool = True, *, deps: ScanDeps, log: ScanLog
) -> list[str]:
    """Interpreta o texto (um caminho por linha), resolve cada linha e tira as repetições mantendo a ordem."""
    raw_lines = [clean_input_path(line) for line in text_input.strip().splitlines() if line.strip()]
    if not raw_lines:
        return []
    resolved_paths: list[str] = []
    for line in raw_lines:
        resolved_paths.extend(resolve_single_path(line, expand_subdirs, deps=deps, log=log))
    unique_paths = list(dict.fromkeys(resolved_paths))
    if len(unique_paths) != len(resolved_paths):
        dev = f"resolvidos={len(resolved_paths)}, unicos={len(unique_paths)}"
        log.extra("debug", "Caminhos repetidos retirados da lista.", dev, code="SCAN-INPUT-DUPLICATE")
    count = len(unique_paths)
    msg = f"Lista final de projetos para varredura: {count} item(ns)."
    log.inherited("info", msg, f"paths_count={count}", code="SCAN-INPUT-PARSED")
    return unique_paths

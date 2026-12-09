"""Apoio dos testes de arquitetura: acha os arquivos do pacote e lê o código sem importar nada do app."""

from __future__ import annotations

import ast
from collections.abc import Iterator
from functools import cache
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "src" / "storio_archiver"
DEFS = (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
FUNCS = (ast.FunctionDef, ast.AsyncFunctionDef)

Definicao = ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef


def python_files() -> list[Path]:
    """Lista os arquivos .py do pacote, em ordem estável."""
    files = [p for p in PACKAGE.rglob("*.py") if "__pycache__" not in p.parts]
    return sorted(files, key=lambda p: p.as_posix())


def rel(path: Path) -> str:
    """Devolve o caminho dentro do pacote (ex.: core/paths.py), usado nas listas de exceções."""
    return path.relative_to(PACKAGE).as_posix()


def local(path: Path, line: int = 0) -> str:
    """Devolve "arquivo:linha" a partir da raiz do repositório, para achar o problema com um clique."""
    name = path.relative_to(ROOT).as_posix()
    return f"{name}:{line}" if line else name


def module_name(path: Path) -> str:
    """Devolve o nome pontilhado do módulo (ex.: storio_archiver.core.paths)."""
    parts = list(path.relative_to(PACKAGE.parent).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


@cache
def source(path: Path) -> str:
    """Lê o texto de um arquivo (uma vez por sessão de testes)."""
    return path.read_text(encoding="utf-8")


@cache
def tree(path: Path) -> ast.Module:
    """Analisa um arquivo Python com ast (uma vez por sessão de testes)."""
    return ast.parse(source(path), filename=str(path))


def definicoes(node: ast.AST, prefixo: str = "") -> Iterator[tuple[str, Definicao]]:
    """Percorre classes e funções em qualquer profundidade: (nome qualificado, nó)."""
    for filho in ast.iter_child_nodes(node):
        if isinstance(filho, DEFS):
            yield prefixo + filho.name, filho
            yield from definicoes(filho, f"{prefixo}{filho.name}.")
        else:
            yield from definicoes(filho, prefixo)


def relatorio(titulo: str, itens: list[str], como_corrigir: str) -> str:
    """Monta a mensagem de falha: o que está errado, onde (arquivo:linha) e como corrigir."""
    linhas = [f"{titulo} ({len(itens)}):", *(f"  - {item}" for item in itens)]
    return "\n".join([*linhas, f"Como corrigir: {como_corrigir}"])


ARQUIVOS = python_files()
por_arquivo = pytest.mark.parametrize("path", ARQUIVOS, ids=[rel(p) for p in ARQUIVOS])

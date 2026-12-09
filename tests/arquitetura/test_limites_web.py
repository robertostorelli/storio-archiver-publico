"""Regra 2 também na web: todo .css, .html, .js e .json de web/ com no máximo 320 linhas."""

from __future__ import annotations

from pathlib import Path

import pytest

from ._comum import PACKAGE, local, rel, relatorio
from .test_limites import ARQUIVO_INTEIRO, EXCECOES, MAX_LINHAS_ARQUIVO

WEB = PACKAGE / "web"
EXTENSOES = (".css", ".html", ".js", ".json")


def arquivos_web() -> list[Path]:
    """Lista os arquivos de texto da web (folhas, templates, scripts e catálogos), em ordem estável."""
    files = [p for p in WEB.rglob("*") if p.suffix in EXTENSOES and "__pycache__" not in p.parts]
    return sorted(files, key=lambda p: p.as_posix())


ARQUIVOS_WEB = arquivos_web()


@pytest.mark.parametrize("path", ARQUIVOS_WEB, ids=[rel(p) for p in ARQUIVOS_WEB])
def test_arquivo_web_no_limite(path: Path) -> None:
    """Falha se a folha, o template, o script ou o catálogo passar de 320 linhas."""
    total = len(path.read_text(encoding="utf-8").splitlines())
    if f"{rel(path)}::{ARQUIVO_INTEIRO}" in EXCECOES:
        return
    correcao = (
        "divida o arquivo por assunto (outra folha na mesma camada, outro parcial, outro módulo ou outro "
        "catálogo da mesma área). Se não houver como, ponha a exceção em tests/arquitetura/test_limites.py."
    )
    itens = [
        f"{local(path, MAX_LINHAS_ARQUIVO + 1)}: o arquivo tem {total} linhas (máximo {MAX_LINHAS_ARQUIVO})"
    ]
    assert total <= MAX_LINHAS_ARQUIVO, relatorio("Arquivo da web acima do limite de linhas", itens, correcao)


def test_a_lista_cobre_todos_os_tipos() -> None:
    """A busca acha folhas, templates, scripts e catálogos (o teste não passa vazio)."""
    assert {p.suffix for p in ARQUIVOS_WEB} == set(EXTENSOES)

"""Regra 1: todo módulo, classe, função e método tem docstring com resumo na primeira linha."""

from __future__ import annotations

import ast
from pathlib import Path

from ._comum import definicoes, local, por_arquivo, relatorio, tree

COMO_CORRIGIR = (
    "escreva um docstring logo abaixo da linha indicada, com o resumo em português na PRIMEIRA linha, "
    'por exemplo: """Devolve a pasta de dados.""" (vale também para método de Protocol com corpo "...").'
)


def resumo(node: ast.AST) -> str:
    """Devolve a primeira linha do docstring do nó (vazio se não houver)."""
    doc = ast.get_docstring(node, clean=False)  # type: ignore[arg-type]
    return doc.split("\n", 1)[0].strip() if doc else ""


def sem_resumo(path: Path) -> list[str]:
    """Lista o módulo, as classes e as funções do arquivo que estão sem resumo."""
    arvore = tree(path)
    faltas = [] if resumo(arvore) else [f"{local(path, 1)}: o módulo não tem resumo"]
    for nome, node in definicoes(arvore):
        if not resumo(node):
            tipo = "a classe" if isinstance(node, ast.ClassDef) else "a função"
            faltas.append(f"{local(path, node.lineno)}: {tipo} {nome} não tem resumo")
    return faltas


@por_arquivo
def test_tudo_tem_resumo_na_primeira_linha(path: Path) -> None:
    """Falha se o módulo ou alguma classe, função ou método não tiver resumo."""
    faltas = sem_resumo(path)
    assert not faltas, relatorio("Docstring ausente ou com a primeira linha vazia", faltas, COMO_CORRIGIR)

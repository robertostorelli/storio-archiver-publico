"""Regra 2: função com no máximo 45 linhas e arquivo com no máximo 320 linhas."""

from __future__ import annotations

import ast
from pathlib import Path

from ._comum import ARQUIVOS, FUNCS, definicoes, local, por_arquivo, rel, relatorio, source, tree

MAX_LINHAS_FUNCAO = 45
MAX_LINHAS_ARQUIVO = 320
ARQUIVO_INTEIRO = "<arquivo>"

# Exceções justificadas. Chave "caminho::nome", com o caminho dentro do pacote:
#   "archive/flow.py::Flow.run"       -> função ou método (nome qualificado: Classe.metodo)
#   "p5/tcl/scripts.py::<arquivo>"   -> o arquivo inteiro
# O valor é a justificativa (obrigatória). Exceção que não é mais necessária faz o teste falhar.
EXCECOES: dict[str, str] = {}


def linhas_da_funcao(node: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    """Conta as linhas da função, do def ao fim, sem contar o docstring."""
    total = (node.end_lineno or node.lineno) - node.lineno + 1
    primeiro = node.body[0]
    if ast.get_docstring(node, clean=False) is not None:
        total -= (primeiro.end_lineno or primeiro.lineno) - primeiro.lineno + 1
    return total


def funcoes_grandes(path: Path) -> dict[str, tuple[int, int]]:
    """Devolve as funções acima do limite: chave da exceção -> (linha do def, linhas contadas)."""
    grandes: dict[str, tuple[int, int]] = {}
    for nome, node in definicoes(tree(path)):
        if isinstance(node, FUNCS) and linhas_da_funcao(node) > MAX_LINHAS_FUNCAO:
            grandes[f"{rel(path)}::{nome}"] = (node.lineno, linhas_da_funcao(node))
    return grandes


def linhas_do_arquivo(path: Path) -> int:
    """Conta as linhas do arquivo."""
    return len(source(path).splitlines())


@por_arquivo
def test_funcao_no_limite(path: Path) -> None:
    """Falha se alguma função ou método passar de 45 linhas (sem contar o docstring)."""
    grandes = funcoes_grandes(path)
    itens = [
        f"{local(path, linha)}: {chave.split('::')[1]} tem {total} linhas (máximo {MAX_LINHAS_FUNCAO})"
        for chave, (linha, total) in grandes.items()
        if chave not in EXCECOES
    ]
    correcao = (
        "divida a função em funções menores com nome claro (cada uma com seu resumo). Só se não houver "
        'como dividir, acrescente "caminho::nome": "justificativa" em EXCECOES, neste arquivo de teste.'
    )
    assert not itens, relatorio("Função acima do limite de linhas", itens, correcao)


@por_arquivo
def test_arquivo_no_limite(path: Path) -> None:
    """Falha se o arquivo passar de 320 linhas."""
    total = linhas_do_arquivo(path)
    if f"{rel(path)}::{ARQUIVO_INTEIRO}" in EXCECOES:
        return
    correcao = (
        "separe um assunto do arquivo em outro módulo da mesma camada. Só se não houver como separar, "
        f'acrescente "{rel(path)}::{ARQUIVO_INTEIRO}": "justificativa" em EXCECOES, neste arquivo de teste.'
    )
    itens = [
        f"{local(path, MAX_LINHAS_ARQUIVO + 1)}: o arquivo tem {total} linhas (máximo {MAX_LINHAS_ARQUIVO})"
    ]
    assert total <= MAX_LINHAS_ARQUIVO, relatorio("Arquivo acima do limite de linhas", itens, correcao)


def test_excecoes_tem_justificativa_e_ainda_sao_necessarias() -> None:
    """Falha se uma exceção estiver sem justificativa ou já puder sair da lista."""
    acima = {f"{rel(p)}::{ARQUIVO_INTEIRO}" for p in ARQUIVOS if linhas_do_arquivo(p) > MAX_LINHAS_ARQUIVO}
    for path in ARQUIVOS:
        acima.update(funcoes_grandes(path))
    sem_motivo = [f"{chave}: justificativa vazia" for chave, motivo in EXCECOES.items() if not motivo.strip()]
    sobrando = [
        f"{chave}: já está dentro do limite (ou não existe mais)" for chave in EXCECOES if chave not in acima
    ]
    correcao = "escreva a justificativa ou apague a entrada de EXCECOES em tests/arquitetura/test_limites.py."
    assert not sem_motivo + sobrando, relatorio("Exceção de limite inválida", sem_motivo + sobrando, correcao)

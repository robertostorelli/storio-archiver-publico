"""Regra 7: tipos anotados em toda assinatura pública e "from __future__ import annotations" no topo."""

from __future__ import annotations

import ast
from pathlib import Path

from ._comum import DEFS, FUNCS, definicoes, local, por_arquivo, relatorio, tree

COMO_CORRIGIR = (
    "anote o tipo de cada parâmetro e do retorno (-> None quando não devolve nada) e comece o módulo com "
    '"from __future__ import annotations", logo depois do docstring. Função de uso interno (nome com _ na '
    "frente) fica de fora desta cobrança."
)


def publica(nome: str) -> bool:
    """Diz se o nome qualificado é público: nenhuma parte começa com um só sublinhado (__init__ é público)."""
    return not any(p.startswith("_") and not p.startswith("__") for p in nome.split("."))


def sem_anotacao(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
    """Lista o que falta anotar na assinatura: nomes de parâmetro (fora self e cls) e "retorno"."""
    args = node.args
    todos = [*args.posonlyargs, *args.args, *args.kwonlyargs, args.vararg, args.kwarg]
    faltam = [a.arg for a in todos if a is not None and a.annotation is None and a.arg not in ("self", "cls")]
    return [*faltam, *(["retorno"] if node.returns is None else [])]


def tem_future(arvore: ast.Module) -> bool:
    """Diz se o módulo tem "from __future__ import annotations" no nível do módulo."""
    futuros = [n for n in arvore.body if isinstance(n, ast.ImportFrom) and n.module == "__future__"]
    return any(alias.name == "annotations" for node in futuros for alias in node.names)


def faltas_de_tipo(path: Path) -> list[str]:
    """Lista as assinaturas públicas sem tipo e a falta do import de annotations no arquivo."""
    arvore = tree(path)
    itens: list[str] = []
    usa_tipos = any(isinstance(n, (*DEFS, ast.AnnAssign)) for n in ast.walk(arvore))
    if usa_tipos and not tem_future(arvore):
        itens.append(f'{local(path, 1)}: falta "from __future__ import annotations"')
    for nome, node in definicoes(arvore):
        faltam = sem_anotacao(node) if isinstance(node, FUNCS) and publica(nome) else []
        if faltam:
            itens.append(f"{local(path, node.lineno)}: {nome} está sem tipo em: {', '.join(faltam)}")
    return itens


@por_arquivo
def test_assinatura_publica_tem_tipos(path: Path) -> None:
    """Falha se uma função ou método público tiver parâmetro ou retorno sem tipo, ou faltar o import."""
    itens = faltas_de_tipo(path)
    assert not itens, relatorio("Assinatura pública sem tipo", itens, COMO_CORRIGIR)

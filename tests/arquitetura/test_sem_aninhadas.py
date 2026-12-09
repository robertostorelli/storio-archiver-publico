"""Regra 3: nenhuma função definida dentro de outra função (lambda curto pode)."""

from __future__ import annotations

import ast
from pathlib import Path

from ._comum import FUNCS, local, por_arquivo, relatorio, tree

COMO_CORRIGIR = (
    "leve a função de dentro para o nível do módulo (ou transforme em método) e passe por parâmetro o que "
    "ela usava da função de fora; functools.partial resolve quando é preciso fixar argumentos."
)


def aninhadas(path: Path) -> list[str]:
    """Lista cada def que está dentro de outro def no arquivo."""
    achadas: dict[int, str] = {}
    for fora in ast.walk(tree(path)):
        if not isinstance(fora, FUNCS):
            continue
        for dentro in ast.walk(fora):
            if dentro is not fora and isinstance(dentro, FUNCS):
                achadas.setdefault(dentro.lineno, f"{dentro.name} está dentro de {fora.name}")
    return [f"{local(path, linha)}: {texto}" for linha, texto in sorted(achadas.items())]


@por_arquivo
def test_sem_funcao_aninhada(path: Path) -> None:
    """Falha se houver def dentro de def."""
    itens = aninhadas(path)
    assert not itens, relatorio("Função aninhada", itens, COMO_CORRIGIR)

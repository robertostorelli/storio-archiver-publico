"""Contrato de import entre camadas: a tabela "Camadas" de docs/arquitetura.md é a fonte da verdade."""

from __future__ import annotations

import ast
import re
import sys
from collections.abc import Iterator
from functools import cache
from pathlib import Path

from ._comum import PACKAGE, ROOT, local, module_name, por_arquivo, relatorio, tree

ARQUITETURA = ROOT / "docs" / "arquitetura.md"
PACOTE = "storio_archiver"
CAMADAS_ESPERADAS = {"core", "config", "logs", "p5", "sheets", "scanner", "archive", "services", "web", "app"}
# Arquivos soltos na raiz do pacote: o __init__ (e qualquer outro módulo solto) é importado por todos, então
# só usa a biblioteca padrão, como o core; o __main__ só chama a CLI (pode importar tudo, como o app) e
# ninguém o importa. Imports sob TYPE_CHECKING e imports dinâmicos com nome fixo também contam.
RAIZ_LIVRE = "__main__.py"
IMPORT_DINAMICO = ("import_module", "__import__")
COMO_CORRIGIR = (
    "siga a tabela 'Camadas' de docs/arquitetura.md: receba a dependência por parâmetro (injeção) ou "
    "dependa de um Protocol declarado na própria camada. Se a tabela precisa mudar, mude docs/arquitetura.md "
    "no mesmo commit (este teste lê a tabela de lá)."
)


@cache
def tabela_de_camadas() -> dict[str, frozenset[str]]:
    """Lê a tabela "Camadas" do contrato: camada -> camadas que ela pode importar (além dela mesma)."""
    secao = ARQUITETURA.read_text(encoding="utf-8").split("## Camadas", 1)[1].split("\n## ", 1)[0]
    tabela: dict[str, frozenset[str]] = {}
    livres: list[str] = []
    for linha in secao.splitlines():
        celulas = [c.strip() for c in linha.strip().strip("|").split("|")]
        nomes = re.findall(r"`(\w+)`", celulas[0]) if linha.lstrip().startswith("|") else []
        if not nomes or len(celulas) < 2:
            continue
        permitido = celulas[1].split("(", 1)[0]
        if permitido.startswith("tudo acima"):
            alvo = frozenset(tabela)
        elif permitido.startswith("tudo"):
            livres.extend(nomes)
            alvo = frozenset()
        else:
            alvo = frozenset(re.findall(r"`(\w+)`", permitido))
        tabela.update(dict.fromkeys(nomes, alvo))
    for nome in livres:
        tabela[nome] = frozenset(tabela) - {nome}
    return tabela


def camada_do_arquivo(path: Path) -> str:
    """Devolve a camada do arquivo (a pasta logo abaixo do pacote); vazio para arquivo solto na raiz."""
    partes = path.relative_to(PACKAGE).parts
    return partes[0] if len(partes) > 1 else ""


def resolver(path: Path, nivel: int, modulo: str) -> str:
    """Resolve um nome de módulo contra o arquivo; `nivel` é a quantidade de pontos do import relativo."""
    if nivel == 0:
        return modulo
    pacote = module_name(path).split(".")
    if path.name != "__init__.py":
        pacote.pop()
    base = pacote[: len(pacote) - (nivel - 1)]
    return ".".join([*base, modulo] if modulo else base)


def base_do_import(node: ast.ImportFrom, path: Path) -> str:
    """Resolve o módulo de um "from X import ...", inclusive quando é relativo (from . / from ..)."""
    return resolver(path, node.level, node.module or "")


def import_dinamico(node: ast.Call, path: Path) -> str:
    """Devolve o módulo de importlib.import_module("x") ou __import__("x") com nome fixo; senão, vazio."""
    funcao = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
    nome = node.args[0].value if node.args and isinstance(node.args[0], ast.Constant) else None
    if funcao not in IMPORT_DINAMICO or not isinstance(nome, str):
        return ""
    limpo = nome.lstrip(".")
    return resolver(path, len(nome) - len(limpo), limpo)


def imports(path: Path) -> Iterator[tuple[int, str]]:
    """Percorre todos os imports do arquivo, inclusive os dinâmicos de nome fixo: (linha, módulo)."""
    for node in ast.walk(tree(path)):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name
        elif isinstance(node, ast.ImportFrom):
            base = base_do_import(node, path)
            yield node.lineno, base
            for alias in node.names:
                yield node.lineno, f"{base}.{alias.name}"
        elif isinstance(node, ast.Call) and import_dinamico(node, path):
            yield node.lineno, import_dinamico(node, path)


def camada_importada(modulo: str) -> str:
    """Devolve a camada de um módulo do pacote; vazio se não for camada (ex.: storio_archiver.__version__)."""
    partes = modulo.split(".")
    if partes[0] != PACOTE or len(partes) < 2:
        return ""
    eh_camada = partes[1] in tabela_de_camadas() or (PACKAGE / partes[1]).is_dir()
    return partes[1] if eh_camada else ""


def fora_do_contrato(path: Path) -> list[str]:
    """Lista os imports do arquivo que a tabela de camadas não permite."""
    camada = camada_do_arquivo(path)
    if rel_raiz(path) == RAIZ_LIVRE:
        return []
    tabela = tabela_de_camadas()
    if camada and camada not in tabela:
        return [f"{local(path, 1)}: a camada '{camada}' não está na tabela de docs/arquitetura.md"]
    permitidas = tabela.get(camada, frozenset()) | {camada}
    achados: dict[tuple[int, str], str] = {}
    for linha, modulo in imports(path):
        alvo = camada_importada(modulo)
        if f"{modulo}.".startswith(f"{PACOTE}.__main__."):
            achados[(linha, "__main__")] = (
                f"{local(path, linha)}: importa o __main__ do pacote (ele importa tudo; ninguém o importa)"
            )
        elif alvo and alvo not in permitidas:
            pode = ", ".join(sorted(permitidas - {""})) or "só a biblioteca padrão"
            achados[(linha, alvo)] = (
                f"{local(path, linha)}: '{camada or PACOTE}' importa '{alvo}' (pode: {pode})"
            )
    return [texto for _, texto in sorted(achados.items())]


def fora_da_biblioteca_padrao(path: Path) -> list[str]:
    """Lista os imports de terceiros em arquivos que só podem usar a biblioteca padrão."""
    achados: dict[tuple[int, str], str] = {}
    for linha, modulo in imports(path):
        topo = modulo.split(".")[0]
        if topo and topo != PACOTE and topo not in sys.stdlib_module_names:
            achados[(linha, topo)] = f"{local(path, linha)}: importa '{topo}', que não é da biblioteca padrão"
    return [texto for _, texto in sorted(achados.items())]


def test_tabela_do_contrato_foi_lida() -> None:
    """Garante que a tabela de docs/arquitetura.md continua legível para este teste."""
    tabela = tabela_de_camadas()
    assert CAMADAS_ESPERADAS <= set(tabela), (
        f"Camadas que sumiram da tabela: {CAMADAS_ESPERADAS - set(tabela)}"
    )
    assert tabela["core"] == frozenset(), "A camada core só pode importar a biblioteca padrão."
    assert tabela["web"] == {"core", "config", "logs", "services"}, "A web só fala com services."
    assert tabela["app"] == set(tabela) - {"app"}, "A camada app pode importar todas as outras."


@por_arquivo
def test_import_respeita_camadas(path: Path) -> None:
    """Falha se o arquivo importar uma camada que a tabela não permite."""
    itens = fora_do_contrato(path)
    assert not itens, relatorio("Import fora do contrato de camadas", itens, COMO_CORRIGIR)


@por_arquivo
def test_core_so_usa_biblioteca_padrao(path: Path) -> None:
    """Falha se o core (ou um módulo solto na raiz, como o __init__) importar pacote de terceiros."""
    if camada_do_arquivo(path) != "core" and rel_raiz(path) in ("", RAIZ_LIVRE):
        return
    itens = fora_da_biblioteca_padrao(path)
    correcao = (
        "o core e os módulos soltos na raiz do pacote só usam a biblioteca padrão; leve o que precisa de "
        "terceiros para a camada certa."
    )
    assert not itens, relatorio("Import de terceiros no core", itens, correcao)


def rel_raiz(path: Path) -> str:
    """Devolve o nome do arquivo quando ele está solto na raiz do pacote; senão, vazio."""
    return path.name if path.parent == PACKAGE else ""

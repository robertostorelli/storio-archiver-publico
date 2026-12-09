"""Versão em um só lugar (__version__, PEP 440) e CHANGELOG.md com a seção "Não lançado" preenchida."""

from __future__ import annotations

import ast
import re
import tomllib

from ._comum import PACKAGE, ROOT, tree

INIT = PACKAGE / "__init__.py"
CHANGELOG = ROOT / "CHANGELOG.md"
PYPROJECT = ROOT / "pyproject.toml"
NAO_LANCADO = "Não lançado"
ATRIBUTO = "storio_archiver.__version__"

# Expressão oficial do PEP 440 (apêndice B), sem o "v" inicial e sem espaços.
PEP_440 = re.compile(
    r"(?:(?P<epoch>[0-9]+)!)?(?P<release>[0-9]+(?:\.[0-9]+)*)"
    r"(?P<pre>[-_.]?(?:a|b|c|rc|alpha|beta|pre|preview)[-_.]?[0-9]*)?"
    r"(?P<post>-[0-9]+|[-_.]?(?:post|rev|r)[-_.]?[0-9]*)?"
    r"(?P<dev>[-_.]?dev[-_.]?[0-9]*)?"
    r"(?:\+(?P<local>[a-z0-9]+(?:[-_.][a-z0-9]+)*))?",
    re.IGNORECASE,
)


def versao_na_arvore(arvore: ast.Module) -> str:
    """Acha __version__ = "..." (com ou sem anotação de tipo) no nível do módulo; vazio se não houver."""
    for node in arvore.body:
        alvos = node.targets if isinstance(node, ast.Assign) else []
        alvos = [node.target] if isinstance(node, ast.AnnAssign) else alvos
        valor = getattr(node, "value", None)
        if "__version__" in map(ast.unparse, alvos) and isinstance(valor, ast.Constant):
            return str(valor.value)
    return ""


def versao_do_pacote() -> str:
    """Lê __version__ de src/storio_archiver/__init__.py sem importar o pacote."""
    return versao_na_arvore(tree(INIT))


def itens_da_secao(texto: str, titulo: str) -> list[str] | None:
    """Devolve os itens ("- ...") da seção "## [titulo]" de um changelog; None se a seção não existir."""
    partes = re.split(rf"^## \[{re.escape(titulo)}\].*$", texto, maxsplit=1, flags=re.MULTILINE)
    if len(partes) < 2:
        return None
    secao = re.split(r"^## ", partes[1], maxsplit=1, flags=re.MULTILINE)[0]
    return [linha for linha in secao.splitlines() if re.match(r"\s*[-*] \S", linha)]


def versao_final(versao: str) -> bool:
    """Diz se a versão é final (só números, ex.: 3.0.0), ou seja, se o código está em um corte de versão."""
    return re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", versao) is not None


PRE_LANCAMENTO = re.compile(r"(?P<base>[0-9]+(?:\.[0-9]+)*)(?P<fase>a|b|rc)(?P<numero>[0-9]+)")
FASES = {"a": "alpha", "b": "beta", "rc": "rc"}


def titulo_do_corte(versao: str) -> str:
    """Devolve o título da seção do changelog de um corte (3.0.0a1 -> 3.0.0-alpha.1); vazio se não for."""
    if versao_final(versao):
        return versao
    achado = PRE_LANCAMENTO.fullmatch(versao)
    return f"{achado['base']}-{FASES[achado['fase']]}.{achado['numero']}" if achado else ""


def test_versao_segue_pep_440() -> None:
    """Falha se __version__ não existir ou não for uma versão válida."""
    versao = versao_do_pacote()
    assert versao, 'src/storio_archiver/__init__.py:1: falta __version__ = "X.Y.Z" (único lugar da versão).'
    assert PEP_440.fullmatch(versao), (
        f"src/storio_archiver/__init__.py: __version__ = {versao!r} não segue o PEP 440. "
        "Como corrigir: use formas como 3.0.0.dev0, 3.0.0a1, 3.0.0b1, 3.0.0rc1 ou 3.0.0."
    )


def test_changelog_tem_nao_lancado_com_conteudo() -> None:
    """Falha se faltar a seção "Não lançado" ou se ela estiver sem itens fora de um corte de versão."""
    assert CHANGELOG.is_file(), "CHANGELOG.md: o arquivo não existe na raiz do repositório."
    itens = itens_da_secao(CHANGELOG.read_text(encoding="utf-8"), NAO_LANCADO)
    assert itens is not None, f'CHANGELOG.md: falta a seção "## [{NAO_LANCADO}]" (ela fica sempre no topo).'
    if titulo_do_corte(versao_do_pacote()):
        return  # corte de versão: os itens acabaram de virar a seção da versão (cobrada no teste abaixo)
    assert itens, (
        f'CHANGELOG.md: a seção "## [{NAO_LANCADO}]" não tem nenhum item ("- ..."). '
        "Como corrigir: toda mudança entra em Não lançado, em Adicionado, Alterado ou Corrigido."
    )


def test_versao_final_tem_secao_no_changelog() -> None:
    """Falha se um corte (3.0.0 ou pré-lançamento como 3.0.0a1) não tiver a própria seção, com itens."""
    titulo = titulo_do_corte(versao_do_pacote())
    if not titulo:
        return
    texto = CHANGELOG.read_text(encoding="utf-8") if CHANGELOG.is_file() else ""
    assert itens_da_secao(texto, titulo), (
        f'CHANGELOG.md: falta a seção "## [{titulo}]" com itens. Como corrigir: no corte da versão, mova os '
        f'itens de "## [{NAO_LANCADO}]" para "## [{titulo}] - AAAA-MM-DD".'
    )


def test_titulo_do_corte_por_tipo_de_versao() -> None:
    """Confere o título da seção para versão final, pré-lançamentos e versões em desenvolvimento."""
    assert titulo_do_corte("3.0.0") == "3.0.0"
    assert titulo_do_corte("3.0.0a1") == "3.0.0-alpha.1"
    assert titulo_do_corte("3.0.0b2") == "3.0.0-beta.2"
    assert titulo_do_corte("3.0.0rc1") == "3.0.0-rc.1"
    assert titulo_do_corte("3.0.0.dev0") == "" and titulo_do_corte("3.0.0a2.dev0") == ""


def test_pyproject_usa_versao_dinamica() -> None:
    """Falha se o pyproject.toml tiver número de versão próprio em vez de ler __version__."""
    dados = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    projeto = dados.get("project", {})
    dinamica = dados.get("tool", {}).get("setuptools", {}).get("dynamic", {}).get("version", {})
    correcao = (
        'Como corrigir: em [project] use dynamic = ["version"] (sem a chave version) e em '
        f'[tool.setuptools.dynamic] use version = {{ attr = "{ATRIBUTO}" }}.'
    )
    assert "version" not in projeto, f"pyproject.toml: [project] tem version fixa. {correcao}"
    assert "version" in projeto.get("dynamic", []), f"pyproject.toml: version não está em dynamic. {correcao}"
    assert dinamica.get("attr") == ATRIBUTO, f"pyproject.toml: a versão não vem de {ATRIBUTO}. {correcao}"

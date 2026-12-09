"""Regra 5: nenhum print nem sys.stdout/sys.stderr fora de app/cli.py; o resto usa logs."""

from __future__ import annotations

import ast
from pathlib import Path

from ._comum import ARQUIVOS, local, por_arquivo, rel, relatorio, tree

LIVRE = "app/cli.py"
SAIDAS = ("stdout", "stderr", "__stdout__", "__stderr__")
# Funções de biblioteca que escrevem no terminal sem ninguém pedir (sys.stderr ou sys.stdout).
TRACEBACK_NO_TERMINAL = (
    "print_exc",
    "print_exception",
    "print_stack",
    "print_tb",
    "print_last",
    "print_list",
)
PPRINT_NO_TERMINAL = ("pprint", "pp")

# Exceções justificadas: caminho dentro do pacote -> por que este arquivo pode escrever no terminal.
EXCECOES: dict[str, str] = {
    "logs/handlers.py": "handler de terminal",
}

COMO_CORRIGIR = (
    "troque por log: logger = get_logger('<área>') e logger.info(...), de storio_archiver.logs. Saída de "
    "terminal só em app/cli.py; exceção justificada entra em EXCECOES, neste arquivo de teste."
)


def apelidos(arvore: ast.AST, modulo: str) -> set[str]:
    """Devolve os nomes pelos quais o arquivo chama um módulo (ex.: "import sys as s" -> {"sys", "s"})."""
    nomes = {modulo}
    for node in ast.walk(arvore):
        if isinstance(node, ast.Import):
            nomes.update(a.asname for a in node.names if a.name == modulo and a.asname)
    return nomes


def importados(arvore: ast.AST, modulo: str, alvos: tuple[str, ...]) -> dict[str, tuple[int, str]]:
    """Mapeia o nome local de cada "from <modulo> import <alvo> [as nome]": nome -> (linha, alvo)."""
    achados: dict[str, tuple[int, str]] = {}
    for node in ast.walk(arvore):
        if isinstance(node, ast.ImportFrom) and node.module == modulo and node.level == 0:
            achados.update({a.asname or a.name: (node.lineno, a.name) for a in node.names if a.name in alvos})
    return achados


def uso_por_atributo(node: ast.Attribute, nomes: dict[str, set[str]]) -> str:
    """Reconhece sys.stdout, builtins.print, traceback.print_exc e pprint.pprint (com qualquer apelido)."""
    base = node.value.id if isinstance(node.value, ast.Name) else ""
    if base in nomes["sys"] and node.attr in SAIDAS:
        return f"usa sys.{node.attr}"
    if base in nomes["builtins"] and node.attr == "print":
        return "usa builtins.print"
    if base in nomes["traceback"] and node.attr in TRACEBACK_NO_TERMINAL:
        return f"usa traceback.{node.attr} (escreve em sys.stderr)"
    if base in nomes["pprint"] and node.attr in PPRINT_NO_TERMINAL:
        return f"usa pprint.{node.attr} (escreve em sys.stdout)"
    return ""


def uso_por_getattr(node: ast.Call, nomes: dict[str, set[str]]) -> str:
    """Reconhece getattr(sys, "stdout") e getattr(builtins, "print")."""
    if not (isinstance(node.func, ast.Name) and node.func.id == "getattr" and len(node.args) >= 2):
        return ""
    alvo, nome = node.args[0], node.args[1]
    if not (isinstance(alvo, ast.Name) and isinstance(nome, ast.Constant)):
        return ""
    if alvo.id in nomes["sys"] and nome.value in SAIDAS:
        return f'usa getattr(sys, "{nome.value}")'
    return 'usa getattr(builtins, "print")' if alvo.id in nomes["builtins"] and nome.value == "print" else ""


def usos_na_arvore(arvore: ast.AST) -> list[tuple[int, str]]:
    """Lista (linha, o que faz) de cada escrita direta no terminal encontrada no código."""
    nomes = {m: apelidos(arvore, m) for m in ("sys", "traceback", "pprint")}
    nomes["builtins"] = apelidos(arvore, "builtins") | {"__builtins__"}
    de_fora = importados(arvore, "sys", SAIDAS) | importados(arvore, "builtins", ("print",))
    de_fora |= importados(arvore, "traceback", TRACEBACK_NO_TERMINAL)
    de_fora |= importados(arvore, "pprint", PPRINT_NO_TERMINAL)
    achados = [(linha, f"importa {alvo} para escrever no terminal") for linha, alvo in de_fora.values()]
    chamados = {id(n.func) for n in ast.walk(arvore) if isinstance(n, ast.Call)}
    for node in ast.walk(arvore):
        texto = ""
        if isinstance(node, ast.Name) and node.id == "print" and isinstance(node.ctx, ast.Load):
            texto = "chama print(...)" if id(node) in chamados else "usa print como valor"
        elif isinstance(node, ast.Attribute):
            texto = uso_por_atributo(node, nomes)
        elif isinstance(node, ast.Call):
            texto = uso_por_getattr(node, nomes)
        if texto:
            achados.append((node.lineno, texto))
    return sorted(set(achados))


def usos_de_terminal(path: Path) -> list[str]:
    """Lista cada print e cada uso de sys.stdout/sys.stderr no arquivo ("arquivo:linha: o que faz")."""
    return [f"{local(path, linha)}: {texto}" for linha, texto in usos_na_arvore(tree(path))]


@por_arquivo
def test_sem_print_nem_saida_padrao(path: Path) -> None:
    """Falha se o arquivo escrever no terminal sem estar em app/cli.py nem na lista de exceções."""
    if rel(path) == LIVRE or rel(path) in EXCECOES:
        return
    itens = usos_de_terminal(path)
    assert not itens, relatorio("Saída direta no terminal", itens, COMO_CORRIGIR)


def test_excecoes_tem_justificativa_e_ainda_sao_necessarias() -> None:
    """Falha se uma exceção estiver sem justificativa ou o arquivo não escrever mais no terminal."""
    usam = {rel(p) for p in ARQUIVOS if usos_de_terminal(p)}
    itens = [f"{caminho}: justificativa vazia" for caminho, motivo in EXCECOES.items() if not motivo.strip()]
    itens += [
        f"{caminho}: não usa print nem sys.stdout/sys.stderr" for caminho in EXCECOES if caminho not in usam
    ]
    correcao = (
        "escreva a justificativa ou apague a entrada de EXCECOES em tests/arquitetura/test_sem_print.py."
    )
    assert not itens, relatorio("Exceção de saída no terminal inválida", itens, correcao)

"""Gera docs/indice-de-funcoes.md lendo o código com ast (sem importar nada do app)."""

from __future__ import annotations

import argparse
import ast
import difflib
import re
import sys
from collections.abc import Iterator
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # o gerador e indice_extras.py moram juntos

from indice_extras import (  # noqa: E402
    cell,
    code,
    codes_part,
    constant_strings,  # noqa: F401 (os testes do gerador usam pelo módulo)
    events_part,
    log_codes,  # noqa: F401 (os testes do gerador usam pelo módulo)
    table,
)

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "src" / "storio_archiver"
OUTPUT = ROOT / "docs" / "indice-de-funcoes.md"
SEM_RESUMO = "(sem resumo)"
HTTP_METHODS = ("get", "post", "put", "patch", "delete", "head", "options", "websocket")
BLOCK_FIELDS = ("body", "orelse", "finalbody")
SHOWN_DECORATORS = ("property", "setter", "staticmethod", "classmethod", "abstractmethod", "cached_property")
JS_NAME = r"[A-Za-z_$#][\w$]*"
JS_FUNCTION_RE = re.compile(
    rf"^(?:export\s+)?(?:default\s+)?(?:(?:async\s+)?function\s*\*?\s*(?P<decl>{JS_NAME})\s*\("
    rf"|class\s+(?P<cls>{JS_NAME})"
    rf"|(?:const|let|var)\s+(?P<expr>{JS_NAME})\s*=\s*(?:async\s+)?(?:function\b|\((?=.*=>)|{JS_NAME}\s*=>))"
)
JS_METHOD_RE = re.compile(
    rf"^(?P<indent>\s+)(?:(?:static|async|get|set)\s+)*\*?(?!(?:if|for|while|switch|catch|function|with)\b)"
    rf"(?P<name>{JS_NAME})\s*\(.*\)\s*\{{\s*$"
)
JS_COMMENT_LINE_RE = re.compile(r"^\s*(?:/\*\*?|\*/|\*)?\s?(?P<text>.*?)\s*(?:\*/)?\s*$")

HEADER = """# Índice de funções do Storio-Archiver

> **Arquivo gerado. Não edite à mão.**
> Quem escreve este arquivo é `scripts/gerar_indice.py`, que lê o código com `ast`.
> Para regenerar: `python scripts/gerar_indice.py`. Para só conferir: `python scripts/gerar_indice.py --check`
> (é o que o teste `tests/arquitetura/test_indice.py` faz).

Use este índice para achar onde mora uma função antes de mexer no código. O resumo de cada item é a
primeira linha do docstring; o contrato entre os módulos está em [`arquitetura.md`](arquitetura.md)."""


def module_name(path: Path, package: Path) -> str:
    """Devolve o nome pontilhado do módulo (ex.: storio_archiver.core.paths)."""
    parts = path.relative_to(package.parent).with_suffix("").parts
    return ".".join(part for part in parts if part != "__init__")


def python_files(package: Path) -> list[Path]:
    """Lista os arquivos .py do pacote em ordem alfabética de módulo."""
    files = [p for p in package.rglob("*.py") if "__pycache__" not in p.parts]
    return sorted(files, key=lambda p: module_name(p, package))


def summary_of(node: ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    """Devolve a primeira linha do docstring do nó, ou o marcador de resumo ausente."""
    doc = ast.get_docstring(node, clean=False)
    return (doc.split("\n", 1)[0].strip() if doc else "") or SEM_RESUMO


def signature_of(node: ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    """Monta a assinatura de uma classe ou função, com tipos e sem corpo."""
    if isinstance(node, ast.ClassDef):
        bases = [ast.unparse(b) for b in node.bases] + [ast.unparse(k) for k in node.keywords]
        return f"class {node.name}({', '.join(bases)})" if bases else f"class {node.name}"
    word = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    returns = f" -> {ast.unparse(node.returns)}" if node.returns is not None else ""
    shown = [d for d in map(ast.unparse, node.decorator_list) if d.rsplit(".", 1)[-1] in SHOWN_DECORATORS]
    prefix = "".join(f"@{d} " for d in shown)
    return f"{prefix}{word} {node.name}({ast.unparse(node.args)}){returns}"


def inner_statements(node: ast.stmt) -> list[ast.stmt]:
    """Devolve os comandos de dentro de if/try/with/for/while/match, onde também pode haver def e class."""
    owners = (node, *getattr(node, "handlers", ()), *getattr(node, "cases", ()))
    return [s for owner in owners for field in BLOCK_FIELDS for s in getattr(owner, field, ())]


def iter_entries(body: list[ast.stmt], prefix: str = "") -> Iterator[tuple[str, str, str]]:
    """Percorre classes, métodos e funções na ordem do código: (nome qualificado, assinatura, resumo)."""
    for node in body:
        if isinstance(node, ast.ClassDef):
            yield prefix + node.name, signature_of(node), summary_of(node)
            yield from iter_entries(node.body, f"{prefix}{node.name}.")
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            yield prefix + node.name, signature_of(node), summary_of(node)
        else:
            yield from iter_entries(inner_statements(node), prefix)


def module_section(path: Path, package: Path, tree: ast.Module) -> list[str]:
    """Monta a seção de um módulo: resumo, arquivo e tabela de classes e funções."""
    rel = path.relative_to(package.parents[1]).as_posix()
    lines = [f"### `{module_name(path, package)}`", "", cell(summary_of(tree)), "", f"Arquivo: `{rel}`", ""]
    rows = [(code(name), code(sig), cell(summary)) for name, sig, summary in iter_entries(tree.body)]
    body = table(("Nome", "Assinatura", "Resumo"), rows) if rows else ["_Sem classes nem funções._"]
    return [*lines, *body, ""]


def modules_part(package: Path, trees: dict[Path, ast.Module]) -> list[str]:
    """Monta o sumário de módulos e uma seção por módulo."""
    rows = [(code(module_name(p, package)), cell(summary_of(t))) for p, t in trees.items()]
    sections = [line for p, t in trees.items() for line in module_section(p, package, t)]
    return ["## Módulos", "", *table(("Módulo", "Resumo"), rows), "", *sections]


def module_texts(tree: ast.Module) -> tuple[dict[str, str], dict[str, str]]:
    """Lê do módulo os textos fixos (LOGIN = "/entrar") e os prefixos de `x = APIRouter(prefix="/y")`."""
    texts: dict[str, str] = {}
    prefixes: dict[str, str] = {}
    for node in tree.body:
        names = [ast.unparse(t) for t in node.targets] if isinstance(node, ast.Assign) else []
        value = node.value if names else None
        if isinstance(value, ast.Constant) and isinstance(value.value, str):
            texts.update(dict.fromkeys(names, value.value))
        for keyword in value.keywords if isinstance(value, ast.Call) else []:
            if keyword.arg == "prefix" and isinstance(keyword.value, ast.Constant):
                prefixes.update(dict.fromkeys(names, str(keyword.value.value)))
    return texts, prefixes


def route_from_decorator(
    decorator: ast.expr, texts: dict[str, str], prefixes: dict[str, str]
) -> tuple[str, str] | None:
    """Lê um decorador de rota (@router.get("/x") ou @router.get(NOME)) e devolve (método, caminho)."""
    if not (isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute)):
        return None
    attr = decorator.func.attr
    if attr not in HTTP_METHODS and attr != "api_route":
        return None
    keywords = {k.arg: k.value for k in decorator.keywords if k.arg}
    path_node = decorator.args[0] if decorator.args else keywords.get("path")
    path = texts.get(path_node.id) if isinstance(path_node, ast.Name) else getattr(path_node, "value", None)
    if path_node is None:
        return None
    if not isinstance(path, str):
        path = "{" + ast.unparse(path_node) + "}"
    method = attr.upper()
    if attr == "api_route":
        listed = keywords.get("methods")
        names = [ast.literal_eval(e) for e in listed.elts] if isinstance(listed, ast.List | ast.Tuple) else []
        method = ", ".join(str(n).upper() for n in names) or "GET"
    return method, prefixes.get(ast.unparse(decorator.func.value), "") + path


def routes_of(tree: ast.Module, module: str) -> list[tuple[str, str, str, str]]:
    """Lista as rotas declaradas por decorador em um módulo de web/."""
    texts, prefixes = module_texts(tree)
    routes: list[tuple[str, str, str, str]] = []
    for node in (n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)):
        for decorator in node.decorator_list:
            found = route_from_decorator(decorator, texts, prefixes)
            if found:
                routes.append((found[0], found[1], f"{module}.{node.name}", summary_of(node)))
    return routes


def routes_part(package: Path, trees: dict[Path, ast.Module]) -> list[str]:
    """Monta a seção de rotas web (vazia de conteúdo enquanto web/ não tiver rotas)."""
    inside = [(p, t) for p, t in trees.items() if package / "web" in p.parents]
    routes = [route for p, t in inside for route in routes_of(t, module_name(p, package))]
    lines = ["## Rotas web", ""]
    if not routes:
        return [*lines, "_Nenhuma rota declarada por decorador em `web/` até agora._", ""]
    routes.sort(key=lambda r: (r[1], r[0], r[2]))
    rows = [(code(m), code(p), code(f), cell(s)) for m, p, f, s in routes]
    return [*lines, *table(("Método", "Caminho", "Função", "Resumo"), rows), ""]


def js_comment_above(lines: list[str], index: int) -> str:
    """Devolve a primeira linha de texto do comentário /** ... */ colado acima da linha `index`."""
    end = index - 1
    start = max((i for i in range(end + 1) if "/**" in lines[i]), default=-1)
    block = lines[start : end + 1] if start >= 0 and lines[end].rstrip().endswith("*/") else []
    if any("*/" in raw for raw in block[:-1]):
        return ""
    texts = (JS_COMMENT_LINE_RE.sub(r"\g<text>", raw) for raw in block)
    return next((text for text in texts if text and not text.startswith("@")), "")


def js_entry(line: str, owner: str, indent: str) -> tuple[str, str, str] | None:
    """Reconhece função de módulo, classe ou método na linha: (nome, classe atual, recuo dos métodos)."""
    top = JS_FUNCTION_RE.match(line)
    if top:
        cls = top["cls"] or ""
        return top["decl"] or top["expr"] or cls, cls, ""
    member = JS_METHOD_RE.match(line) if owner else None
    if member and indent in ("", member["indent"]):
        return f"{owner}.{member['name']}", owner, member["indent"]
    return None


def js_functions(path: Path) -> list[tuple[str, str]]:
    """Lista funções de módulo, classes e métodos de um arquivo JavaScript: (nome, resumo)."""
    lines = path.read_text(encoding="utf-8").splitlines()
    found: list[tuple[str, str]] = []
    owner, indent = "", ""
    for index, line in enumerate(lines):
        entry = js_entry(line, owner, indent)
        if entry:
            name, owner, indent = entry
            found.append((name, js_comment_above(lines, index) or SEM_RESUMO))
        elif line.startswith("}"):
            owner = ""
    return found


def js_part(package: Path) -> list[str]:
    """Monta a seção de funções JavaScript de web/static/js."""
    lines = ["## Funções JavaScript", ""]
    folder = package / "web" / "static" / "js"
    files = sorted(folder.rglob("*.js"), key=lambda p: p.as_posix()) if folder.is_dir() else []
    if not files:
        return [*lines, "_Nenhum arquivo em `web/static/js` até agora._", ""]
    for path in files:
        rel = path.relative_to(package.parents[1]).as_posix()
        rows = [(code(name), cell(summary)) for name, summary in js_functions(path)]
        lines.extend([f"### `{rel}`", ""])
        lines.extend(table(("Função ou método", "Resumo"), rows) if rows else ["_Sem funções nomeadas._"])
        lines.append("")
    return lines


def build_index(package: Path = PACKAGE) -> str:
    """Monta o texto completo do índice (mesma entrada, mesma saída)."""
    trees = {p: ast.parse(p.read_text(encoding="utf-8"), filename=str(p)) for p in python_files(package)}
    parts = (modules_part(package, trees), routes_part(package, trees), js_part(package))
    named = {module_name(p, package): t for p, t in trees.items()}
    lines = [HEADER, "", *(line for part in parts for line in part), *events_part(named)]
    lines += codes_part(package, trees)
    return "\n".join(lines).rstrip("\n") + "\n"


def check(expected: str, output: Path) -> int:
    """Compara o índice gravado com o esperado; mostra o diff e devolve 1 se estiver desatualizado."""
    current = output.read_text(encoding="utf-8") if output.is_file() else ""
    if current == expected:
        print(f"{output.name} está em dia.")
        return 0
    old, new = current.splitlines(), expected.splitlines()
    print("\n".join(difflib.unified_diff(old, new, "gravado", "esperado", lineterm="")))
    print(f"\n{output.name} está desatualizado. Rode: python scripts/gerar_indice.py", file=sys.stderr)
    return 1


def main(argv: list[str] | None = None) -> int:
    """Grava o índice ou, com --check, só confere se ele está em dia."""
    parser = argparse.ArgumentParser(description="Gera docs/indice-de-funcoes.md a partir do código.")
    parser.add_argument("--check", action="store_true", help="não grava; sai com 1 se estiver desatualizado")
    if parser.parse_args(argv).check:
        return check(build_index(), OUTPUT)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(build_index(), encoding="utf-8", newline="\n")
    print(f"Índice gravado em {OUTPUT.relative_to(ROOT).as_posix()}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

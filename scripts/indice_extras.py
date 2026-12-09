"""Partes do índice de funções: formato das tabelas, eventos do barramento e códigos de log."""

from __future__ import annotations

import ast
import re
from pathlib import Path

CODE_SPAN_RE = re.compile(r"(`[^`]*`)")
MARKUP_RE = re.compile(r"[<>*]|__")
ESCAPES = {"<": "&lt;", ">": "&gt;", "*": "\\*", "__": "\\_\\_"}
DEFAULT_TOPIC = "state"
FLOW_EVENTS = "EVENT_TYPES"


def code(text: str) -> str:
    """Formata um trecho como código dentro de uma célula de tabela Markdown."""
    flat = " ".join(text.split()).replace("|", "\\|")
    return f"`` {flat} ``" if "`" in flat else f"`{flat}`"


def cell(text: str) -> str:
    """Prepara um texto para célula Markdown: fora de `código`, <tag>, * e __x__ saem como foram escritos."""
    parts = CODE_SPAN_RE.split(" ".join(text.split()))
    plain = (p if p.startswith("`") else MARKUP_RE.sub(lambda m: ESCAPES[m[0]], p) for p in parts)
    return "".join(plain).replace("|", "\\|")


def table(headers: tuple[str, ...], rows: list[tuple[str, ...]]) -> list[str]:
    """Monta as linhas de uma tabela Markdown."""
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    lines.extend("| " + " | ".join(row) + " |" for row in rows)
    return lines


def constant_strings(node: ast.expr) -> dict[str, str]:
    """Extrai os textos fixos de uma ficha de código (chamada, dicionário ou texto simples)."""
    if isinstance(node, ast.Constant):
        return {"pt": str(node.value)}
    pairs: list[tuple[str, ast.expr]] = []
    if isinstance(node, ast.Call):
        pairs = list(zip(("level", "pt", "en"), node.args, strict=False))
        pairs += [(k.arg, k.value) for k in node.keywords if k.arg]
    elif isinstance(node, ast.Dict):
        items = zip(node.keys, node.values, strict=True)
        pairs = [(str(k.value), v) for k, v in items if isinstance(k, ast.Constant)]
    return {name: str(value.value) for name, value in pairs if isinstance(value, ast.Constant)}


def log_codes(tree: ast.Module) -> list[tuple[str, str, str]]:
    """Lê os dicionários de códigos de logs/codes.py: (código, nível, descrição), na ordem do código."""
    found: list[tuple[str, str, str]] = []
    for node in tree.body:
        value = node.value if isinstance(node, ast.Assign | ast.AnnAssign) else None
        if not isinstance(value, ast.Dict):
            continue
        for key, item in zip(value.keys, value.values, strict=True):
            if isinstance(key, ast.Constant) and isinstance(key.value, str):
                fields = constant_strings(item)
                found.append((str(key.value), fields.get("level", ""), fields.get("pt", "")))
    return found


def codes_part(package: Path, trees: dict[Path, ast.Module]) -> list[str]:
    """Monta a seção de códigos de log: logs/codes.py e depois cada logs/codes_*.py, em ordem de nome."""
    lines = ["## Códigos de log", ""]
    folder = package / "logs"
    files = [
        folder / "codes.py",
        *sorted(p for p in trees if p.parent == folder and p.stem.startswith("codes_")),
    ]
    codes = [found for path in files if path in trees for found in log_codes(trees[path])]
    if not codes:
        return [*lines, "_Nenhum código catalogado em `logs/codes.py` até agora._", ""]
    rows = [(code(c), code(level) if level else "", cell(text)) for c, level, text in codes]
    return [*lines, *table(("Código", "Nível", "Descrição"), rows), ""]


def module_constants(tree: ast.Module) -> dict[str, str]:
    """Lê os textos fixos do nível do módulo (EVENT_TYPE = "SCAN"), com ou sem anotação de tipo."""
    found: dict[str, str] = {}
    for node in tree.body:
        targets = (
            node.targets
            if isinstance(node, ast.Assign)
            else [node.target]
            if isinstance(node, ast.AnnAssign)
            else []
        )
        value = getattr(node, "value", None)
        if isinstance(value, ast.Constant) and isinstance(value.value, str):
            found.update({t.id: value.value for t in targets if isinstance(t, ast.Name)})
    return found


def visible_names(tree: ast.Module, constants: dict[str, dict[str, str]]) -> dict[str, str]:
    """Junta os textos do módulo com os importados de outro módulo do pacote (from x import TOPIC_LOG)."""
    names = dict(constants.get("", {}))
    for node in tree.body:
        source = constants.get(node.module or "", {}) if isinstance(node, ast.ImportFrom) else {}
        for alias in node.names if source else []:
            if alias.name in source:
                names[alias.asname or alias.name] = source[alias.name]
    return names


def text_of(node: ast.expr | None, names: dict[str, str], default: str = "") -> str:
    """Resolve um argumento para texto: literal, nome conhecido ou, sem jeito, o código dele."""
    if node is None:
        return default
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return names.get(node.id, node.id) if isinstance(node, ast.Name) else ast.unparse(node)


def published_events(modules: dict[str, ast.Module]) -> list[tuple[str, str, str]]:
    """Acha cada `.publish(tipo, dados, tópico)` do pacote: (tipo, tópico, módulo), sem repetição."""
    constants = {name: module_constants(tree) for name, tree in modules.items()}
    found: set[tuple[str, str, str]] = set()
    for module, tree in modules.items():
        names = visible_names(tree, {**constants, "": constants[module]})
        for node in ast.walk(tree):
            func = node.func if isinstance(node, ast.Call) else None
            if not (isinstance(func, ast.Attribute) and func.attr == "publish" and node.args):
                continue
            topic = node.args[2] if len(node.args) > 2 else None
            topic = topic or next((k.value for k in node.keywords if k.arg == "topic"), None)
            found.add((text_of(node.args[0], names), text_of(topic, names, DEFAULT_TOPIC), module))
    return sorted(found)


def flow_events(modules: dict[str, ast.Module]) -> list[tuple[str, str]]:
    """Lê os eventos do fluxo de gravação (a tupla EVENT_TYPES): (evento, módulo)."""
    found: list[tuple[str, str]] = []
    for module, tree in modules.items():
        names = module_constants(tree)
        for node in tree.body:
            target = node.target if isinstance(node, ast.AnnAssign) else None
            if isinstance(node, ast.Assign) and len(node.targets) == 1:
                target = node.targets[0]
            if (
                isinstance(target, ast.Name)
                and target.id == FLOW_EVENTS
                and isinstance(node.value, ast.Tuple)
            ):
                found += [(text_of(item, names), module) for item in node.value.elts]
    return found


def events_part(modules: dict[str, ast.Module]) -> list[str]:
    """Monta a seção de eventos: os publicados no barramento e os do fluxo de gravação."""
    lines = [
        "## Eventos",
        "",
        "Publicados no barramento (`bus.publish`), com o tópico que o navegador assina:",
        "",
    ]
    rows = [(code(kind), code(topic), code(module)) for kind, topic, module in published_events(modules)]
    lines += [*table(("Tipo", "Tópico", "Quem publica"), rows), ""] if rows else ["_Nenhum._", ""]
    flow = [(code(kind), code(module)) for kind, module in flow_events(modules)]
    if flow:
        lines += ["Eventos do fluxo de gravação (vão dentro do `FLOW`, no campo `event`):", ""]
        lines += [*table(("Evento", "Onde está"), flow), ""]
    return lines

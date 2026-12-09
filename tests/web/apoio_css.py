"""Apoio dos testes de CSS: leitura sem comentários, tokens, contraste e as áreas do bento do contrato."""

from __future__ import annotations

import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "src" / "storio_archiver" / "web"
CSS = WEB / "static" / "css"
TEMPLATES = WEB / "templates"
COMMENT = re.compile(r"/\*.*?\*/", re.S)
PAGE_FILES = {
    "gravacao": "bento-gravacao.css",
    "varredura": "bento-varredura.css",
    "monitor": "bento-paginas.css",
    "log": "bento-paginas.css",
    "log.sem-nivel": "bento-paginas.css",
    "configuracoes": "bento-paginas.css",
    "ajuda": "bento-paginas.css",
    "solo": "bento.css",
}
DEFAULT_COLUMNS = {1: 1, 2: 2, 3: 3, 4: 4, 5: 5}
# Tokens que o guia fixa (item 2.1, «ficam como estão») e os que o M3 muda ou acrescenta.
FIXED_TOKENS = {
    "bg": "#121826",
    "surface": "#1a2233",
    "surface-2": "#212b40",
    "surface-3": "#2b3650",
    "field": "#0f1522",
    "text": "#e6eaf2",
    "text-dim": "#a4aec3",
    "text-col": "#95a0b8",
    "accent": "#5fd4c9",
    "accent-strong": "#8ae6dd",
    "accent-fill": "#0a7d73",
    "accent-fill-hover": "#0b8378",
    "on-accent": "#ffffff",
    "good": "#4ade80",
    "warn": "#f0b429",
    "danger": "#f4677b",
    "side-bg": "#020d1f",
    "side-text": "#d5ddec",
    "side-dim": "#8492ae",
    "touch": "2.625rem",
    "rail-width": "4rem",
    "side-width": "15.5rem",
    "fast": ".15s",
    "slide": ".22s",
}
M3_TOKENS = {
    "text-faint": "#8893ab",
    "fs-min": ".875rem",
    "fs-mono": ".875rem",
    "fs-sm": ".875rem",
    "fs-md": "1rem",
    "fs-lg": "1.125rem",
    "fs-xl": "1.75rem",
    "fs-num": "1.875rem",
    "danger-ink": "var(--danger-text)",
    "track": ".04em",
    "layout-max": "200rem",
    "log-col": "minmax(28rem, 40rem)",
    "good-glow": "rgba(74, 222, 128, .45)",
    "warn-glow": "rgba(240, 180, 41, .45)",
    "danger-glow": "rgba(244, 103, 123, .45)",
    "accent-pulse": "rgba(95, 212, 201, .3)",
    "accent-pulse-fim": "rgba(95, 212, 201, .12)",
}


def _rows(*rows: str) -> list[str]:
    """Normaliza as linhas de uma área (espaços simples)."""
    return [" ".join(row.split()) for row in rows]


GRAV_F4_LAST = ("item item acoes console", "item item agendador console", "config config config console")
VARR_TOP = ("cab", "avisos", "aviso-varredura")
# Item 3.3 do contrato do M3: (página, faixa) -> linhas de grid-template-areas.
AREAS: dict[tuple[str, int], list[str]] = {
    ("gravacao", 1): _rows(*"cab avisos resultado numeros item acoes agendador console config".split()),
    ("gravacao", 2): _rows(
        "cab cab",
        "avisos avisos",
        "resultado resultado",
        "numeros numeros",
        "item acoes",
        "item agendador",
        "console console",
        "config config",
    ),
    ("gravacao", 3): _rows(
        "cab cab cab",
        "avisos avisos avisos",
        "resultado resultado resultado",
        "numeros numeros numeros",
        "item item acoes",
        "item item agendador",
        "console console config",
    ),
    ("gravacao", 4): _rows(
        "cab cab cab cab",
        "avisos avisos avisos avisos",
        "resultado resultado resultado resultado",
        "numeros numeros numeros numeros",
        *GRAV_F4_LAST,
    ),
    ("gravacao", 5): _rows(
        "cab cab cab cab cab",
        "avisos avisos avisos avisos avisos",
        "resultado resultado resultado resultado resultado",
        "numeros numeros numeros numeros console",
        "item item acoes agendador console",
        "item item config config console",
    ),
    ("varredura", 1): _rows(*VARR_TOP, "entrada", "progresso", "numeros", "acoes", "tabela"),
    ("varredura", 2): _rows(
        *(" ".join([a] * 2) for a in VARR_TOP),
        "entrada progresso",
        "entrada numeros",
        "acoes acoes",
        "tabela tabela",
    ),
    ("varredura", 3): _rows(
        *(" ".join([a] * 3) for a in VARR_TOP),
        "entrada entrada progresso",
        "entrada entrada numeros",
        "acoes acoes acoes",
        "tabela tabela tabela",
    ),
    ("varredura", 4): _rows(
        *(" ".join([a] * 4) for a in VARR_TOP),
        "entrada entrada progresso numeros",
        "acoes tabela tabela tabela",
    ),
    ("varredura", 5): _rows(
        *(" ".join([a] * 5) for a in VARR_TOP),
        "entrada entrada progresso numeros numeros",
        "acoes tabela tabela tabela tabela",
    ),
    ("monitor", 1): _rows("cab", "avisos", "status", "comandos", "resposta", "historico"),
    ("monitor", 2): _rows(
        "cab cab", "avisos avisos", "status status", "comandos resposta", "historico historico"
    ),
    ("monitor", 3): _rows(
        "cab cab cab", "avisos avisos avisos", "status comandos resposta", "historico historico historico"
    ),
    ("monitor", 4): _rows(
        "cab cab cab cab", "avisos avisos avisos avisos", "status comandos resposta historico"
    ),
    ("monitor", 5): _rows(
        "cab cab cab cab", "avisos avisos avisos avisos", "status comandos resposta historico"
    ),
    ("log", 1): _rows("cab", "avisos", "filtro", "nivel", "historico"),
    ("log", 2): _rows("cab cab", "avisos avisos", "filtro nivel", "historico historico"),
    ("log", 3): _rows(
        "cab cab cab", "avisos avisos avisos", "filtro filtro nivel", "historico historico historico"
    ),
    ("log", 4): _rows(
        "cab cab cab cab",
        "avisos avisos avisos avisos",
        "filtro historico historico historico",
        "nivel historico historico historico",
    ),
    ("log", 5): _rows(
        "cab cab cab cab cab",
        "avisos avisos avisos avisos avisos",
        "filtro historico historico historico historico",
        "nivel historico historico historico historico",
    ),
    ("log.sem-nivel", 2): _rows("cab cab", "avisos avisos", "filtro filtro", "historico historico"),
    ("log.sem-nivel", 3): _rows(
        "cab cab cab", "avisos avisos avisos", "filtro filtro filtro", "historico historico historico"
    ),
    ("log.sem-nivel", 4): _rows(
        "cab cab cab cab",
        "avisos avisos avisos avisos",
        "filtro historico historico historico",
        ". historico historico historico",
    ),
    ("log.sem-nivel", 5): _rows(
        "cab cab cab cab cab",
        "avisos avisos avisos avisos avisos",
        "filtro historico historico historico historico",
        ". historico historico historico historico",
    ),
    ("configuracoes", 1): _rows(
        *"cab avisos aparelho interface depuracao rede senha https nivel demais".split()
    ),
    ("configuracoes", 2): _rows(
        "cab cab",
        "avisos avisos",
        "aparelho aparelho",
        "interface depuracao",
        "rede senha",
        "https nivel",
        "demais demais",
    ),
    ("configuracoes", 3): _rows(
        "cab cab cab",
        "avisos avisos avisos",
        "aparelho aparelho interface",
        "depuracao rede senha",
        "https nivel demais",
    ),
    **{
        ("configuracoes", band): _rows(
            "cab cab cab cab",
            "avisos avisos avisos avisos",
            "aparelho aparelho interface depuracao",
            "rede senha https nivel",
            "demais demais demais demais",
        )
        for band in (4, 5)
    },
    ("ajuda", 1): _rows("cab", "avisos", "sumario", "manual", "novidades", "sobre", "atalhos"),
    ("ajuda", 2): _rows(
        "cab cab", "avisos avisos", "sumario sobre", "manual manual", "novidades novidades", "atalhos atalhos"
    ),
    **{
        ("ajuda", band): _rows(
            "cab cab cab",
            "avisos avisos avisos",
            "sumario manual manual",
            "novidades manual manual",
            "sobre manual manual",
            "atalhos manual manual",
            ". manual manual",
        )
        for band in (3, 4, 5)
    },
    **{("solo", band): _rows("cab", "avisos", "conteudo") for band in (1, 2, 3, 4, 5)},
}


def css_files() -> list[Path]:
    """Lista todos os arquivos CSS, menos o app.css."""
    return sorted(path for path in CSS.rglob("*.css") if path.name != "app.css")


def clean(path: Path) -> str:
    """Lê um CSS sem os comentários."""
    return COMMENT.sub("", path.read_text(encoding="utf-8"))


def luminance(color: str) -> float:
    """Calcula a luminância relativa de uma cor #rrggbb (WCAG)."""
    channels = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(first: str, second: str) -> float:
    """Calcula a razão de contraste entre duas cores."""
    high, low = sorted((luminance(first), luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def token(name: str) -> str:
    """Lê o valor de um token em tokens.css (a primeira definição, a de :root)."""
    found = re.search(rf"^\s*--{re.escape(name)}:\s*([^;]+);", clean(CSS / "tokens.css"), re.M)
    assert found, name
    return " ".join(found.group(1).split())


def media_block(css: str, header: str) -> str:
    """Devolve o conteúdo do primeiro bloco que começa exatamente com `header` (até a chave que fecha)."""
    start = css.index(header + " {")
    depth, pos = 0, start
    for pos in range(css.index("{", start), len(css)):
        depth += {"{": 1, "}": -1}.get(css[pos], 0)
        if depth == 0:
            break
    return css[start:pos]


def page_vars(page: str) -> dict[str, str]:
    """Lê as variáveis --areas-fN, --linhas-fN e --colunas-fN da página (e as da regra base, se houver)."""
    css = clean(CSS / PAGE_FILES[page])
    found: dict[str, str] = {}
    for selector in dict.fromkeys([f".pagina-{page.split('.')[0]}", f".pagina-{page}"]):
        body = media_block(css, selector) if selector + " {" in css else ""
        for name, value in re.findall(r"--((?:areas|linhas|colunas)-f\d):\s*([^;]+);", body):
            found[name] = " ".join(value.split())
    return found


def page_areas(page: str, band: int) -> tuple[list[str], int]:
    """Resolve as áreas e o número de colunas de uma página numa faixa (seguindo var(--areas-fN))."""
    values = page_vars(page)
    value = values[f"areas-f{band}"]
    while value.startswith("var(--areas-"):
        value = values[value[len("var(--") : -1]]
    columns = int(values.get(f"colunas-f{band}", DEFAULT_COLUMNS[band]))
    return re.findall(r'"([^"]*)"', value), columns

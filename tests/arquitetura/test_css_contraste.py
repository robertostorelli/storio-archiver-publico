"""Contraste AA dos pares de cor do contrato (item 2.1), calculado com os valores de tokens.css."""

from __future__ import annotations

import re

import pytest

from ._comum import local, relatorio
from .test_css_regras import TOKENS, declaracoes, folhas, seletores, tokens_definidos

Cor = tuple[float, float, float, float]
MINIMO = 4.5
SOFTS = ("good-soft", "warn-soft", "danger-soft", "accent-soft")
# (texto, fundo, base sob o fundo transparente ou "", mínimo). A tabela do item 2.1, par a par.
PARES: tuple[tuple[str, str, str], ...] = (
    *(("text", fundo, "") for fundo in ("bg", "surface", "surface-2", "field")),
    *(("text-dim", fundo, "") for fundo in ("surface", "surface-2", "surface-3", "field")),
    *(("text-faint", fundo, "") for fundo in ("bg", "surface", "surface-2", "field")),
    ("text-col", "surface-2", ""),
    ("on-accent", "accent-fill", ""),
    ("on-accent", "accent-fill-hover", ""),
    *(("accent", fundo, "") for fundo in ("surface", "bg", "side-bg")),
    ("accent-strong", "accent-soft", "surface-2"),
    ("good", "good-soft", "surface-2"),
    ("warn", "warn-soft", "surface-2"),
    ("danger", "surface", ""),
    ("danger", "field", ""),
    ("danger-ink", "danger-soft", "surface-2"),
    ("danger-ink", "danger-soft", "field"),
    ("good-text", "good-soft", "surface"),
    ("warn-text", "warn-soft", "surface"),
    ("danger-text", "danger-soft", "surface"),
    ("info-text", "accent-soft", "surface"),
    ("side-text", "side-bg", ""),
    ("side-dim", "side-bg", ""),
    ("on-accent", "side-active", "side-bg"),
    *(("text-dim", soft, "surface-2") for soft in SOFTS),
    *(("text", soft, base) for soft in SOFTS for base in ("surface", "surface-2")),
    ("good", "field", ""),
)
PROIBIDOS = (
    ("text-faint", "surface-3", "", "--text-faint nunca sobre --surface-3"),
    *(("text-faint", soft, "surface-2", "--text-faint nunca sobre fundo -soft") for soft in SOFTS),
    ("danger", "danger-soft", "surface-2", "--danger nunca sobre --danger-soft (use --danger-ink)"),
    ("danger", "surface-3", "", "--danger nunca sobre --surface-3"),
)


def cor(valor: str, tokens: dict[str, str]) -> Cor:
    """Converte #rrggbb, rgba() ou var(--x) em (r, g, b, alfa)."""
    valor = valor.strip()
    if valor.startswith("var("):
        return cor(tokens[valor[4:-1].strip()], tokens)
    if valor.startswith("#"):
        hexa = valor[1:]
        hexa = "".join(c * 2 for c in hexa) if len(hexa) == 3 else hexa
        return int(hexa[0:2], 16), int(hexa[2:4], 16), int(hexa[4:6], 16), 1.0
    numeros = [float(n) for n in re.findall(r"[\d.]+", valor)]
    return numeros[0], numeros[1], numeros[2], numeros[3] if len(numeros) > 3 else 1.0


def compor(frente: Cor, fundo: Cor) -> Cor:
    """Põe a cor com alfa sobre um fundo opaco."""
    alfa = frente[3]
    return (*(frente[i] * alfa + fundo[i] * (1 - alfa) for i in range(3)), 1.0)


def luminancia(c: Cor) -> float:
    """Luminância relativa (WCAG 2.x)."""
    canais = []
    for valor in c[:3]:
        v = valor / 255
        canais.append(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4)
    return 0.2126 * canais[0] + 0.7152 * canais[1] + 0.0722 * canais[2]


def razao(texto: str, fundo: str, base: str) -> float:
    """Razão de contraste do token de texto sobre o fundo (composto sobre a base, se transparente)."""
    tokens = tokens_definidos()
    chao = cor(f"var(--{fundo})", tokens)
    if base:
        chao = compor(chao, cor(f"var(--{base})", tokens))
    letra = compor(cor(f"var(--{texto})", tokens), chao)
    claro, escuro = sorted((luminancia(letra), luminancia(chao)), reverse=True)
    return (claro + 0.05) / (escuro + 0.05)


@pytest.mark.parametrize(("texto", "fundo", "base"), PARES, ids=["/".join(p).rstrip("/") for p in PARES])
def test_pares_de_contraste(texto: str, fundo: str, base: str) -> None:
    """Cada par do contrato fica em 4,5:1 ou mais, com os valores atuais de tokens.css."""
    valor = razao(texto, fundo, base)
    sobre = f"--{fundo}" + (f" sobre --{base}" if base else "")
    assert valor >= MINIMO, f"{local(TOKENS)}: --{texto} em {sobre} dá {valor:.2f}:1 (mínimo {MINIMO}:1)"


@pytest.mark.parametrize(("texto", "fundo", "base", "regra"), PROIBIDOS, ids=[p[3] for p in PROIBIDOS])
def test_pares_proibidos_continuam_abaixo(texto: str, fundo: str, base: str, regra: str) -> None:
    """Os pares que o contrato proíbe falham mesmo no AA (por isso a regra existe)."""
    assert razao(texto, fundo, base) < MINIMO, regra


def test_faint_nunca_sobre_surface_3() -> None:
    """Nenhuma regra pinta --text-faint sobre --surface-3 ou -soft, nem --danger sobre --danger-soft."""
    itens = []
    for path in folhas():
        regras: dict[tuple[str, ...], dict[str, str]] = {}
        for _p, _n, contexto, propriedade, valor in declaracoes(path):
            regras.setdefault(contexto, {})[propriedade] = valor
        for contexto, props in regras.items():
            fundo = props.get("background", "") + props.get("background-color", "")
            letra = props.get("color", "")
            for texto, chao, _base, regra in PROIBIDOS:
                if f"var(--{texto})" == letra and f"var(--{chao})" in fundo:
                    itens.append(f"{local(path)} {', '.join(seletores(contexto))}: {regra}")
    assert not itens, relatorio("Par de cor proibido", itens, "use --text-dim ou --danger-ink.")

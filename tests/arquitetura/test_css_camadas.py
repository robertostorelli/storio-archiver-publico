"""CSS todo em camadas (@layer) e templates sem estilo nem script inline (só texto; nada é importado)."""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

import pytest

from ._comum import PACKAGE, local, relatorio

CSS_DIR = PACKAGE / "web" / "static" / "css"
TEMPLATES_DIR = PACKAGE / "web" / "templates"
APP_CSS = CSS_DIR / "app.css"
CAMADAS = ("reset", "tokens", "base", "layout", "components", "utilities")
SO_DECLARACAO = ("@import", "@charset", "@namespace")
AGRUPADORES = ("@media", "@supports", "@container")
COMENTARIO = re.compile(r"/\*.*?\*/", re.DOTALL)
TEXTO_OU_COMENTARIO = re.compile(r"/\*.*?\*/|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'", re.DOTALL)
IMPORT = re.compile(r"@import\s+(?:url\(\s*)?[\"']?(?P<alvo>[^\"')\s;]+)[\"']?\s*\)?(?P<resto>[^;]*);", re.I)
CAMADA_DO_IMPORT = re.compile(r"\blayer\(\s*([\w.-]+)\s*\)", re.I)
JINJA = re.compile(r"\{\{.*?\}\}|\{%.*?%\}|\{#.*?#\}", re.DOTALL)
ESTILO_INLINE = re.compile(r"<[a-zA-Z][^<>]*?[\s\"']style\s*=|<style\b", re.IGNORECASE)
SCRIPT_INLINE = re.compile(r"<[a-zA-Z][^<>]*?[\s\"']on[a-z]+\s*=|=\s*[\"']?\s*javascript\s*:", re.IGNORECASE)
TAG_SCRIPT = re.compile(r"<script\b([^>]*)>", re.IGNORECASE)
FOLHA_NO_TEMPLATE = re.compile(r"href\s*=\s*[\"']([^\"']*\.css[^\"']*)[\"']", re.IGNORECASE)

Bloco = tuple[str, int, int, int]
Import = tuple[int, Path, str]


def apagar(padrao: re.Pattern[str], texto: str) -> str:
    """Troca o que casa com o padrão por espaços, sem mudar posições nem quebras de linha."""
    return padrao.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), texto)


def ler_css(path: Path) -> str:
    """Lê uma folha de estilo sem comentários e sem textos entre aspas (as posições não mudam)."""
    return apagar(TEXTO_OU_COMENTARIO, path.read_text(encoding="utf-8"))


def fim_do_bloco(css: str, abre: int, fim: int) -> int:
    """Devolve a posição da chave que fecha o bloco aberto em `abre`."""
    nivel = 0
    for pos in range(abre, fim):
        nivel += {"{": 1, "}": -1}.get(css[pos], 0)
        if nivel == 0:
            return pos
    return fim


def recuo(trecho: str) -> int:
    """Conta os espaços em branco no começo do trecho (para apontar a linha certa)."""
    return len(trecho) - len(trecho.lstrip())


def blocos(css: str, inicio: int, fim: int) -> Iterator[Bloco]:
    """Percorre um nível do CSS: (prelúdio, posição, início do corpo, fim do corpo); sem corpo = -1."""
    pos = inicio
    while pos < fim:
        chave, ponto = css.find("{", pos, fim), css.find(";", pos, fim)
        if chave == -1 or (ponto != -1 and ponto < chave):
            corte = ponto if ponto != -1 else fim
            if css[pos:corte].strip():
                yield css[pos:corte].strip(), pos + recuo(css[pos:corte]), -1, -1
            pos = corte + 1
            continue
        fecha = fim_do_bloco(css, chave, fim)
        yield css[pos:chave].strip(), pos + recuo(css[pos:chave]), chave + 1, fecha
        pos = fecha + 1


def fora_de_camada(css: str, inicio: int, fim: int) -> list[tuple[int, str]]:
    """Lista (posição, prelúdio) de cada regra que não está dentro de um bloco @layer."""
    achados: list[tuple[int, str]] = []
    for preludio, pos, corpo, fecha in blocos(css, inicio, fim):
        nome = preludio.split(None, 1)[0].lower() if preludio.startswith("@") else ""
        if nome == "@layer" or (nome in SO_DECLARACAO and corpo == -1):
            continue
        if nome in AGRUPADORES and corpo != -1:
            achados.extend(fora_de_camada(css, corpo, fecha))
        else:
            achados.append((pos, " ".join(preludio.split())[:60]))
    return achados


def imports_do_app_css() -> list[Import]:
    """Lê os @import do app.css: (posição, arquivo importado, camada do layer(...) ou vazio)."""
    if not APP_CSS.is_file():
        return []
    css = apagar(COMENTARIO, APP_CSS.read_text(encoding="utf-8"))
    achados: list[Import] = []
    for achado in IMPORT.finditer(css):
        camada = CAMADA_DO_IMPORT.search(achado.group("resto"))
        alvo = (CSS_DIR / achado.group("alvo")).resolve()
        achados.append((achado.start(), alvo, camada.group(1) if camada else ""))
    return achados


def camadas_citadas(css: str) -> list[tuple[int, str]]:
    """Lista (posição, nome) de cada camada citada em @layer ou em layer(...) no arquivo."""
    citadas: list[tuple[int, str]] = []
    for achado in re.finditer(r"@layer\s+([^{;]+)[{;]", css):
        nomes = [nome.strip().split(".")[0] for nome in achado.group(1).split(",")]
        citadas.extend((achado.start(), nome) for nome in nomes if nome)
    citadas.extend((a.start(), a.group(1).split(".")[0]) for a in CAMADA_DO_IMPORT.finditer(css))
    return citadas


def linha(texto: str, pos: int) -> int:
    """Converte uma posição do texto em número de linha."""
    return texto.count("\n", 0, pos) + 1


def arquivos(pasta: Path, padrao: str) -> list[Path]:
    """Lista os arquivos da pasta (e subpastas) em ordem estável; lista vazia se a pasta não existir."""
    return sorted(pasta.rglob(padrao), key=lambda p: p.as_posix()) if pasta.is_dir() else []


def test_toda_regra_css_esta_em_camada() -> None:
    """Falha se um .css tiver regra fora de @layer sem ser importado pelo app.css com layer(...)."""
    folhas = [p for p in arquivos(CSS_DIR, "*.css") if p != APP_CSS]
    if not folhas:
        pytest.skip("web/static/css ainda não tem folhas de estilo")
    em_camada = {alvo for _, alvo, camada in imports_do_app_css() if camada}
    itens: list[str] = []
    for path in folhas:
        css = ler_css(path)
        soltas = [] if path.resolve() in em_camada else fora_de_camada(css, 0, len(css))
        itens += [f"{local(path, linha(css, pos))}: '{regra}' está fora de camada" for pos, regra in soltas]
    correcao = (
        f"toda regra precisa cair em uma camada ({', '.join(CAMADAS)}): ou o app.css importa o arquivo com "
        '@import url("arquivo.css") layer(<camada>); ou a regra fica dentro de @layer <camada> { ... } no '
        "próprio arquivo (@media, @supports e @container ficam dentro do @layer)."
    )
    assert not itens, relatorio("Regra de CSS fora de camada", itens, correcao)


def test_css_so_usa_camadas_do_contrato() -> None:
    """Falha se algum .css citar uma camada que não está na ordem do contrato."""
    folhas = arquivos(CSS_DIR, "*.css")
    if not folhas:
        pytest.skip("web/static/css ainda não tem folhas de estilo")
    itens: list[str] = []
    for path in folhas:
        css = ler_css(path)
        citadas = [(pos, nome) for pos, nome in camadas_citadas(css) if nome not in CAMADAS]
        itens += [f"{local(path, linha(css, pos))}: a camada '{nome}' não existe" for pos, nome in citadas]
    correcao = f"use uma das camadas de docs/arquitetura.md, nesta ordem: {', '.join(CAMADAS)}."
    assert not itens, relatorio("Camada de CSS desconhecida", itens, correcao)


def test_app_css_so_tem_layer_e_import() -> None:
    """Falha se o app.css tiver regra própria, ordem de camadas errada ou @import quebrado."""
    if not APP_CSS.is_file():
        pytest.skip("web/static/css/app.css ainda não existe")
    css = ler_css(APP_CSS)
    itens = [
        f"{local(APP_CSS, linha(css, pos))}: '{' '.join(pre.split())[:60]}' não é @layer nem @import"
        for pre, pos, corpo, _ in blocos(css, 0, len(css))
        if corpo != -1 or pre.split(None, 1)[0].lower() not in ("@layer", *SO_DECLARACAO)
    ]
    ordem = re.search(r"@layer\s+([^{;]+);", css)
    declarada = tuple(nome.strip() for nome in ordem.group(1).split(",")) if ordem else ()
    if declarada != CAMADAS:
        itens.append(
            f"{local(APP_CSS, 1)}: ordem das camadas {declarada or 'ausente'}; o contrato pede {CAMADAS}"
        )
    antes = [pos for pos, _, _ in imports_do_app_css() if ordem and pos < ordem.start()]
    itens += [f"{local(APP_CSS, linha(css, pos))}: @import antes da linha '@layer ...;'" for pos in antes]
    for pos, alvo, _ in imports_do_app_css():
        if not alvo.is_file():
            itens.append(f"{local(APP_CSS, linha(css, pos))}: o arquivo importado não existe ({alvo.name})")
    correcao = (
        f"o app.css primeiro declara '@layer {', '.join(CAMADAS)};' e depois importa as outras folhas; "
        "todo arquivo importado precisa existir em web/static/css."
    )
    assert not itens, relatorio("app.css fora do contrato", itens, correcao)


def inline_no_html(html: str) -> list[tuple[int, str]]:
    """Lista (linha, problema) de cada estilo ou script inline da página (as marcas do Jinja não contam)."""
    limpo = apagar(JINJA, html)
    sem_src = [m for m in TAG_SCRIPT.finditer(limpo) if not re.search(r"\ssrc\s*=", m.group(1), re.I)]
    achados = [(m.end(), "estilo inline (style= ou <style>)") for m in ESTILO_INLINE.finditer(limpo)]
    achados += [(m.end(), "script inline (on...= ou javascript:)") for m in SCRIPT_INLINE.finditer(limpo)]
    achados += [(m.start(), "<script> sem src") for m in sem_src]
    return sorted((linha(limpo, pos), texto) for pos, texto in achados)


def test_templates_sem_estilo_nem_script_inline() -> None:
    """Falha se um template tiver style=, <style>, on...=, <script> sem src ou folha fora do app.css."""
    paginas = arquivos(TEMPLATES_DIR, "*.html")
    if not paginas:
        pytest.skip("web/templates ainda não tem páginas")
    itens: list[str] = []
    for path in paginas:
        html = path.read_text(encoding="utf-8")
        folhas = [m.start() for m in FOLHA_NO_TEMPLATE.finditer(html) if APP_CSS.name not in m.group(1)]
        itens += [f"{local(path, numero)}: {texto}" for numero, texto in inline_no_html(html)]
        itens += [f"{local(path, linha(html, pos))}: folha de estilo que não é o app.css" for pos in folhas]
    correcao = (
        "leve o estilo para uma classe em web/static/css e o script para um arquivo em web/static/js, "
        "chamado com <script src=...> (eventos por addEventListener, não por onclick=); a política de "
        "segurança (CSP) bloqueia o que é inline. A página só "
        "carrega o app.css, que põe cada folha na sua camada."
    )
    assert not itens, relatorio("Estilo ou script inline em template", itens, correcao)

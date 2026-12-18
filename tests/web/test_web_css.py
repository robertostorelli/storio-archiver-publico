"""CSS por análise de texto: camadas e arquivos do M3, tokens, shell, faixas do bento, ultrawide e números."""

from __future__ import annotations

import re

from apoio_css import (
    AREAS,
    CSS,
    FIXED_TOKENS,
    M3_TOKENS,
    TEMPLATES,
    WEB,
    clean,
    contrast,
    css_files,
    media_block,
    page_areas,
    token,
)

LAYERS = ["reset", "tokens", "base", "layout", "components", "utilities"]
IMPORT = re.compile(r'^@import url\("([^"]+)"\) layer\(([a-z]+)\);$')
DECLARATION = re.compile(r"^\s+([a-z-]+)\s*:", re.M)
PHYSICAL = re.compile(
    r"^(margin|padding|border)-(left|right|top|bottom)(-.*)?$"
    r"|^(left|right|top|bottom|width|height|min-width|max-width|min-height|max-height)$"
)
# Item 2.3 do contrato do M3: arquivo, camada, na ordem do app.css.
FILES = [
    ("reset.css", "reset"),
    ("tokens.css", "tokens"),
    ("base.css", "base"),
    ("acessibilidade.css", "base"),
    ("layout.css", "layout"),
    ("layout-gaveta.css", "layout"),
    ("bento.css", "layout"),
    ("bento-gravacao.css", "layout"),
    ("bento-varredura.css", "layout"),
    ("bento-paginas.css", "layout"),
    ("bento-ultrawide.css", "layout"),
    *[
        (f"components/{name}.css", "components")
        for name in (
            "botoes campos painel numero etiqueta aviso dialogo barra-uso vazio entrada menu menu-trilho "
            "anel console tabela tabela-prioridade resultado estados paginas manual agendador"
        ).split()
    ],
    ("utilities.css", "utilities"),
]
ICONS = (
    "inicio gravacao fita varredura monitor log planilha configuracoes ajuda relogio play parar sair menu "
    "fechar check alerta pasta rede pausa erro info teclado detalhe desconectado cadeado"
).split()
DEAD = (
    ".bento-inicio .bento-cabecalho .bento-numeros .bento-aparelho .bento-conexao .bento-console "
    ".numero-valor.relogio .numero-nota .uso-texto .uso.grande .uso.atencao .uso.cheia .apagado "
    ".pequeno-texto .sem-quebra .numeros-fixos"
).split()
A_FILES = {name.split("/")[-1] for name, _ in FILES} - {
    "acessibilidade.css",
    *"anel.css console.css tabela.css tabela-prioridade.css resultado.css estados.css paginas.css".split(),
}
BANDS = (("40rem", "47.5em", 2), ("84rem", "100em", 3), ("134rem", "160em", 4), ("196rem", "240em", 5))
ULTRAWIDE = "(min-aspect-ratio: 21/9) and (min-width: 150em) and (min-height: 37.5em)"
SUPER = "(min-aspect-ratio: 32/9) and (min-width: 150em) and (min-height: 37.5em)"


def imports() -> list[tuple[str, str]]:
    """Lê os @import do app.css: (arquivo, camada), na ordem."""
    lines = [line.strip() for line in clean(CSS / "app.css").splitlines() if "@import" in line]
    return [IMPORT.match(line).groups() for line in lines]


def test_app_css_so_declara_camadas_e_importa() -> None:
    """app.css tem a ordem das camadas e os @import com layer(); nenhuma regra."""
    lines = [line.strip() for line in clean(CSS / "app.css").splitlines() if line.strip()]
    assert lines[0] == f"@layer {', '.join(LAYERS)};"
    assert all(IMPORT.match(line) for line in lines[1:]) and "{" not in clean(CSS / "app.css")


def test_camada_de_cada_arquivo() -> None:
    """O app.css importa exatamente a lista do item 2.3 do contrato, nessa ordem e nessas camadas."""
    assert imports() == FILES


def test_toda_regra_css_esta_em_uma_camada() -> None:
    """Cada arquivo CSS existente é importado uma única vez (telas.css saiu); nenhum @import solto."""
    existing = sorted(path.relative_to(CSS).as_posix() for path in css_files())
    assert sorted(name for name, _ in imports()) == existing
    for path in css_files():
        text = clean(path)
        assert "@import" not in text, path.name
        assert text.count("{") == text.count("}") > 0, path.name


def test_templates_so_carregam_o_app_css() -> None:
    """Nenhum template liga outro CSS, usa <style>, style= ou script inline."""
    for path in sorted(TEMPLATES.glob("*.html")):
        text = path.read_text(encoding="utf-8")
        assert "<style" not in text and "style=" not in text, path.name
        assert not re.search(r"\son[a-z]+=", text), path.name
        for href in re.findall(r'<link rel="stylesheet" href="([^"]+)"', text):
            assert href.startswith("/static/css/app.css"), path.name
        assert "javascript:" not in text


def test_medidas_em_rem_e_propriedades_logicas() -> None:
    """Nenhuma medida em px (tudo em rem, para respeitar zoom e escala) e só propriedades lógicas."""
    for path in css_files():
        assert not re.search(r"\d\s*px\b", clean(path)), path.name
        for name in DECLARATION.findall(clean(path)):
            assert not PHYSICAL.match(name), f"{path.name}: {name}"


def test_raiz_em_porcentagem_com_escala_e_degraus() -> None:
    """A raiz é 100% vezes a escala da pessoa vezes o degrau por largura (em em)."""
    base, tokens = clean(CSS / "base.css"), clean(CSS / "tokens.css")
    assert "font-size: calc(100% * var(--ui-scale) * var(--degrau));" in base
    for scale, value in ((90, ".9"), (115, "1.15"), (130, "1.3"), (150, "1.5")):
        assert re.search(rf"\.escala-{scale}\s*{{\s*--ui-scale:\s*{re.escape(value)};", tokens)
    for width, step in (("160em", "1.0625"), ("240em", "1.125"), ("400em", "1.25")):
        assert re.search(rf"@media \(min-width: {width}\)\s*{{\s*:root\s*{{\s*--degrau:\s*{step};", tokens)
    low = media_block(tokens, "@media (max-height: 43.75em)")
    assert "--console-min: 11rem;" in low and "--fs-xl: 1.375rem;" in low and "--fs-num: 1.5rem;" in low


def test_tokens_do_guia_e_tons_unificados() -> None:
    """Os tokens fixos do guia continuam; os do M3 estão lá; nenhuma cor fora de tokens.css."""
    for name, value in {**FIXED_TOKENS, **M3_TOKENS}.items():
        assert token(name) == value, name
    assert "244, 103, 123" in token("danger-soft") and "244, 103, 123" in token("danger-line")
    for path in css_files():
        if path.name != "tokens.css":
            text = clean(path)
            assert not re.search(r"#[0-9a-fA-F]{3,8}\b", text), path.name
            assert path.name not in A_FILES or not re.search(r"\b(rgba?|hsla?)\(", text), path.name


def test_letra_minima_de_14px() -> None:
    """Todo --fs-* vale ao menos .875rem e todo font-size dos arquivos da área A vem de token."""
    for name in re.findall(r"--(fs-[a-z0-9-]+):", clean(CSS / "tokens.css")):
        value = token(name)
        sizes = [float(n) for n in re.findall(r"(\d*\.?\d+)rem", value)]
        assert value.startswith("var(--fs-") or (sizes and sizes[0] >= 0.875), name
    for path in (CSS / name for name, _ in FILES if name.split("/")[-1] in A_FILES):
        for value in re.findall(r"font-size:\s*([^;]+);", clean(path)):
            assert value.startswith("var(--fs-") or path.name == "base.css", f"{path.name}: {value}"


def test_contraste_aa_dos_textos() -> None:
    """Texto fraco, botão principal, títulos de coluna e barra lateral passam de 4,5:1."""
    for text, background in (
        ("on-accent", "accent-fill"),
        ("on-accent", "accent-fill-hover"),
        ("text-col", "surface-2"),
        ("text-faint", "surface-2"),
        ("text-faint", "bg"),
        ("text-dim", "surface-3"),
        ("side-dim", "side-bg"),
        ("danger", "surface"),
    ):
        assert contrast(token(text), token(background)) >= 4.5, (text, background)


def test_movimento_foco_e_alvo() -> None:
    """Foco visível, movimento reduzido e alvo de 42 px nos botões (inclusive o pequeno) sem nowrap."""
    base = clean(CSS / "base.css")
    assert ":focus-visible" in base and "prefers-reduced-motion: reduce" in base
    assert ".primario:focus-visible" in base
    botoes = clean(CSS / "components" / "botoes.css")
    small = botoes[botoes.index(".botao.pequeno {") :]
    assert "min-block-size: var(--touch);" in small[: small.index("}")]
    assert "white-space: nowrap" not in botoes and "pointer: coarse" not in botoes


def test_fontes_locais() -> None:
    """As cinco fontes são locais, com font-display: swap."""
    base = clean(CSS / "base.css")
    assert base.count("@font-face") == 5 and base.count("font-display: swap;") == 5
    for name in re.findall(r'url\("\.\./fonts/([^"]+)"\)', base):
        assert (WEB / "static" / "fonts" / name).is_file(), name
    assert "url(http" not in "".join(clean(path) for path in css_files())


def test_icones_do_guia() -> None:
    """A macro icone(nome) tem os ícones do M2 e os do M3, em caixa 24x24 e só traço."""
    text = (TEMPLATES / "_icones.html").read_text(encoding="utf-8")
    assert 'viewBox="0 0 24 24"' in text and 'aria-hidden="true"' in text
    for name in ICONS:
        assert f'nome == "{name}"' in text, name
    assert "fill=" not in text and "stroke=" not in text


def test_css_morto_saiu() -> None:
    """As classes mortas da lista do item 2.3 não voltam a nenhum CSS."""
    every = "".join(clean(path) for path in css_files())
    for selector in DEAD:
        assert not re.search(re.escape(selector) + r"(?![\w-])", every), selector


def test_faixas_do_shell_e_do_bento() -> None:
    """Gaveta, trilho de 4rem, barra de 15.5rem e as faixas f1 a f5 por container, com recuo @media."""
    layout, gaveta = clean(CSS / "layout.css"), clean(CSS / "layout-gaveta.css")
    trilho = clean(CSS / "components" / "menu-trilho.css")
    assert "@media (min-width: 47.5em)" in layout and "@media (min-width: 68.75em)" in layout
    assert ".lateral:target" in gaveta and "@media (max-width: 47.49em)" in gaveta
    assert "@media (min-width: 47.5em) and (max-width: 68.74em)" in trilho
    assert layout.index("block-size: 100vh;") < layout.index("block-size: 100dvh;")
    bento = clean(CSS / "bento.css")
    fallback = bento[bento.index("@supports not (container-type: inline-size)") :]
    for width, window, columns in BANDS:
        block = media_block(bento, f"@container principal (min-width: {width})")
        assert f"repeat(var(--colunas-f{columns}, {columns}), minmax(0, 1fr))" in block
        assert f"var(--areas-f{columns}, none)" in block and f"var(--linhas-f{columns}, none)" in block
        assert f"@media (min-width: {window})" in fallback
    assert "max-inline-size: var(--layout-max);" in bento and "margin-inline: auto;" in bento
    every = "".join(clean(path) for path in css_files())
    assert "dense" not in every and '[class*="area-"]' not in every


def test_areas_de_cada_pagina_por_faixa() -> None:
    """As áreas de cada página em cada faixa são as do item 3.3 do contrato, com o número de colunas certo."""
    for (page, band), expected in AREAS.items():
        rows, columns = page_areas(page, band)
        assert rows == expected, (page, band)
        assert {len(row.split()) for row in rows} == {columns}, (page, band)


def test_ultrawide_com_coluna_de_log_e_teto_em_32_9() -> None:
    """Gravação em 21:9 com o console como quarta coluna e em 32:9 centralizada; altura mínima de 600 px."""
    css = clean(CSS / "bento-ultrawide.css")
    wide, super_wide = media_block(css, f"@media {ULTRAWIDE}"), media_block(css, f"@media {SUPER}")
    assert ".bento.pagina-gravacao" in wide and "repeat(3, minmax(0, 1fr)) var(--log-col)" in wide
    assert '"cab cab cab console"' in wide and '"config config config console"' in wide
    assert "minmax(0, 1fr) repeat(3, minmax(0, 36rem)) minmax(0, 1fr) var(--log-col)" in super_wide
    assert '". cab cab cab . console"' in super_wide and "max-inline-size: none;" in super_wide
    order = [name for name, _ in imports()]
    assert order.index("bento-ultrawide.css") > max(order.index(n) for n in order if n.startswith("bento-g"))


def test_cartoes_de_numero_vao_de_quatro_para_dois_para_um() -> None:
    """A grade dos números só tem 1, 2 ou 4 colunas (nunca 3 + 1): 22rem e 48rem, recuo em 40em e 75em."""
    numero = clean(CSS / "components" / "numero.css")
    columns = set(re.findall(r"grid-template-columns: repeat\((\d), minmax\(0, 1fr\)\);", numero))
    assert columns == {"2", "4"} and "grid-template-columns: minmax(0, 1fr);" in numero
    assert (
        "@container numeros (min-width: 22rem)" in numero
        and "@container numeros (min-width: 48rem)" in numero
    )
    assert "@media (min-width: 40em)" in numero and "@media (min-width: 75em)" in numero


def test_alvos_de_42px_da_casca() -> None:
    """Menu, idioma, fechar, botão do topo, campos e caixa de marcar têm min-block-size de 42 px."""
    every = {path.name: clean(path) for path in css_files()}
    for sheet, selector in (
        ("menu.css", ".menu-item {"),
        ("menu.css", ".idioma-opcao {"),
        ("layout-gaveta.css", ".lateral-fechar {"),
        ("layout-gaveta.css", ".topo-botao {"),
        ("layout-gaveta.css", ".topo-marca {"),
        ("campos.css", ".area-texto {"),
        ("campos.css", ".marcar {"),
        ("botoes.css", ".botao {"),
    ):
        bodies = re.findall(re.escape(selector) + r"([^}]*)}", every[sheet])
        assert any("min-block-size: var(--touch);" in body for body in bodies), selector


def test_regras_do_trilho_nao_vazam_para_o_idioma_da_entrada() -> None:
    """No trilho só o idioma da barra lateral empilha; o seletor da página de entrada fica em linha."""
    trilho = clean(CSS / "components" / "menu-trilho.css")
    rail = media_block(trilho, "@media (min-width: 47.5em) and (max-width: 68.74em)")
    selectors = [line.strip() for line in rail.splitlines() if "idioma" in line and line.rstrip()[-1] in "{,"]
    assert selectors and all(selector.startswith(".lateral ") for selector in selectors), selectors


def test_logo_da_entrada_e_console_que_cabe_na_tela() -> None:
    """Logo da entrada com 46 px (2.875rem), como no guia; console mínimo de 12rem a partir do trilho."""
    entrada = clean(CSS / "components" / "entrada.css")
    assert "block-size: 2.875rem;" in entrada[entrada.index("@media (min-width: 53.75em)") :]
    wide = media_block(clean(CSS / "tokens.css"), "@media (min-width: 47.5em)")
    assert "--console-min: 12rem;" in wide


def test_aviso_quebra_palavra_longa() -> None:
    """O aviso quebra caminho ou palavra longa: no celular, texto 35 % maior não cria rolagem lateral."""
    regra = re.search(
        r"^\.aviso \{(.*?)^\}", (CSS / "components" / "aviso.css").read_text(encoding="utf-8"), re.M | re.S
    )
    assert regra and "overflow-wrap: anywhere" in regra.group(1)


def test_janela_baixa_sobe_as_acoes_acima_dos_numeros() -> None:
    """Em f2 e janela baixa (784×530), item e Ações vêm antes dos números , sem esconder o início."""
    texto = (CSS / "bento-gravacao.css").read_text(encoding="utf-8")
    bloco = texto[texto.index("@media (max-height: 44em)") :]
    areas = re.search(r"--areas-f2:(.*?);", bloco, re.S)
    assert areas and areas.group(1).index('"item acoes"') < areas.group(1).index('"numeros numeros"')


def test_dialogo_de_confirmacao_mantem_os_paragrafos() -> None:
    """O texto do data-confirma separa parágrafos com linha em branco; o diálogo não junta tudo numa linha."""
    css = clean(CSS / "components" / "dialogo.css")
    regra = re.search(r"\.dialogo-corpo \[data-confirma-texto\] \{([^}]*)\}", css)
    assert regra and "white-space: pre-line" in regra.group(1)
    assert "<p data-confirma-texto></p>" in (TEMPLATES / "base.html").read_text(encoding="utf-8")


def test_cartoes_da_varredura_sem_caixa_de_rolagem_baixa() -> None:
    """No celular a página rola (sem caixa interna baixa) e os títulos de ordenação ficam numa linha só."""
    bloco = media_block(clean(CSS / "components" / "tabela.css"), "@container tabela (max-width: 37.49rem)")
    assert "max-block-size: none" in bloco and "flex-wrap: nowrap" in bloco and "overflow-x: auto" in bloco

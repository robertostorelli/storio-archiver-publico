"""Ajuda: manual no idioma da tela com sumário, HTML seguro, imagens, novidades do CHANGELOG e suporte."""

from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from apoio_web import client_for, lan_app, login_local, make_runtime
from fastapi.testclient import TestClient

from storio_archiver.web.help import changelog_title, help_files, manual_for, releases
from storio_archiver.web.server import create_app
from storio_archiver.web.templating import path_breaks

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 16
MANUAL_PT = """# Manual de uso do Storio-Archiver

Introdução com **negrito** e `código <b>`.

## Primeiros passos

Veja a [gravação](#gravacao), o [guia](manual-de-uso.md#configurações) e as [novidades](../CHANGELOG.md).

![Tela da Gravação](img/gravacao.png)

![Figura que falta](img/nao-existe.png)

### Abrir o app

1. Abra o Storio-Archiver.
2. Entre na Gravação.

## Gravação

| Botão | O que faz |
|---|---|
| Iniciar | Grava a fila |

```
Y:\\01_CLIENTE\\Projeto <final>
```

## Configurações

Texto final com [site](https://example.com/ajuda).
"""
MANUAL_EN = """# Storio-Archiver user guide

## Getting started

![Recording page](img/en/gravacao.png)
"""
CHANGELOG = """# Changelog

Texto de abertura.

## [Não lançado]

- Item ainda sem versão.

## [3.0.0-beta.1] - 2026-12-07

### Adicionado

- Telas em bento.

## [3.0.0-alpha.2] - 2026-12-05

### Corrigido

- Um <script>alert(1)</script> no texto.

## [2.1.9] - data não registrada

- Versão antiga.
"""
HOSTILE = """# Título

<script>alert(1)</script>

<div onclick="x()">bloco cru</div> e <img src=x onerror=alert(1)> no meio.

[clique](javascript:alert(1)) e [dados](data:text/html,oi) e [arquivo](file:///etc/passwd).

![sonda](https://example.com/rastreio.png) ![fora](img/../segredo.png)
"""


def write_docs(folder: Path, manual: str = MANUAL_PT, english: str = "", changelog: str = CHANGELOG) -> Path:
    """Monta a pasta da Ajuda como o executável a monta (manual, guia, CHANGELOG e img/)."""
    (folder / "img" / "en").mkdir(parents=True)
    (folder / "img" / "gravacao.png").write_bytes(PNG)
    (folder / "img" / "en" / "gravacao.png").write_bytes(PNG)
    if manual:
        (folder / "manual-de-uso.md").write_text(manual, encoding="utf-8")
    if english:
        (folder / "user-guide.md").write_text(english, encoding="utf-8")
    (folder / "CHANGELOG.md").write_text(changelog, encoding="utf-8")
    return folder


def help_client(tmp_path: Path, lang: str = "pt-BR", **docs: str) -> tuple[SimpleNamespace, TestClient]:
    """Runtime com a pasta da Ajuda de teste e um cliente local já entrado."""
    runtime = make_runtime(tmp_path / "dados", web_language=lang)
    runtime.help_dir = write_docs(tmp_path / "ajuda", **docs)
    client = client_for(create_app(runtime))
    login_local(client)
    return runtime, client


def main_of(html: str) -> str:
    """Devolve só o conteúdo do bloco do manual."""
    return html.split('id="manual"', 1)[1].split('id="novidades"', 1)[0]


def test_manual_com_sumario_e_titulos_um_nivel_abaixo(tmp_path: Path) -> None:
    """O título do .md sai, ## vira h3 com id "m-", e o sumário lista os títulos com os subtítulos."""
    _runtime, client = help_client(tmp_path)
    html = client.get("/ajuda").text
    manual = main_of(html)
    assert 'data-manual="presente"' in html and html.count("<h1") == 1
    assert "Manual de uso do Storio-Archiver" not in manual
    assert '<h3 id="m-primeiros-passos">Primeiros passos</h3>' in manual
    assert '<h4 id="m-abrir-o-app">Abrir o app</h4>' in manual
    summary = html.split('class="sumario"', 1)[1].split("</nav>", 1)[0]
    assert summary.index('href="#m-primeiros-passos"') < summary.index('href="#m-abrir-o-app"')
    assert 'href="#m-configuracoes"' in summary and 'href="#novidades"' in summary


def test_ids_da_pagina_continuam_unicos(tmp_path: Path) -> None:
    """Títulos repetidos no manual e nas novidades não repetem id na página."""
    repeated = MANUAL_PT + "\n## Gravação\n\n## Gravação\n"
    _runtime, client = help_client(tmp_path, manual=repeated)
    ids = re.findall(r'\sid="([^"]+)"', client.get("/ajuda").text)
    assert len(ids) == len(set(ids))


def test_links_internos_externos_e_codigo(tmp_path: Path) -> None:
    """Âncora ganha o prefixo, .md vira âncora da página, site abre fora e código fica escapado."""
    manual = main_of(help_client(tmp_path)[1].get("/ajuda").text)
    assert 'href="#m-gravacao"' in manual and 'href="#m-configuracoes"' in manual
    assert 'href="#novidades"' in manual
    assert 'href="https://example.com/ajuda" rel="noopener noreferrer" target="_blank"' in manual
    assert "<code>código &lt;b&gt;</code>" in manual and "Projeto &lt;final&gt;" in manual
    assert re.search(r'<div class="tabela-rolagem" tabindex="0">\s*<table>', manual)


def test_html_cru_do_md_nao_vira_tag(tmp_path: Path) -> None:
    """<script>, atributos on*, javascript:, data:, file: e imagem de fora viram só texto."""
    manual = main_of(help_client(tmp_path, manual=HOSTILE)[1].get("/ajuda").text)
    assert "<script" not in manual and "&lt;script&gt;alert(1)&lt;/script&gt;" in manual
    assert "<div onclick" not in manual and "&lt;div onclick" in manual
    assert "<img src=x" not in manual and "onerror=alert" in manual.replace("&lt;", "<")
    assert "javascript:" not in manual and "data:text" not in manual and "file:" not in manual
    assert "<span>clique</span>" in manual and "example.com/rastreio" not in manual
    assert '<span class="figura-ausente">fora</span>' in manual


def test_imagem_existente_e_servida_e_a_que_falta_nao_quebra(tmp_path: Path) -> None:
    """A imagem da pasta vai para /ajuda/img/; a que falta vira o texto alternativo, sem <img> quebrado."""
    _runtime, client = help_client(tmp_path)
    manual = main_of(client.get("/ajuda").text)
    image_tag = re.search(r'<img [^>]*src="/ajuda/img/gravacao.png"[^>]*>', manual)
    assert image_tag and 'alt="Tela da Gravação"' in image_tag[0] and 'loading="lazy"' in image_tag[0]
    assert '<span class="figura-ausente">Figura que falta</span>' in manual
    assert "nao-existe.png" not in manual
    image = client.get("/ajuda/img/gravacao.png")
    assert image.status_code == 200 and image.headers["content-type"] == "image/png"
    assert image.content == PNG


@pytest.mark.parametrize(
    "name",
    [
        "nao-existe.png",
        "../CHANGELOG.md",
        "..%2FCHANGELOG.md",
        "en%2F..%2Fgravacao.png",
        "x.svg",
        "a/b/c.png",
    ],
)
def test_rota_de_imagem_recusa_o_que_nao_e_imagem_da_pasta(tmp_path: Path, name: str) -> None:
    """Nome fora do padrão, caminho para fora da pasta ou tipo não permitido dão 404."""
    _runtime, client = help_client(tmp_path)
    assert client.get(f"/ajuda/img/{name}").status_code == 404


def test_rota_de_imagem_pede_sessao(tmp_path: Path) -> None:
    """Sem sessão, a imagem do manual cai na entrada como qualquer página."""
    runtime = make_runtime(tmp_path / "dados")
    runtime.help_dir = write_docs(tmp_path / "ajuda")
    response = client_for(create_app(runtime)).get("/ajuda/img/gravacao.png")
    assert response.status_code == 303 and response.headers["location"] == "/entrar"


def test_ingles_cai_para_o_portugues_com_aviso(tmp_path: Path) -> None:
    """Tela em inglês sem user-guide.md: mostra o manual em português, marcado com lang, e avisa."""
    html = help_client(tmp_path, lang="en-US")[1].get("/ajuda").text
    assert "The English guide is not in this version yet." in html
    assert '<div class="manual" lang="pt-BR">' in main_of(html) and "Primeiros passos" in html
    assert "The list of changes is written in Portuguese." in html


def test_ingles_com_guia_proprio_e_imagem_da_subpasta(tmp_path: Path) -> None:
    """Com user-guide.md, a tela em inglês mostra o guia, sem aviso, e a imagem vem de img/en/."""
    _runtime, client = help_client(tmp_path, lang="en-US", english=MANUAL_EN)
    html = client.get("/ajuda").text
    assert '<div class="manual" lang="en-US">' in html and "Getting started" in html
    assert "not in this version yet" not in html and "Primeiros passos" not in html
    assert 'src="/ajuda/img/en/gravacao.png"' in html
    assert client.get("/ajuda/img/en/gravacao.png").status_code == 200


def test_portugues_ignora_o_guia_em_ingles(tmp_path: Path) -> None:
    """Tela em português mostra o manual em português mesmo com o guia em inglês presente."""
    html = help_client(tmp_path, english=MANUAL_EN)[1].get("/ajuda").text
    assert "Primeiros passos" in html and "Getting started" not in html


def test_sem_manual_a_pagina_abre_e_explica(tmp_path: Path) -> None:
    """Sem nenhum manual, a Ajuda abre com o aviso e o resto (novidades, versão) continua lá."""
    html = help_client(tmp_path, manual="")[1].get("/ajuda").text
    assert 'data-manual="ausente"' in html and "Manual não encontrado" in html
    assert "3.0.0-beta.1" in html and "3.0.0.teste" in html


def test_novidades_por_versao_com_a_atual_aberta(tmp_path: Path) -> None:
    """Cada versão em <details>; a em uso aberta e marcada; "Não lançado" e o texto de abertura ficam fora."""
    runtime, client = help_client(tmp_path)
    runtime.version = "3.0.0b1"
    html = client.get("/ajuda").text
    news = html.split('id="novidades"', 1)[1].split('id="sobre"', 1)[0]
    blocks = re.findall(r"<details class=\"versao\"( open)?>\s*<summary>(.*?)</summary>", news, re.S)
    titles = [re.search(r'<span class="mono">([^<]+)</span>', body)[1] for _, body in blocks]
    assert titles == ["3.0.0-beta.1", "3.0.0-alpha.2", "2.1.9"]
    assert [bool(opened) for opened, _ in blocks] == [True, False, False]
    assert "Versão em uso" in blocks[0][1] and "2026-12-07" in blocks[0][1]
    assert "Item ainda sem versão" not in news and "Texto de abertura" not in news
    assert "<script>" not in news and "&lt;script&gt;" in news


def test_versao_que_nao_esta_no_changelog_abre_a_mais_nova(tmp_path: Path) -> None:
    """Versão sem seção (em desenvolvimento): a mais nova abre, mas nenhuma é marcada como em uso."""
    files = help_files(SimpleNamespace(help_dir=write_docs(tmp_path / "ajuda")))
    found = releases(files, "3.0.0.dev7")
    assert [item.opened for item in found] == [True, False, False]
    assert not any(item.current for item in found)


@pytest.mark.parametrize(
    ("version", "title"),
    [
        ("3.0.0", "3.0.0"),
        ("3.0.0rc1", "3.0.0-rc.1"),
        ("3.0.0b1", "3.0.0-beta.1"),
        ("3.0.0a2", "3.0.0-alpha.2"),
    ],
)
def test_titulo_do_changelog_pela_versao(version: str, title: str) -> None:
    """A versão do PEP 440 vira o título da seção do CHANGELOG."""
    assert changelog_title(version) == title


def test_suporte_e_pasta_de_dados_so_nesta_maquina(tmp_path: Path) -> None:
    """Pela rede não aparecem o link do .zip de suporte nem a pasta de dados; o manual aparece."""
    runtime, remote = lan_app(tmp_path / "dados", control=False)
    runtime.help_dir = write_docs(tmp_path / "ajuda")
    html = remote.get("/ajuda").text
    assert "/log/suporte.zip" not in html and str(runtime.paths.data_dir) not in html
    assert "Primeiros passos" in html


def test_documentos_no_pacote_e_no_codigo_fonte(tmp_path: Path) -> None:
    """Executável: lê de web/ajuda/; código-fonte: de docs/ e da raiz do repositório."""
    resources = tmp_path / "web"
    write_docs(resources / "ajuda")
    packaged = help_files(SimpleNamespace(paths=SimpleNamespace(resource_dir=resources)))
    assert packaged.manual_pt == resources / "ajuda" / "manual-de-uso.md"
    assert packaged.changelog == resources / "ajuda" / "CHANGELOG.md"
    source = help_files(SimpleNamespace(paths=SimpleNamespace(resource_dir=tmp_path / "vazio")))
    root = Path(__file__).resolve().parents[2]
    assert source.manual_pt == root / "docs" / "manual-de-uso.md"
    assert source.manual_en == root / "docs" / "user-guide.md"
    assert source.changelog == root / "CHANGELOG.md" and source.images == root / "docs" / "img"


def test_manual_ilegivel_conta_como_ausente(tmp_path: Path) -> None:
    """Um manual que não é UTF-8 não derruba a página: conta como ausente."""
    folder = write_docs(tmp_path / "ajuda", manual="")
    (folder / "manual-de-uso.md").write_bytes(b"\xff\xfe\x00quebrado")
    view = manual_for(help_files(SimpleNamespace(help_dir=folder)), "pt-BR")
    assert not view.found and view.html == ""


GUIDE_WITH_CONTENTS = MANUAL_EN.replace(
    "## Getting", "## Contents\n\n1. [Start](#getting-started)\n\n## Getting"
)
MANUAL_WITH_CONTENTS = MANUAL_PT.replace("## Primeiros", "## Sumário\n\n1. Um\n\n## Primeiros")


def test_sumario_do_manual_nao_se_repete_no_sumario_da_pagina(tmp_path: Path) -> None:
    """O "## Sumário" do .md (e o "## Contents" do guia) sai da Ajuda, que já tem o próprio sumário."""
    folder = write_docs(tmp_path, manual=MANUAL_WITH_CONTENTS, english=GUIDE_WITH_CONTENTS)
    files = help_files(SimpleNamespace(help_dir=folder))
    pt = manual_for(files, "pt-BR")
    en = manual_for(files, "en-US")
    assert [item.text for item in pt.toc][:1] == ["Primeiros passos"] and 'id="m-sumario"' not in str(pt.html)
    assert [item.text for item in en.toc] == ["Getting started"] and 'id="m-contents"' not in str(en.html)
    assert (
        "Um</li>" not in str(pt.html) and 'href="#m-getting-started"' not in str(en.html).split("<h3", 1)[0]
    )


def test_caminho_quebra_nos_separadores_e_escapa() -> None:
    """A pasta de dados quebra depois de \\ e /, nunca no meio do nome, e o texto continua escapado."""
    assert path_breaks("C:\\Users\\op\\Storio-Archiver") == "C:\\<wbr>Users\\<wbr>op\\<wbr>Storio-Archiver"
    assert path_breaks("/Volumes/<x>") == "/<wbr>Volumes/<wbr>&lt;x&gt;" and path_breaks(None) == ""


def test_bloco_de_codigo_e_alcancavel_pelo_teclado(tmp_path: Path) -> None:
    """O <pre> rola para o lado no celular: ganha tabindex="0"; um <pre> escrito no .md continua texto."""
    _runtime, client = help_client(tmp_path, manual=MANUAL_PT + "\n<pre>cru</pre>\n")
    manual = main_of(client.get("/ajuda").text)
    assert '<pre tabindex="0"><code>' in manual and "<pre>" not in manual and "&lt;pre&gt;cru" in manual

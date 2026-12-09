"""Acessibilidade do HTML (item 6.1 e 6.3): um h1, ids únicos, landmarks, diálogos, barras e ícones."""

from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace

import pytest
from apoio_servicos import carregar_retrato
from apoio_web import client_for, local_app, make_runtime
from estados_exemplo import ESTADOS, retrato

from storio_archiver.web.server import create_app

PAGES = ("/gravacao", "/varredura", "/monitor", "/log", "/configuracoes", "/ajuda", "/encerrar")
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


class Tags(HTMLParser):
    """Guarda cada elemento com os atributos, o texto, os pais e se está escondido do leitor de tela."""

    def __init__(self) -> None:
        """Começa sem nada lido."""
        super().__init__(convert_charrefs=True)
        self.items: list[dict[str, object]] = []
        self.open: list[dict[str, object]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Abre um elemento; aria-hidden num pai esconde também o filho."""
        values = {k: v or "" for k, v in attrs}
        hidden = values.get("aria-hidden") == "true" or any(o["hidden"] for o in self.open)
        parents = [o["tag"] for o in self.open]
        item = {"tag": tag, "attrs": values, "text": "", "parents": parents, "hidden": hidden}
        self.items.append(item)
        if tag not in VOID:
            self.open.append(item)

    def handle_endtag(self, tag: str) -> None:
        """Fecha o elemento aberto mais recente com esse nome."""
        for pos in range(len(self.open) - 1, -1, -1):
            if self.open[pos]["tag"] == tag:
                del self.open[pos:]
                return

    def handle_data(self, data: str) -> None:
        """Soma o texto a todos os elementos abertos."""
        for item in self.open:
            item["text"] = str(item["text"]) + data


def parse(html: str) -> list[dict[str, object]]:
    """Lê a página e devolve os elementos."""
    parser = Tags()
    parser.feed(html)
    return parser.items


def attrs(item: dict[str, object]) -> dict[str, str]:
    """Atributos do elemento."""
    return item["attrs"]  # type: ignore[return-value]


def check_page(html: str, where: str) -> None:
    """Confere as regras do item 6.1 e 6.3 numa página renderizada."""
    items = parse(html)
    tags = [i["tag"] for i in items]
    assert tags.count("h1") == 1 and tags.count("main") == 1, where
    ids = [attrs(i)["id"] for i in items if "id" in attrs(i)]
    assert len(ids) == len(set(ids)), (where, sorted({x for x in ids if ids.count(x) > 1}))
    by_id = {attrs(i)["id"]: i for i in items if "id" in attrs(i)}
    check_landmarks(items, where)
    check_live_regions(items, where)
    for item in items:
        a = attrs(item)
        if item["tag"] == "dialog":
            title = by_id.get(a.get("aria-labelledby", ""))
            assert title is not None and str(title["text"]).strip(), (where, a.get("id"))
        if item["tag"] == "progress":
            assert a.get("aria-label") or a.get("aria-labelledby"), (where, a)
        if item["tag"] == "svg" and "svg" not in item["parents"]:  # type: ignore[operator]
            assert item["hidden"], (where, a)
        if "aria-sort" in a:
            assert a["aria-sort"] in ("ascending", "descending") and item["tag"] == "th", (where, a)
    assert sum("aria-sort" in attrs(i) for i in items) <= 1, where


def check_landmarks(items: list[dict[str, object]], where: str) -> None:
    """Um banner (o topo estreito), uma barra lateral com nome e um nav "Principal"."""
    banners = [i for i in items if attrs(i).get("role") == "banner"]
    assert all(i["tag"] == "header" and "topo" in attrs(i).get("class", "").split() for i in banners), where
    assert len(banners) <= 1, where
    asides = [i for i in items if i["tag"] == "aside"]
    assert len(asides) == 1 and attrs(asides[0]).get("aria-label"), where
    navs = [i for i in items if i["tag"] == "nav" and "aside" in i["parents"]]  # type: ignore[operator]
    assert len([n for n in navs if attrs(n).get("aria-label")]) == 1, where
    main = next(i for i in items if i["tag"] == "main")
    assert attrs(main).get("id") == "conteudo", where


def check_live_regions(items: list[dict[str, object]], where: str) -> None:
    """Só o #anuncio fala; console e histórico são role="log" com aria-live="off"."""
    anuncios = [i for i in items if attrs(i).get("id") == "anuncio"]
    assert len(anuncios) == 1, where
    a = attrs(anuncios[0])
    assert (a.get("role"), a.get("aria-live"), a.get("aria-atomic")) == ("status", "polite", "true"), where
    for item in items:
        live = attrs(item).get("aria-live")
        if live is None or attrs(item).get("id") == "anuncio":
            continue
        assert live == "off" and attrs(item).get("role") == "log", (where, attrs(item))


@pytest.mark.parametrize("path", PAGES)
def test_paginas_seguem_as_regras_de_acessibilidade(tmp_path: Path, path: str) -> None:
    """Cada página do shell, com o retrato inicial, passa nas regras do item 6.1 e 6.3."""
    client = local_app(make_runtime(tmp_path, debug=True))
    response = client.get(path)
    assert response.status_code == 200, path
    check_page(response.text, path)


@pytest.mark.parametrize("name", sorted(ESTADOS))
def test_cada_estado_segue_as_regras(tmp_path: Path, name: str) -> None:
    """Gravação e Varredura em cada estado de exemplo continuam com um h1, ids únicos e o resto."""
    runtime = make_runtime(tmp_path, debug=True)
    carregar_retrato(runtime.services, retrato(name))
    client = local_app(runtime)
    for path in ("/gravacao", "/varredura"):
        check_page(client.get(path).text, f"{name} {path}")


def test_entrada_e_erro_tem_um_h1(runtime: SimpleNamespace) -> None:
    """A entrada e a página de erro (sem o shell) também têm um h1, um main e ids únicos."""
    pages = [client_for(create_app(runtime)).get("/entrar"), local_app(runtime).get("/nao-existe")]
    assert [page.status_code for page in pages] == [200, 404]
    for page in pages:
        path = str(page.url)
        items = parse(page.text)
        tags = [i["tag"] for i in items]
        assert tags.count("h1") == 1 and tags.count("main") == 1, path
        ids = [attrs(i)["id"] for i in items if "id" in attrs(i)]
        assert len(ids) == len(set(ids)), path


def test_acessibilidade_css_cobre_os_pedidos_do_sistema() -> None:
    """forced-colors, prefers-contrast: more, a linha com foco e o #anuncio estão em acessibilidade.css."""
    css = (
        Path(__file__).resolve().parents[2] / "src/storio_archiver/web/static/css/acessibilidade.css"
    ).read_text(encoding="utf-8")
    for piece in (
        "@media (forced-colors: active)",
        "@media (prefers-contrast: more)",
        ".linha-foco",
        "#anuncio",
    ):
        assert piece in css, piece
    assert "--text-faint: var(--text-dim)" in css and "Highlight" in css

"""Markdown para HTML seguro: HTML cru vira texto, links só da página ou da web, imagens só da Ajuda."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from functools import partial
from typing import Any

from markdown import Markdown
from markdown.extensions.fenced_code import FencedCodeExtension
from markdown.extensions.sane_lists import SaneListExtension
from markdown.extensions.tables import TableExtension
from markdown.extensions.toc import TocExtension, slugify
from markdown.treeprocessors import Treeprocessor

IMAGE_NAME = re.compile(r"(?:[a-z]{2}/)?[A-Za-z0-9][\w.-]{0,120}\.(?:png|jpe?g|webp)")
IMAGE_SRC = re.compile(r"(?:\./)?(?:docs/)?img/(?P<name>[^\\?#]+)")
WEB_LINK = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
DOC_LINK = re.compile(r"(?:\.{1,2}/)*(?:docs/)?(?P<name>[\w.-]+\.md)(?:#(?P<frag>[^\s#]*))?", re.IGNORECASE)
IMAGES_URL = "/ajuda/img/"
HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")
TOC_DEPTH = 2
PRIORITY = 15  # depois do "inline" (20), que cria links e imagens, e antes do sumário ("toc", 5)


@dataclass(frozen=True)
class RenderOptions:
    """Como renderizar um documento: prefixo dos ids, títulos, imagens e para onde vão os links."""

    prefix: str
    shift: int = 0
    drop_title: bool = False
    has_image: Callable[[str], bool] = lambda _name: False
    targets: Mapping[str, str] = field(default_factory=dict)
    own: frozenset[str] = frozenset()
    drop_sections: frozenset[str] = frozenset()


@dataclass(frozen=True)
class TocItem:
    """Uma entrada do sumário: id do título, texto e os subtítulos."""

    ident: str
    text: str
    children: tuple[TocItem, ...] = ()


@dataclass(frozen=True)
class Rendered:
    """O HTML seguro de um documento e o sumário dos títulos dele."""

    html: str
    toc: tuple[TocItem, ...]


def prefixed_slug(prefix: str, value: str, separator: str) -> str:
    """Gera o id de um título (só ASCII) com o prefixo do documento, para não bater com os da página."""
    return prefix + (slugify(value, separator) or "secao")


def safe_href(href: str, options: RenderOptions) -> str:
    """Devolve o destino permitido do link: âncora da página, endereço da web ou "" (link some)."""
    href = href.strip()
    if href.startswith("#"):
        return prefixed_slug("#" + options.prefix, href[1:], "-") if len(href) > 1 else ""
    if WEB_LINK.fullmatch(href):
        return href
    found = DOC_LINK.fullmatch(href)
    if found is None:
        return ""
    name, fragment = found["name"].lower(), found["frag"] or ""
    if name in options.own and fragment:
        return prefixed_slug("#" + options.prefix, fragment, "-")
    return options.targets.get(name, "")


def fix_link(element: ET.Element, options: RenderOptions) -> None:
    """Troca o destino do link pelo permitido; sem destino permitido, o link vira só texto."""
    href = safe_href(element.get("href", ""), options)
    title = element.get("title")
    element.attrib.clear()
    if not href:
        element.tag = "span"
        return
    element.set("href", href)
    if title:
        element.set("title", title)
    if href.lower().startswith(("http://", "https://")):
        element.set("rel", "noopener noreferrer")
        element.set("target", "_blank")


def fix_image(element: ET.Element, options: RenderOptions) -> None:
    """Aponta a imagem para /ajuda/img/; se ela não existir na pasta, mostra só o texto alternativo."""
    alt = element.get("alt", "")
    found = IMAGE_SRC.fullmatch(element.get("src", "").strip())
    name = found["name"] if found else ""
    element.attrib.clear()
    if not (IMAGE_NAME.fullmatch(name) and options.has_image(name)):
        element.tag = "span"
        element.set("class", "figura-ausente")
        element.text = alt or name or "?"
        return
    element.set("src", IMAGES_URL + name)
    element.set("alt", alt)
    element.set("loading", "lazy")
    element.set("decoding", "async")


def wrap_tables(root: ET.Element) -> None:
    """Põe cada tabela em uma caixa com rolagem própria (a página nunca rola para os lados)."""
    for parent in list(root.iter()):
        for index, child in enumerate(list(parent)):
            if child.tag != "table":
                continue
            box = ET.Element("div", {"class": "tabela-rolagem", "tabindex": "0"})
            box.tail, child.tail = child.tail, None
            parent.remove(child)
            box.append(child)
            parent.insert(index, box)


def heading_level(element: ET.Element) -> int:
    """Devolve o nível do título (1 a 6) ou 0 se o elemento não for título."""
    return int(element.tag[1]) if element.tag in HEADINGS else 0


def drop_sections(root: ET.Element, titles: frozenset[str]) -> None:
    """Tira as seções cujo título está na lista: do título até o próximo título do mesmo nível ou acima."""
    skipping = 0
    for child in list(root):
        level = heading_level(child)
        if skipping and (not level or level > skipping):
            root.remove(child)
            continue
        skipping = 0
        if level and "".join(child.itertext()).strip().lower() in titles:
            skipping = level
            root.remove(child)


class SafeTree(Treeprocessor):
    """Limpa a árvore do documento: título, níveis dos títulos, links, imagens e tabelas."""

    def __init__(self, md: Markdown, options: RenderOptions) -> None:
        """Guarda as opções do documento."""
        super().__init__(md)
        self.options = options

    def run(self, root: ET.Element) -> None:
        """Aplica as regras de segurança e de estrutura à árvore inteira."""
        if self.options.drop_title and len(root) and root[0].tag == "h1":
            root.remove(root[0])
        drop_sections(root, self.options.drop_sections)
        for element in list(root.iter()):
            if element.tag in HEADINGS:
                element.tag = f"h{min(6, int(element.tag[1]) + self.options.shift)}"
            elif element.tag == "a":
                fix_link(element, self.options)
            elif element.tag == "img":
                fix_image(element, self.options)
        wrap_tables(root)


def toc_items(tokens: list[dict[str, Any]], depth: int = TOC_DEPTH) -> tuple[TocItem, ...]:
    """Converte os títulos achados pelo markdown em sumário, até a profundidade dada."""
    if depth <= 0:
        return ()
    return tuple(
        TocItem(str(token["id"]), str(token["name"]), toc_items(token.get("children", []), depth - 1))
        for token in tokens
    )


def build_markdown(options: RenderOptions) -> Markdown:
    """Monta o conversor: tabelas, código, listas e sumário; sem HTML cru e com a limpeza da árvore."""
    md = Markdown(
        extensions=[
            TableExtension(),
            FencedCodeExtension(),
            SaneListExtension(),
            TocExtension(slugify=partial(prefixed_slug, options.prefix)),
        ],
        output_format="html",
    )
    md.preprocessors.deregister("html_block")
    md.inlinePatterns.deregister("html")
    md.treeprocessors.register(SafeTree(md, options), "storio_seguro", PRIORITY)
    return md


def render(source: str, options: RenderOptions) -> Rendered:
    """Converte o texto em markdown para HTML seguro, com o sumário dos títulos."""
    md = build_markdown(options)
    # o bloco de código rola para o lado: tabindex deixa a rolagem alcançável pelo teclado. Todo "<pre>"
    # do resultado é de bloco de código, porque o HTML cru do .md vira texto escapado.
    html = md.convert(source).replace("<pre>", '<pre tabindex="0">')
    return Rendered(html, toc_items(getattr(md, "toc_tokens", [])))

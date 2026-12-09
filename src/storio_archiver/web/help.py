"""Ajuda: acha o manual no idioma da tela e o CHANGELOG e monta o que a página mostra."""

# No executável, o storio-archiver.spec copia docs/manual-de-uso.md, docs/user-guide.md, docs/img/ e
# CHANGELOG.md para storio_archiver/web/ajuda/. Rodando do código-fonte, a Ajuda lê direto de docs/ e da
# raiz do repositório. Os testes passam a pasta em runtime.help_dir.

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path

from markupsafe import Markup

from storio_archiver.core.paths import dev_root
from storio_archiver.web.markdown_safe import IMAGE_NAME, RenderOptions, TocItem, render
from storio_archiver.web.runtime import RuntimeLike

MANUAL_PT = "manual-de-uso.md"
MANUAL_EN = "user-guide.md"
CHANGELOG = "CHANGELOG.md"
IMAGES = "img"
PACKAGED = "ajuda"
MANUAL_PREFIX = "m-"
CHANGELOG_PREFIX = "n-"
MAX_BYTES = 2_000_000
UNRELEASED = ("não lançado", "nao lancado", "unreleased")
SECTION = re.compile(r"^## +(?P<head>.+?)\s*$", re.MULTILINE)
PRE_RELEASE = re.compile(r"(?P<base>\d+(?:\.\d+)*)(?P<phase>a|b|rc)(?P<number>\d+)")
PHASES = {"a": "alpha", "b": "beta", "rc": "rc"}
DOC_TARGETS = {MANUAL_PT: "#manual", MANUAL_EN: "#manual", CHANGELOG.lower(): "#novidades"}
OWN_DOCS = frozenset({MANUAL_PT, MANUAL_EN})
OWN_CONTENTS = frozenset({"sumário", "sumario", "contents"})  # a página Ajuda já tem o próprio sumário


@dataclass(frozen=True)
class HelpFiles:
    """Onde estão o manual em cada idioma, o CHANGELOG e as imagens do manual."""

    manual_pt: Path
    manual_en: Path
    changelog: Path
    images: Path


@dataclass(frozen=True)
class ManualView:
    """O manual pronto para a página: HTML seguro, sumário, idioma e se caiu para o português."""

    html: Markup
    toc: tuple[TocItem, ...]
    lang: str
    fallback: bool
    found: bool


@dataclass(frozen=True)
class Release:
    """Uma seção do CHANGELOG: título da versão, data, HTML seguro, se é a versão em uso e se abre."""

    title: str
    date: str
    html: Markup
    current: bool
    opened: bool = False


def help_files(runtime: RuntimeLike) -> HelpFiles:
    """Acha os documentos: a pasta dada pelo runtime, a do pacote ou, no código-fonte, a do repositório."""
    given = getattr(runtime, "help_dir", None)
    packaged = Path(given) if given else runtime.paths.resource_dir / PACKAGED
    root = dev_root()
    if given or packaged.is_dir() or root is None:
        base = packaged
        return HelpFiles(base / MANUAL_PT, base / MANUAL_EN, base / CHANGELOG, base / IMAGES)
    docs = root / "docs"
    return HelpFiles(docs / MANUAL_PT, docs / MANUAL_EN, root / CHANGELOG, docs / IMAGES)


def read_text(path: Path) -> str:
    """Lê um documento em UTF-8; arquivo ausente, grande demais ou ilegível vira texto vazio."""
    try:
        if not path.is_file() or path.stat().st_size > MAX_BYTES:
            return ""
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def image_exists(folder: Path, name: str) -> bool:
    """Diz se a imagem tem nome permitido e existe dentro da pasta de imagens do manual."""
    if not IMAGE_NAME.fullmatch(name):
        return False
    path = folder / name
    try:
        return path.is_file() and path.resolve().is_relative_to(folder.resolve())
    except OSError:
        return False


def image_path(files: HelpFiles, name: str) -> Path | None:
    """Devolve o caminho de uma imagem do manual, ou None se o nome não vale ou ela não existe."""
    return files.images / name if image_exists(files.images, name) else None


def manual_options(files: HelpFiles) -> RenderOptions:
    """Opções do manual: ids com "m-", títulos um nível abaixo e o título principal fora."""
    return RenderOptions(
        prefix=MANUAL_PREFIX,
        shift=1,
        drop_title=True,
        has_image=partial(image_exists, files.images),
        targets=DOC_TARGETS,
        own=OWN_DOCS,
        drop_sections=OWN_CONTENTS,
    )


def manual_for(files: HelpFiles, lang: str) -> ManualView:
    """Escolhe o manual do idioma (inglês cai para o português se faltar) e o renderiza."""
    wants_en = lang.lower().startswith("en")
    english = read_text(files.manual_en) if wants_en else ""
    text = english or read_text(files.manual_pt)
    doc_lang = "en-US" if english else "pt-BR"
    if not text.strip():
        return ManualView(Markup(""), (), doc_lang, wants_en and not english, False)
    rendered = render(text, manual_options(files))
    return ManualView(Markup(rendered.html), rendered.toc, doc_lang, wants_en and not english, True)


def changelog_title(version: str) -> str:
    """Converte a versão do PEP 440 no título do CHANGELOG (3.0.0rc1 vira 3.0.0-rc.1)."""
    found = PRE_RELEASE.fullmatch(version.strip())
    if found is None:
        return version.strip()
    return f"{found['base']}-{PHASES[found['phase']]}.{found['number']}"


def split_head(head: str) -> tuple[str, str]:
    """Separa "[3.0.0] - 2026-12-07" em título e data (data vazia se não houver)."""
    title, _, date = head.partition(" - ")
    return title.strip().strip("[]").strip(), date.strip()


def releases(files: HelpFiles, version: str) -> tuple[Release, ...]:
    """Lê as seções do CHANGELOG (menos "Não lançado"); a versão em uso fica marcada como atual."""
    parts = SECTION.split(read_text(files.changelog))
    current = changelog_title(version)
    found: list[Release] = []
    for index in range(1, len(parts) - 1, 2):
        title, date = split_head(parts[index])
        if title.lower() in UNRELEASED:
            continue
        options = RenderOptions(prefix=f"{CHANGELOG_PREFIX}{len(found) + 1}-", targets=DOC_TARGETS)
        html = Markup(render(parts[index + 1], options).html)
        found.append(Release(title, date, html, title == current, title == current))
    if found and not any(item.current for item in found):
        found[0] = replace(found[0], opened=True)
    return tuple(found)

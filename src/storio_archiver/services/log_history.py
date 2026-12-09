"""Leitura do ingest.log para a página Log: registros, filtro por nível, busca e paginação."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from storio_archiver.logs.formatters import INGEST_LINE_RE
from storio_archiver.logs.levels import LEVEL_NAMES

LEVEL_TRACE = "TRACE"
ROTATED_RE = re.compile(r"\.(\d+)$")


@dataclass(frozen=True)
class LogFilter:
    """O filtro já conferido: nível exato ("" = todos), busca normalizada e se TRACE aparece."""

    level: str = ""
    needle: str = ""
    show_trace: bool = False

    def accepts(self, level: str, text: str) -> bool:
        """Diz se um registro (nível e texto inteiro) passa pelo filtro."""
        if level == LEVEL_TRACE and not self.show_trace:
            return False
        if self.level and level != self.level:
            return False
        return not self.needle or self.needle in fold(text)


def fold(text: str) -> str:
    """Tira acentos e diferença de maiúsculas, para a busca achar "gravacao" em "Gravação"."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char)).casefold()


def clean_level(level: str, debug: bool) -> str:
    """Confere o nível pedido: desconhecido (ou TRACE sem debug) vale "todos" ("")."""
    name = (level or "").strip().upper()
    if name not in LEVEL_NAMES or (name == LEVEL_TRACE and not debug):
        return ""
    return name


def make_filter(level: str, query: str, debug: bool) -> LogFilter:
    """Monta o filtro a partir do que veio da página."""
    return LogFilter(clean_level(level, debug), fold((query or "").strip()), bool(debug))


def rotated_number(base: str, name: str) -> int | None:
    """Devolve o número da cópia girada ("ingest.log.3" -> 3); None se o nome não for uma cópia de `base`."""
    if not name.startswith(base):
        return None
    found = ROTATED_RE.fullmatch(name[len(base) :])
    return int(found.group(1)) if found else None


def log_files(current: Path) -> list[Path]:
    """Lista o arquivo atual e as cópias giradas que existem, da mais nova para a mais antiga."""
    copies: list[tuple[int, Path]] = []
    try:
        siblings = list(current.parent.iterdir())
    except OSError:
        siblings = []
    for path in siblings:
        number = rotated_number(current.name, path.name)
        if number is not None and path.is_file():
            copies.append((number, path))
    return [current, *(path for _number, path in sorted(copies))]


def records_of(path: Path) -> Iterator[tuple[str, str]]:
    """Percorre o arquivo e devolve (nível, texto) por registro; linha de continuação cola na anterior."""
    level, lines = "", []
    with open(path, encoding="utf-8", errors="replace") as handle:
        for raw in handle:
            line = raw.rstrip("\r\n")
            found = INGEST_LINE_RE.match(line)
            if found is None and lines:
                lines.append(line)
                continue
            if lines:
                yield level, "\n".join(lines)
            level, lines = (found.group("level") if found else ""), [line]
    if lines:
        yield level, "\n".join(lines)


def matching(path: Path, chosen: LogFilter) -> Iterator[tuple[str, str]]:
    """Percorre só os registros que passam pelo filtro, na ordem do arquivo."""
    for level, text in records_of(path):
        if chosen.accepts(level, text):
            yield level, text


def count_matching(path: Path, chosen: LogFilter) -> int:
    """Conta os registros que passam pelo filtro, sem guardar nenhum."""
    return sum(1 for _record in matching(path, chosen))


def page_bounds(total: int, page: int, size: int) -> tuple[int, int]:
    """Devolve (página válida mais próxima, quantidade de páginas); sem registros vale (1, 1)."""
    pages = max(1, -(-total // size))
    try:
        wanted = int(page)
    except (TypeError, ValueError):
        wanted = 1
    return min(max(wanted, 1), pages), pages


def read_page(
    path: Path, chosen: LogFilter, page: int, size: int, redact: Callable[[str], str]
) -> dict[str, Any]:
    """Lê uma página do arquivo, as linhas mais novas primeiro; arquivo ausente ou ilegível vem vazio."""
    try:
        total = count_matching(path, chosen)
        current, pages = page_bounds(total, page, size)
        last = total - (current - 1) * size
        first = max(0, last - size)
        kept = [
            {"line": redact(text), "level": level}
            for index, (level, text) in enumerate(matching(path, chosen))
            if first <= index < last
        ]
    except OSError:
        return {"lines": [], "page": 1, "pages": 1, "total": 0}
    kept.reverse()
    return {"lines": kept, "page": current, "pages": pages, "total": total}

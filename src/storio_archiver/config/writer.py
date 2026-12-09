"""Editor de linhas do config.ini: troca só a linha alterada e grava de forma atômica."""

from __future__ import annotations

import os
import re
import secrets
import stat
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

BOM = b"\xef\xbb\xbf"
RETRY_DELAYS = (0.05, 0.1, 0.2, 0.4)
_LINE_RE = re.compile(r"[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+")
_SECTION_RE = re.compile(r"\[(?P<name>.+)\]")
_OPTION_RE = re.compile(r"^(?P<head>[ \t]*(?P<key>[^=:]*?)[ \t]*[=:])(?P<gap>[ \t]*)(?P<value>.*)$", re.S)
_COMMENT_PREFIXES = ("#", ";")
_BAD_KEY_CHARS = ("=", ":", "\n", "\r")
_O_BINARY = getattr(os, "O_BINARY", 0)  # só existe no Windows


@dataclass
class IniLine:
    """Uma linha do arquivo, classificada como o configparser do legado a leria."""

    body: str
    eol: str
    kind: str = "other"  # "section" | "option" | "continuation" | "other"
    name: str = ""  # nome da seção ou chave em minúsculas


class IniScanner:
    """Classifica as linhas guardando o mesmo estado do configparser (seção, chave e recuo)."""

    def __init__(self) -> None:
        """Começa fora de qualquer seção."""
        self._in_section = False
        self._has_option = False
        self._indent = 0

    def feed(self, body: str, eol: str) -> IniLine:
        """Classifica a próxima linha do arquivo."""
        stripped = body.strip()
        if not stripped or stripped.startswith(_COMMENT_PREFIXES):
            return IniLine(body, eol)
        indent = len(body) - len(body.lstrip())
        if self._in_section and self._has_option and indent > self._indent:
            return IniLine(body, eol, "continuation")
        self._indent = indent
        section = _SECTION_RE.match(stripped)
        if section:
            self._in_section, self._has_option = True, False
            return IniLine(body, eol, "section", section["name"])
        option = _OPTION_RE.match(body)
        if option is None:
            return IniLine(body, eol)
        self._has_option = True
        return IniLine(body, eol, "option", option["key"].strip().lower())


def set_ini_values(path: Path, section: str, values: Mapping[str, str]) -> None:
    """Troca as chaves onde já existem (em qualquer seção) ou as acrescenta em `section`; nada mais muda."""
    _validate(section, values)
    if not values:
        return
    target = Path(os.path.realpath(path))
    original = target.read_bytes() if target.exists() else None
    updated = edit_ini_bytes(original or b"", section, values)
    if updated != original:
        _write_atomic(target, updated)


def edit_ini_bytes(data: bytes, section: str, values: Mapping[str, str]) -> bytes:
    """Aplica as trocas ao conteúdo do arquivo e devolve os novos bytes (função pura)."""
    has_bom = data.startswith(BOM)
    text = (data[len(BOM) :] if has_bom else data).decode("utf-8", "surrogateescape")
    eol = _dominant_eol(text)
    lines = _scan(text)
    pending = {key: value for key, value in values.items() if not _replace_all(lines, key, _escape(value))}
    if pending:
        _append(lines, section, pending, eol)
    body = "".join(line.body + line.eol for line in lines)
    return (BOM if has_bom else b"") + body.encode("utf-8", "surrogateescape")


def _validate(section: str, values: Mapping[str, str]) -> None:
    """Recusa nomes e valores que quebrariam o arquivo (quebra de linha, "=" na chave, chave repetida)."""
    if not section.strip() or any(char in section for char in ("]", "\n", "\r")):
        raise ValueError(f"Nome de seção inválido: {section!r}")
    for key, value in values.items():
        bad_key = not key or key != key.strip() or key.startswith((*_COMMENT_PREFIXES, "["))
        if bad_key or any(char in key for char in _BAD_KEY_CHARS):
            raise ValueError(f"Nome de chave inválido: {key!r}")
        if "\n" in value or "\r" in value:
            raise ValueError(f"O valor de '{key}' não pode ter quebra de linha.")
    if len({key.lower() for key in values}) != len(values):
        raise ValueError("A mesma chave foi pedida mais de uma vez (maiúsculas não diferenciam chaves).")


def _escape(value: str) -> str:
    """Dobra o "%" para o legado e o app novo lerem o mesmo valor (interpolação do configparser)."""
    return value.replace("%", "%%")


def _dominant_eol(text: str) -> str:
    """Descobre o fim de linha mais usado no arquivo; arquivo sem linhas usa o do sistema."""
    crlf = text.count("\r\n")
    counts = {"\r\n": crlf, "\n": text.count("\n") - crlf, "\r": text.count("\r") - crlf}
    best = max(counts, key=lambda item: counts[item])
    return best if counts[best] else os.linesep


def _scan(text: str) -> list[IniLine]:
    """Quebra o texto em linhas (guardando o fim de cada uma) e classifica todas."""
    scanner = IniScanner()
    lines: list[IniLine] = []
    for raw in _LINE_RE.findall(text):
        body = raw.rstrip("\r\n")
        lines.append(scanner.feed(body, raw[len(body) :]))
    return lines


def _replace_all(lines: list[IniLine], key: str, value: str) -> bool:
    """Troca o valor em todas as ocorrências da chave; devolve False se ela não existe."""
    wanted, found, dropping = key.lower(), False, False
    kept: list[IniLine] = []
    for line in lines:
        if line.kind == "continuation" and dropping:
            continue
        if line.kind in ("option", "section"):
            dropping = line.kind == "option" and line.name == wanted
            if dropping:
                line.body, found = _with_value(line.body, value), True
        kept.append(line)
    lines[:] = kept
    return found


def _with_value(body: str, value: str) -> str:
    """Reescreve só o valor da linha, mantendo recuo, nome como foi escrito e separador."""
    match = _OPTION_RE.match(body)
    if match is None:
        return body
    gap = match["gap"] or ("" if match["value"] else " ")
    text = match["head"] + gap + value
    return text if value else text.rstrip()


def _append(lines: list[IniLine], section: str, values: Mapping[str, str], eol: str) -> None:
    """Acrescenta as chaves ao fim da seção pedida, criando a seção se ela não existir."""
    open_ended = bool(lines) and lines[-1].eol == ""
    if open_ended:
        lines[-1].eol = eol
    position = _section_end(lines, section)
    indent = "" if position is None else _append_indent(lines, position)
    new = [
        IniLine(indent + f"{key} = {_escape(value)}".rstrip(), eol, "option", key.lower())
        for key, value in values.items()
    ]
    if position is None:
        if lines and lines[-1].body.strip():
            lines.append(IniLine("", eol))
        lines.append(IniLine(f"[{section}]", eol, "section", section))
        lines.extend(new)
    else:
        lines[position + 1 : position + 1] = new
    if open_ended:
        lines[-1].eol = ""


def _append_indent(lines: list[IniLine], position: int) -> str:
    """Escolhe o recuo da chave nova para o configparser não ler as linhas seguintes como continuação."""
    anchor = position
    while lines[anchor].kind not in ("option", "section"):
        anchor -= 1
    indent = _leading(lines[anchor].body)
    if lines[anchor].kind == "option":
        return indent
    following = next((line for line in lines[position + 1 :] if line.kind != "other"), None)
    deeper = _leading(following.body) if following is not None else ""
    return deeper if len(deeper) > len(indent) else indent


def _leading(body: str) -> str:
    """Devolve os espaços e tabulações do começo da linha."""
    return body[: len(body) - len(body.lstrip())]


def _section_end(lines: list[IniLine], section: str) -> int | None:
    """Devolve o índice da última chave da seção (ou do cabeçalho, se vazia); None se não existe."""
    start = _find_section(lines, section)
    if start is None:
        return None
    end = start
    for index in range(start + 1, len(lines)):
        if lines[index].kind == "section":
            break
        if lines[index].kind in ("option", "continuation"):
            end = index
    return end


def _find_section(lines: list[IniLine], section: str) -> int | None:
    """Acha o cabeçalho da seção: primeiro com o nome exato, depois sem diferenciar maiúsculas."""
    headers = [(index, line.name) for index, line in enumerate(lines) if line.kind == "section"]
    for index, name in headers:
        if name == section:
            return index
    for index, name in headers:
        if name.lower() == section.lower():
            return index
    return None


def _write_atomic(path: Path, data: bytes) -> None:
    """Grava em um temporário na mesma pasta e troca pelo arquivo final de uma vez."""
    temp = path.with_name(f".{path.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp")
    # O temporário já nasce com a permissão do original: as senhas nunca ficam mais expostas do que estavam.
    mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else None
    try:
        descriptor = os.open(
            temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | _O_BINARY, 0o666 if mode is None else mode
        )
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if mode is not None:
            os.chmod(temp, mode)
        replace_with_retry(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def replace_with_retry(temp: Path, path: Path, sleep: Callable[[float], None] = time.sleep) -> None:
    """Troca o arquivo com os.replace; se ele estiver em uso (PermissionError), tenta mais algumas vezes."""
    for delay in (*RETRY_DELAYS, None):
        try:
            os.replace(temp, path)
            return
        except PermissionError:
            if delay is None:
                raise
            sleep(delay)

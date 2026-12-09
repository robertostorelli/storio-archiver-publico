"""Formatos de saída do log: linha do ingest.log (igual à do legado), JSONL e transcrição do P5."""

from __future__ import annotations

import json
import logging
import math
import re
from datetime import datetime
from typing import Any

from storio_archiver.logs.api import ROOT_LOGGER
from storio_archiver.logs.levels import LEVEL_NAMES, level_name

CONTINUATION_PREFIX = "    "
CODE_PATTERN = r"[A-Z0-9]+(?:-[A-Z0-9]+)*"
# Tudo o que str.splitlines() trata como fim de linha; nada disso pode sair cru dentro de um registro.
LINE_BREAK_RE: re.Pattern[str] = re.compile("\r\n|[\n\r\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029]")
JSON_LINE_BREAKS: dict[str, str] = {"\x85": "\\u0085", "\u2028": "\\u2028", "\u2029": "\\u2029"}

# Regex oficial da primeira linha de cada registro do ingest.log:
#   "dd-mm-aaaa - HH-MM-SS -> [NÍVEL] mensagem" + " | [DEV: code=X | detalhe]" (bloco DEV opcional).
INGEST_LINE_RE: re.Pattern[str] = re.compile(
    r"^(?P<date>\d{2}-\d{2}-\d{4}) - (?P<time>\d{2}-\d{2}-\d{2}) -> "
    r"\[(?P<level>" + "|".join(LEVEL_NAMES) + r")\] "
    r"(?P<msg>.*?)"
    r"(?: \| \[DEV: (?:code=(?P<code>" + CODE_PATTERN + r")(?: \| |(?=\]$)))?(?P<dev>.*)\])?$"
)

BASE_KEYS: tuple[str, ...] = (
    "ts",
    "seq",
    "level",
    "area",
    "logger",
    "module",
    "func",
    "line",
    "thread",
    "code",
    "msg",
    "dev",
)
RESERVED_KEYS: frozenset[str] = frozenset((*BASE_KEYS, "exc", "exc_type"))


def record_message(record: logging.LogRecord) -> str:
    """Devolve a mensagem do registro; só registros de terceiros (com args) passam pelo "%"."""
    try:
        return record.getMessage()
    except Exception:
        return f"{record.msg} {record.args!r}"


def record_area(record: logging.LogRecord) -> str:
    """Devolve a área do registro: a informada pelo AppLogger ou a deduzida do nome do logger."""
    area = getattr(record, "area", "")
    if area:
        return str(area)
    name = record.name
    if name == ROOT_LOGGER:
        return "app"
    if name.startswith(ROOT_LOGGER + "."):
        name = name[len(ROOT_LOGGER) + 1 :]
    return name.split(".")[0]


def record_traceback(record: logging.LogRecord, formatter: logging.Formatter) -> str:
    """Devolve o traceback (e a pilha, se houver) do registro como texto; vazio quando não há."""
    text = record.exc_text or ""
    if not text and record.exc_info:
        text = formatter.formatException(record.exc_info)
    if record.stack_info:
        text = f"{text}\n{record.stack_info}" if text else str(record.stack_info)
    return text


def visible_break(match: re.Match[str]) -> str:
    """Devolve a forma visível de uma quebra: "\\n" para as comuns e o escape para as raras (\\x0c)."""
    found = match.group()
    if found in ("\r\n", "\n", "\r"):
        return "\\n"
    return found.encode("unicode_escape").decode("ascii")


def one_line(text: str) -> str:
    """Troca toda quebra de linha por uma sequência visível, para o registro caber em uma linha."""
    return LINE_BREAK_RE.sub(visible_break, text)


def json_safe(value: Any) -> Any:
    """Troca o que o JSON estrito recusa (NaN, infinito, chave que não é texto) em qualquer nível."""
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, dict):
        return {str(key): json_safe(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [json_safe(item) for item in value]
    return value


def iso_timestamp(created: float) -> str:
    """Formata a hora do registro em ISO 8601 com milissegundos e fuso local."""
    return datetime.fromtimestamp(created).astimezone().isoformat(timespec="milliseconds")


class IngestFormatter(logging.Formatter):
    """Linha do ingest.log no formato do legado: "dd-mm-aaaa - HH-MM-SS -> [NÍVEL] msg | [DEV: …]"."""

    def format(self, record: logging.LogRecord) -> str:
        """Devolve a linha do registro e, se houver traceback, as linhas extras recuadas."""
        extra = self.format_extra(record)
        line = self.format_line(record)
        return f"{line}\n{extra}" if extra else line

    def format_line(self, record: logging.LogRecord) -> str:
        """Devolve só a primeira linha do registro (a que casa com INGEST_LINE_RE)."""
        stamp = datetime.fromtimestamp(record.created).strftime("%d-%m-%Y - %H-%M-%S")
        content = one_line(record_message(record))
        block = self.dev_block(record)
        if block:
            content = f"{content} | [DEV: {block}]"
        return f"{stamp} -> [{level_name(record.levelno)}] {content}"

    def dev_block(self, record: logging.LogRecord) -> str:
        """Monta o miolo do bloco DEV: "code=X | detalhe", só o código, só o detalhe ou vazio."""
        code = one_line(str(getattr(record, "code", "") or "").strip())
        dev = one_line(str(getattr(record, "dev", "") or "").strip())
        parts = [f"code={code}" if code else "", dev]
        return " | ".join(part for part in parts if part)

    def format_extra(self, record: logging.LogRecord) -> str:
        """Devolve o traceback como linhas extras recuadas (nunca começam como uma linha de log)."""
        text = record_traceback(record, self)
        if not text:
            return ""
        return "\n".join(CONTINUATION_PREFIX + line for line in text.splitlines())


class JsonlFormatter(logging.Formatter):
    """Uma linha JSON por registro, com origem, código, contexto e campos extras."""

    def format(self, record: logging.LogRecord) -> str:
        """Devolve o registro como um objeto JSON estrito em uma única linha (em qualquer leitor)."""
        text = json.dumps(json_safe(self.to_dict(record)), ensure_ascii=False, default=str)
        for raw, escaped in JSON_LINE_BREAKS.items():
            text = text.replace(raw, escaped)
        return text

    def to_dict(self, record: logging.LogRecord) -> dict[str, Any]:
        """Monta o dicionário do registro: campos fixos, depois contexto, depois campos extras."""
        data: dict[str, Any] = {
            "ts": iso_timestamp(record.created),
            "seq": getattr(record, "seq", 0),
            "level": level_name(record.levelno),
            "area": record_area(record),
            "logger": record.name,
            "module": record.module,
            "func": record.funcName,
            "line": record.lineno,
            "thread": record.threadName,
            "code": str(getattr(record, "code", "") or ""),
            "msg": record_message(record),
            "dev": str(getattr(record, "dev", "") or ""),
        }
        self._merge(data, getattr(record, "context", None), "ctx_")
        self._merge(data, getattr(record, "fields", None), "field_")
        traceback_text = record_traceback(record, self)
        if traceback_text:
            data["exc_type"] = str(getattr(record, "exc_type", "") or "")
            data["exc"] = traceback_text
        return data

    def _merge(self, data: dict[str, Any], values: Any, prefix: str) -> None:
        """Junta contexto ou campos extras; nome igual a um campo fixo ganha o prefixo dado."""
        if not isinstance(values, dict):
            return
        for key, value in values.items():
            name = str(key)
            data[prefix + name if name in RESERVED_KEYS else name] = value


class TranscriptFormatter(logging.Formatter):
    """Registro da transcrição do P5: cabeçalho de uma linha e o conteúdo cru recuado logo abaixo."""

    def format(self, record: logging.LogRecord) -> str:
        """Devolve o cabeçalho (hora, nível, mensagem, campos) e o detalhe em linhas recuadas."""
        header = f"{iso_timestamp(record.created)} [{level_name(record.levelno)}] "
        header += one_line(record_message(record))
        pairs = self._pairs(record)
        if pairs:
            header = f"{header} | {pairs}"
        body = str(getattr(record, "dev", "") or "")
        extra = record_traceback(record, self)
        lines = [*body.splitlines(), *extra.splitlines()]
        return "\n".join([header, *(CONTINUATION_PREFIX + line for line in lines)])

    def _pairs(self, record: logging.LogRecord) -> str:
        """Monta "code=X chave=valor ..." com o código, o contexto e os campos extras."""
        values: dict[str, Any] = {}
        code = str(getattr(record, "code", "") or "")
        if code:
            values["code"] = code
        for source in (getattr(record, "context", None), getattr(record, "fields", None)):
            if isinstance(source, dict):
                values.update(source)
        return " ".join(f"{key}={self._value(value)}" for key, value in values.items())

    def _value(self, value: Any) -> str:
        """Formata um valor do cabeçalho: texto com espaço vai entre aspas (JSON), o resto fica cru."""
        if isinstance(value, str) and value and not re.search(r'[\s"=]', value):
            return value
        return json.dumps(value, ensure_ascii=False, default=str)

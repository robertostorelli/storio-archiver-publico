"""Ponte entre os textos de estado e a tela: chave "i18n" nos retratos e tradução no idioma do pedido."""

from __future__ import annotations

import re
from typing import Any

from storio_archiver.logs import codes as log_codes
from storio_archiver.services import text_codes
from storio_archiver.web.i18n import EN, N_, Texts

PARTS = ("flow", "scan", "settings", "connection", "schedule")
I18N = "i18n"
CELL_EXACT = (N_("Não Logado"), N_("Não Cadastrado"))
CELL_PREFIXES = (N_("Erro P5: "), N_("Logado"))
LOG_CODE_RE = re.compile(r"\[DEV: code=([A-Z][A-Z0-9-]*)")
EVENT_PARTS = {"FLOW": "flow", "SCAN": "scan", "SETTINGS": "settings", "SCHEDULE": "schedule"}


def part_with_texts(part: str, value: dict[str, Any]) -> dict[str, Any]:
    """Devolve uma cópia rasa da parte com a chave "i18n"; parte vazia ou já marcada fica como está."""
    if not isinstance(value, dict) or not value or I18N in value:
        return value
    out = dict(value)
    out[I18N] = text_codes.describe(part, value)
    return out


def with_texts(app: dict[str, Any]) -> dict[str, Any]:
    """Devolve uma cópia rasa do retrato em que flow, scan, settings, connection e schedule ganham "i18n"."""
    if not isinstance(app, dict):
        return app
    out = dict(app)
    for part in PARTS:
        if part in out:
            out[part] = part_with_texts(part, out[part])
    return out


def event_with_texts(data: dict[str, Any]) -> dict[str, Any]:
    """Devolve o dicionário de um evento com "i18n" na parte do retrato que ele leva (cópia)."""
    part = EVENT_PARTS.get(str(data.get("type", "")))
    payload = data.get("data")
    if part is None or not isinstance(payload, dict) or not isinstance(payload.get(part), dict):
        return data
    out = dict(data)
    out["data"] = {**payload, part: part_with_texts(part, payload[part])}
    return out


def translate(segments: list[Any], t: Texts) -> str:
    """Traduz os segmentos [código, parâmetros] e junta um por linha."""
    lines = []
    for code, params in segments:
        lines.append(t(text_codes.TEMPLATES[code], **{str(k): str(v) for k, v in dict(params).items()}))
    return "\n".join(lines)


def _segments(part_value: Any, field: str, rest: str, raw: str) -> list[Any]:
    """Devolve os segmentos do campo: os do "i18n" da parte, ou calculados agora."""
    given = part_value.get(I18N) if isinstance(part_value, dict) else None
    if isinstance(given, dict) and rest in given:
        found = given[rest]
        return [item for item in found if item and item[0] in text_codes.TEMPLATES]
    return [list(segment) for segment in text_codes.match(field, raw)]


def state_text(app: dict[str, Any], path: str, t: Texts) -> str:
    """Devolve o texto do caminho no idioma de `t`; sem modelo que case, o valor cru."""
    part, _, rest = path.partition(".")
    part_value = app.get(part) if isinstance(app, dict) else None
    value = text_codes.read_path(part_value, rest) if rest else part_value
    raw = "" if value is None else str(value)
    if not rest or not raw:
        return raw
    segments = _segments(part_value, path, rest, raw)
    return translate(segments, t) if segments else raw


def cell_text(value: str, t: Texts) -> str:
    """Traduz uma célula da tabela da varredura: os status exatos e os prefixos; o resto passa."""
    text = "" if value is None else str(value)
    if text in CELL_EXACT:
        return t(text)
    for prefix in CELL_PREFIXES:
        if text.startswith(prefix):
            return t(prefix) + text[len(prefix) :]
    return text


def log_code(line: str) -> str:
    """Devolve o código de uma linha do ingest.log ("" se ela não tiver)."""
    found = LOG_CODE_RE.search(str(line or ""))
    return found.group(1) if found else ""


def code_description(code: str, lang: str) -> str:
    """Devolve a descrição do código no idioma; vazio em português ou para código desconhecido."""
    if lang != EN or not code:
        return ""
    return log_codes.describe(code, lang)


def catalog(lang: str, t: Texts) -> dict[str, Any]:
    """Monta o catálogo de /api/textos: modelos no idioma e, em inglês, as descrições dos códigos."""
    textos = {code: t(template) for code, template in text_codes.TEMPLATES.items()}
    codigos = {code: info["en"] for code, info in log_codes.CODES.items()} if lang == EN else {}
    return {"lang": lang, "textos": textos, "codigos": codigos}

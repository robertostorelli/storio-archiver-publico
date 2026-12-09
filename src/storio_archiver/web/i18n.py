"""Idiomas da interface: português é a chave, inglês é a tradução; datas e números por idioma."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

PT = "pt-BR"
EN = "en-US"
LANGS = (PT, EN)
DEFAULT = PT
LANG_NAMES = {PT: "Português", EN: "English"}
COOKIE = "idioma"
COOKIE_AGE = 365 * 24 * 3600
MONTHS_EN = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
SWAP_SEPARATORS = str.maketrans({",": ".", ".": ","})


def N_(text: str) -> str:
    """Marca um texto para o catálogo sem traduzir agora (a tela traduz com t(variável))."""
    return text


def normalize(lang: str | None) -> str | None:
    """Converte "en", "EN_us" ou "pt" para "en-US" ou "pt-BR"; outro valor vira None."""
    if not lang:
        return None
    short = lang.strip().lower().replace("_", "-").split("-")[0]
    if short == "pt":
        return PT
    if short == "en":
        return EN
    return None


def request_language(cookie_value: str | None, settings_language: str | None) -> str:
    """Escolhe o idioma do pedido: cookie "idioma", depois a configuração, depois português."""
    return normalize(cookie_value) or normalize(settings_language) or DEFAULT


def load_catalog(folder: Path) -> dict[str, str]:
    """Junta os arquivos JSON de uma pasta de idioma; tradução vazia ou repetida diferente é erro."""
    merged: dict[str, str] = {}
    for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError(f"{path.name}: o catálogo precisa ser um objeto JSON")
        for key, value in data.items():
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{path.name}: tradução vazia para {key!r}")
            if merged.get(key, value) != value:
                raise ValueError(f"{path.name}: {key!r} já tem outra tradução em outro arquivo")
            merged[key] = value
    return merged


class Texts:
    """Tradutor já preso a um idioma: é o t(texto, **vars) dos templates."""

    def __init__(self, translator: Translator, lang: str) -> None:
        """Guarda o tradutor e o idioma do pedido."""
        self._translator = translator
        self.lang = lang

    def __call__(self, text: str, /, **fields: object) -> str:
        """Traduz o texto e preenche os campos {nome}."""
        return self._translator.text(self.lang, text, **fields)


class Translator:
    """Catálogos carregados uma vez; texto sem tradução sai em português."""

    def __init__(self, locales_dir: Path) -> None:
        """Lê o catálogo de inglês em locales/en (português é a própria chave)."""
        self._catalogs: dict[str, dict[str, str]] = {PT: {}, EN: load_catalog(locales_dir / "en")}

    def catalog(self, lang: str) -> dict[str, str]:
        """Devolve o catálogo de um idioma (vazio para português)."""
        return self._catalogs.get(lang, {})

    def text(self, lang: str, text: str, /, **fields: object) -> str:
        """Traduz um texto para o idioma e preenche os campos {nome}."""
        out = self.catalog(lang).get(text, text)
        return out.format(**fields) if fields else out

    def bind(self, lang: str) -> Texts:
        """Devolve o t(...) de um idioma, para entregar ao template."""
        return Texts(self, lang)


def format_date(moment: datetime | None, lang: str = DEFAULT) -> str:
    """Formata a data: 27/11/2026 em português, Nov 27, 2026 em inglês."""
    if moment is None:
        return ""
    if lang == EN:
        return f"{MONTHS_EN[moment.month - 1]} {moment.day}, {moment.year}"
    return f"{moment.day:02d}/{moment.month:02d}/{moment.year:04d}"


def format_time(moment: datetime | None, lang: str = DEFAULT, seconds: bool = False) -> str:
    """Formata a hora: 14:05 em português, 2:05 PM em inglês (com segundos, se pedido)."""
    if moment is None:
        return ""
    tail = f":{moment.second:02d}" if seconds else ""
    if lang == EN:
        hour = moment.hour % 12 or 12
        return f"{hour}:{moment.minute:02d}{tail} {'AM' if moment.hour < 12 else 'PM'}"
    return f"{moment.hour:02d}:{moment.minute:02d}{tail}"


def format_datetime(moment: datetime | None, lang: str = DEFAULT) -> str:
    """Formata data e hora: 27/11/2026 às 14:05 ou Nov 27, 2026, 2:05 PM."""
    if moment is None:
        return ""
    if lang == EN:
        return f"{format_date(moment, EN)}, {format_time(moment, EN)}"
    return f"{format_date(moment, PT)} às {format_time(moment, PT)}"


def format_number(value: float, lang: str = DEFAULT, decimals: int | None = None) -> str:
    """Formata um número: 1.234,5 em português, 1,234.5 em inglês."""
    if decimals is None:
        text = f"{value:,}"
    else:
        text = f"{value:,.{max(0, decimals)}f}"
    return text if lang == EN else text.translate(SWAP_SEPARATORS)

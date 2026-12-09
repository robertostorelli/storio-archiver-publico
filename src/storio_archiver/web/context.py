"""Contexto da web: tudo o que as rotas e o guardião compartilham, montado em create_app."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from fastapi import Request

from storio_archiver.web.forms import Flashes, FormTokens
from storio_archiver.web.i18n import Translator
from storio_archiver.web.runtime import RuntimeLike
from storio_archiver.web.sessions import SessionStore
from storio_archiver.web.sse import StreamHub
from storio_archiver.web.templating import Pages
from storio_archiver.web.throttle import LoginThrottle


@dataclass
class WebContext:
    """Peças da web criadas uma vez por app (nada de estado global de módulo)."""

    runtime: RuntimeLike
    sessions: SessionStore
    throttle: LoginThrottle
    translator: Translator
    pages: Pages
    hub: StreamHub
    forms: FormTokens
    flashes: Flashes


def locales_dir(runtime: RuntimeLike) -> Path:
    """Devolve a pasta dos catálogos: a do runtime, se ele trouxer uma (testes), ou a dos recursos."""
    given = getattr(runtime, "locales_dir", None)
    return Path(given) if given else runtime.paths.resource_dir / "locales"


def build_context(runtime: RuntimeLike) -> WebContext:
    """Monta o contexto a partir do runtime do app."""
    translator = Translator(locales_dir(runtime))
    forms = FormTokens(runtime.clock)
    flashes = Flashes()
    return WebContext(
        runtime=runtime,
        sessions=SessionStore(runtime.clock),
        throttle=LoginThrottle(runtime.clock),
        translator=translator,
        pages=Pages(runtime, translator, forms, flashes),
        hub=StreamHub(runtime.bus),
        forms=forms,
        flashes=flashes,
    )


def context_of(request: Request) -> WebContext:
    """Devolve o contexto guardado no app desta requisição."""
    return request.app.state.web

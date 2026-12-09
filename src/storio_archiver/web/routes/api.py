"""API do M0: saúde, estado do momento e eventos por cursor (JSON e SSE)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse

from storio_archiver.web.context import WebContext, context_of
from storio_archiver.web.middleware import live_role
from storio_archiver.web.security import ROLE_VIEW, Access, require_role
from storio_archiver.web.sse import SSE_HEADERS, TooManyStreams, event_dict, parse_topics
from storio_archiver.web.state import build_state
from storio_archiver.web.state_texts import catalog

router = APIRouter()
VIEW = require_role(ROLE_VIEW)
MAX_EVENTS = 500
TEXTS_CACHE = "private, max-age=86400"


@router.get("/health")
def health(request: Request) -> dict[str, Any]:
    """Diz que o servidor está de pé: só versão e identificador da execução, sem dados."""
    runtime = context_of(request).runtime
    return {"ok": True, "version": runtime.version, "boot_id": runtime.bus.boot_id}


@router.get("/api/state")
def state(request: Request, access: Annotated[Access, Depends(VIEW)]) -> dict[str, Any]:
    """Devolve o estado do momento (o cliente pede ao abrir e depois de um reset)."""
    return build_state(context_of(request).runtime, access)


@router.get("/api/events", dependencies=[Depends(VIEW)])
def events(request: Request, since: str | None = None, topics: str | None = None) -> dict[str, Any]:
    """Devolve os eventos depois do cursor: {events, cursor, reset}."""
    bus = context_of(request).runtime.bus
    found, cursor, reset = bus.since(since or None, parse_topics(topics), limit=MAX_EVENTS)
    return {"events": [event_dict(event) for event in found], "cursor": cursor, "reset": reset}


@router.get("/api/textos")
def texts(request: Request, access: Annotated[Access, Depends(VIEW)]) -> JSONResponse:
    """Devolve os modelos dos textos de estado no idioma da sessão (e, em inglês, os códigos de log)."""
    translator = context_of(request).translator
    body = catalog(access.lang, translator.bind(access.lang))
    return JSONResponse(body, headers={"Cache-Control": TEXTS_CACHE, "Vary": "Cookie"})


@router.get("/api/events/stream")
async def events_stream(
    request: Request,
    access: Annotated[Access, Depends(VIEW)],
    since: str | None = None,
    topics: str | None = None,
) -> StreamingResponse:
    """Transmite os eventos por SSE sobre o mesmo cursor; Last-Event-ID retoma de onde parou."""
    context = context_of(request)
    cursor = request.headers.get("last-event-id") or since or None
    alive = StreamAccess(context, access.session_id, access.loopback)
    try:
        client = context.hub.open(cursor, parse_topics(topics), alive)
    except TooManyStreams:
        raise HTTPException(status_code=503, detail="Conexões ao vivo demais abertas.") from None
    return StreamingResponse(client.stream(), media_type="text/event-stream", headers=SSE_HEADERS)


class StreamAccess:
    """Pergunta "este cliente ainda pode acompanhar?" feita pelo SSE a cada mensagem e batimento."""

    def __init__(self, context: WebContext, session_id: str, loopback: bool) -> None:
        """Guarda o contexto, a sessão deste cliente e se ele chegou por esta máquina."""
        self._context = context
        self._session_id = session_id
        self._loopback = loopback

    def __call__(self) -> bool:
        """Devolve True enquanto a sessão existir e ainda tiver papel (conexão aberta conta como uso)."""
        return bool(live_role(self._context, self._session_id, self._loopback))

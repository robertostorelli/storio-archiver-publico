"""Monitor P5: página e JSON do rastreador, já mascarados; só existem com o modo debug ligado."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response

from storio_archiver.web.actions import show
from storio_archiver.web.context import context_of
from storio_archiver.web.security import ROLE_VIEW, Access, require_role
from storio_archiver.web.state_texts import part_with_texts

router = APIRouter()
VIEW = require_role(ROLE_VIEW)


def monitor_snapshot(request: Request) -> dict[str, Any]:
    """Devolve o retrato do Monitor P5 com "i18n" nos textos, ou 404 com o debug desligado."""
    runtime = context_of(request).runtime
    if not runtime.store.current().debug:
        raise HTTPException(status_code=404)
    return part_with_texts("monitor", runtime.services.monitor.snapshot())


@router.get("/monitor")
def monitor_page(request: Request, access: Annotated[Access, Depends(VIEW)]) -> Response:
    """Mostra a página Monitor P5 com o que o rastreador viu até agora."""
    return show(request, access, "monitor.html", pagina="monitor", monitor=monitor_snapshot(request))


@router.get("/api/monitor", dependencies=[Depends(VIEW)])
def monitor_api(request: Request) -> dict[str, Any]:
    """Devolve o retrato do Monitor P5 em JSON (a página consulta a cada 1 s)."""
    return monitor_snapshot(request)

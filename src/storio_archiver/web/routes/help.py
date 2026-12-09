"""Página Ajuda: manual no idioma da tela, novidades do CHANGELOG, dados do app e imagens do manual."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, Response

from storio_archiver.web.actions import show
from storio_archiver.web.context import context_of
from storio_archiver.web.help import help_files, image_path, manual_for, releases
from storio_archiver.web.security import ROLE_VIEW, Access, require_role
from storio_archiver.web.state import device_context

router = APIRouter()
VIEW = require_role(ROLE_VIEW)
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}


@router.get("/ajuda")
def help_page(request: Request, access: Annotated[Access, Depends(VIEW)]) -> Response:
    """Mostra a Ajuda: o manual com sumário, as novidades por versão e os dados deste app."""
    runtime = context_of(request).runtime
    files = help_files(runtime)
    device = device_context(runtime) if access.is_local else None
    return show(
        request,
        access,
        "ajuda.html",
        pagina="ajuda",
        aparelho=device,
        manual=manual_for(files, access.lang),
        novidades=releases(files, runtime.version),
    )


@router.get("/ajuda/img/{nome:path}")
def help_image(request: Request, nome: str, access: Annotated[Access, Depends(VIEW)]) -> Response:
    """Entrega uma imagem png, jpg ou webp da pasta do manual (ou da subpasta do idioma); senão, 404."""
    path = image_path(help_files(context_of(request).runtime), nome)
    if path is None:
        raise HTTPException(status_code=404)
    return FileResponse(path, media_type=IMAGE_TYPES.get(path.suffix.lower(), "application/octet-stream"))

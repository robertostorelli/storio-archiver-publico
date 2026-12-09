"""Conversão do caminho de Windows para o caminho do volume no servidor do P5 (função pura)."""

from __future__ import annotations

import re

DEFAULT_VOLUME = "/Volumes/volume_ocf"
# Mesma expressão de lto_writer.py:377; o "." não casa quebra de linha (o resto do caminho é cortado ali).
_DRIVE_RE = re.compile(r"^[a-zA-Z]:(.*)")


def normalize_slashes(local_path: str) -> str:
    """Troca toda barra invertida por barra normal, como o legado faz antes de olhar a unidade."""
    return local_path.replace("\\", "/")


def has_drive_letter(local_path: str) -> bool:
    """Diz se o caminho começa com letra de unidade e dois-pontos (ex.: "Y:")."""
    return _DRIVE_RE.match(normalize_slashes(local_path)) is not None


def convert_path(local_path: str, volume: str) -> str:
    """Converte "Y:\\pasta" em "<volume>/pasta"; sem letra de unidade, só troca as barras."""
    normalized = normalize_slashes(local_path)
    match = _DRIVE_RE.match(normalized)
    if match:
        # O volume só é lido aqui, como no legado (valor inválido só falha quando há letra de unidade).
        return volume.rstrip("/") + match.group(1)
    return normalized

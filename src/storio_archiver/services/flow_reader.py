"""Embrulho da fábrica de leitores do fluxo: devolve o mesmo leitor e lembra o último criado (PEND-03)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from storio_archiver.archive import events
from storio_archiver.config.model import Settings
from storio_archiver.sheets.client import SheetClient

ReaderFactory = Callable[[Settings], SheetClient]


class ReaderTap:
    """Fica no lugar de `deps.reader_factory`: cria o leitor pela fábrica real e guarda a referência."""

    def __init__(self, inner: ReaderFactory) -> None:
        """Guarda a fábrica verdadeira; nenhum leitor foi criado ainda."""
        self._inner = inner
        self.last: SheetClient | None = None

    def __call__(self, settings: Settings) -> SheetClient:
        """Cria o leitor com a fábrica verdadeira, guarda e devolve o MESMO objeto."""
        reader = self._inner(settings)
        self.last = reader
        return reader

    def read_only(self) -> bool | None:
        """Diz se o último leitor criado está em somente leitura; None se ainda não há leitor."""
        if self.last is None:
            return None
        return bool(getattr(self.last, "read_only", False))


def proves_read(event_type: str, data: dict[str, Any]) -> bool:
    """Diz se o evento prova que a leitura da planilha deu certo (START, fila vazia ou sem pendências)."""
    if event_type == events.START:
        return True
    if event_type == events.WAITING_SCHEDULE:
        return bool(data.get(events.FLAG_IDLE_WAITING))
    if event_type == events.FINISHED:
        return data.get("status") == events.STATUS_NO_WORK
    return False

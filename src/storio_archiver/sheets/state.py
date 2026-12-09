"""Contrato do estado compartilhado pelos módulos da planilha (quem cumpre é o SheetClient)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from storio_archiver.logs.api import AppLogger
from storio_archiver.sheets.deps import SheetDeps
from storio_archiver.sheets.masking import SheetMasker


@dataclass
class ColumnCache:
    """Guarda o índice (base 1) das colunas "Status" e "Job ID" depois da primeira consulta."""

    status: int | None = None
    job_id: int | None = None


class SheetState(Protocol):
    """O que auth, reader, writer e autolog enxergam do cliente da planilha."""

    spreadsheet_id: str
    page_name: str
    credentials_path: str | None
    client: Any
    sheet: Any
    read_only: bool
    deps: SheetDeps
    log: AppLogger
    mask: SheetMasker
    columns: ColumnCache

    def authenticate(self) -> bool:
        """Autentica e abre a aba; devolve True quando a aba ficou disponível."""
        ...

    def find_next_available_row(self) -> int:
        """Devolve o número da primeira linha livre da aba."""
        ...

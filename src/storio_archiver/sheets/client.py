"""Cliente da planilha Google (fila de trabalho): os mesmos métodos públicos do SpreadsheetReader legado."""

from __future__ import annotations

from typing import Any

import pandas as pd

from storio_archiver.logs.api import get_logger
from storio_archiver.logs.timing import timed
from storio_archiver.sheets import auth, autolog, reader, writer
from storio_archiver.sheets.calls import safe_str
from storio_archiver.sheets.deps import SheetDeps
from storio_archiver.sheets.masking import SheetMasker
from storio_archiver.sheets.state import ColumnCache

__all__ = ["SheetClient", "SheetDeps"]

LOG_AREA = "sheets"
STEP_CODE = "SHEETS-STEP"


class SheetClient:
    """Lê e atualiza a aba de controle; autentica por conta de serviço ou OAuth e cai no CSV público."""

    def __init__(
        self,
        spreadsheet_id: str,
        page_name: str,
        credentials_path: str | None = None,
        *,
        deps: SheetDeps | None = None,
    ) -> None:
        """Guarda os parâmetros; nada é aberto antes da primeira chamada (cliente e aba começam None)."""
        self.spreadsheet_id = spreadsheet_id
        self.page_name = page_name
        self.credentials_path = credentials_path
        self.client: Any = None
        self.sheet: Any = None
        self.read_only = False
        self.deps = deps if deps is not None else SheetDeps()
        self.log = get_logger(LOG_AREA)
        self.mask = SheetMasker(spreadsheet_id)
        self.columns = ColumnCache()

    def authenticate(self) -> bool:
        """Autentica com a API do Google Sheets (conta de serviço ou OAuth) e abre a aba."""
        with timed(self.log, "Autenticação na planilha", code=STEP_CODE):
            ok = auth.authenticate(self)
        self._result("authenticate", ok, client=self.client is not None, sheet=self.sheet is not None)
        return ok

    def read_data(self) -> pd.DataFrame | None:
        """Lê os dados da planilha e devolve um DataFrame (None quando nem o CSV público responde)."""
        with timed(self.log, "Leitura da planilha", code=STEP_CODE):
            df = reader.read_data(self)
        self._result("read_data", df is not None, read_only=self.read_only)
        return df

    def update_status(self, folder_path: str, status: str, row_number: int | None = None) -> bool:
        """Atualiza a coluna de status da linha informada (ou da linha achada pelo caminho)."""
        with timed(self.log, "Gravação de status na planilha", code=STEP_CODE, row=row_number):
            ok = writer.update_status(self, folder_path, status, row_number)
        self._result("update_status", ok, row=row_number, status=status)
        return ok

    def get_status_of_row(self, row_number: int) -> str | None:
        """Consulta o status atual de uma linha diretamente na planilha."""
        with timed(self.log, "Consulta de status na planilha", code=STEP_CODE, row=row_number):
            status = reader.get_status_of_row(self, row_number)
        self._result("get_status_of_row", status is not None, row=row_number)
        return status

    def update_job_id(self, job_id: str, row_number: int) -> bool:
        """Atualiza a coluna de Job ID da linha informada."""
        with timed(self.log, "Gravação de Job ID na planilha", code=STEP_CODE, row=row_number):
            ok = writer.update_job_id(self, job_id, row_number)
        self._result("update_job_id", ok, row=row_number)
        return ok

    def validate_data(self, df: pd.DataFrame) -> bool:
        """Valida se o DataFrame tem as colunas necessárias para o processamento."""
        return reader.validate_data(self, df)

    def find_next_available_row(self) -> int:
        """Localiza a primeira linha realmente disponível (colunas A e B vazias) a partir da linha 2."""
        with timed(self.log, "Busca da próxima linha livre", code=STEP_CODE):
            row = autolog.find_next_available_row(self)
        self._result("find_next_available_row", True, row=row)
        return row

    def append_autologagem_rows(self, items: list) -> tuple[bool, int, str]:
        """Adiciona as pastas selecionadas à planilha com o status "AutoLogagem" (colunas A a H)."""
        with timed(self.log, "Inclusão de linhas AutoLogagem", code=STEP_CODE):
            result = autolog.append_autologagem_rows(self, items)
        self._result("append_autologagem_rows", result[0], added=result[1])
        return result

    def _result(self, method: str, ok: bool, **fields: Any) -> None:
        """Registra o resultado de um método público (DEBUG, SHEETS-STEP-RESULT)."""
        detail = "".join(f", {name}={safe_str(value)}" for name, value in fields.items())
        self.log.debug(
            f"Resultado de {method}: {'ok' if ok else 'sem sucesso'}.",
            self.mask.text(f"ok={ok}{detail}"),
            code="SHEETS-STEP-RESULT",
            method=method,
            ok=ok,
        )

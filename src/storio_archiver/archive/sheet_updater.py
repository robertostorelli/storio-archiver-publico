"""Escritas do fluxo na planilha, com a simulação embutida (update_sheet_status/job_id do legado)."""

from __future__ import annotations

from storio_archiver.archive.flowlog import FlowLog
from storio_archiver.sheets.client import SheetClient

CODE_SIMULATED = "FLOW-SHEET-SIMULATED"
CODE_WRITE_FAIL = "FLOW-SHEET-WRITE-FAIL"


class SheetUpdater:
    """Grava status e Job ID na planilha; em simulação sem escrita, só registra o que gravaria."""

    def __init__(self, reader: SheetClient, dry_run: bool, sheet_write: bool, log: FlowLog) -> None:
        """Guarda o leitor do ciclo, o modo do fluxo e o diário."""
        self.reader = reader
        self.dry_run = dry_run
        self.sheet_write = sheet_write
        self._log = log

    @property
    def simulated(self) -> bool:
        """Diz se a planilha NÃO é tocada: simulação sem a opção de escrever na planilha."""
        return self.dry_run and not self.sheet_write

    def update_status(self, path: str, status: str, row: int) -> bool:
        """Atualiza o status da linha (main.py:145-152); falha da planilha vira só um aviso."""
        if self.simulated:
            msg = f"[SIMULAÇÃO PLANILHA] Linha {row} - Caminho: '{path}' -> Status simulado para: '{status}'"
            dev = f"row={row}, path='{path}', status='{status}'"
            self._log.legacy(msg, dev, "info", code=CODE_SIMULATED)
            return True
        success = self._log.call("planilha.update_status", self.reader.update_status, path, status, row)
        if not success:
            msg = f"Aviso: Não foi possível atualizar o status para '{status}' na planilha (linha {row})."
            self._log.legacy(msg, f"row={row}, path='{path}'", "warning", code=CODE_WRITE_FAIL)
        return success

    def update_job_id(self, job_id: str, row: int) -> bool:
        """Atualiza o Job ID da linha (main.py:154-161); falha da planilha vira só um aviso."""
        if self.simulated:
            msg = f"[SIMULAÇÃO PLANILHA] Linha {row} -> Job ID simulado para: '{job_id}'"
            self._log.legacy(msg, f"row={row}, job_id='{job_id}'", "info", code=CODE_SIMULATED)
            return True
        success = self._log.call("planilha.update_job_id", self.reader.update_job_id, job_id, row)
        if not success:
            msg = f"Aviso: Não foi possível atualizar o Job ID para '{job_id}' na planilha (linha {row})."
            self._log.legacy(msg, f"row={row}, job_id='{job_id}'", "warning", code=CODE_WRITE_FAIL)
        return success

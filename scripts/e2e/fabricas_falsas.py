"""Fábricas falsas do e2e do M2: planilha em memória, P5 sempre simulado e varredura com catálogo simulado.

Atende o formato `FactoriesLike` de services/runtime.py. Vai para `build_services(runtime, factories=...)`,
o único ponto de injeção (não existe variável de ambiente nem opção de linha de comando para isto no app).
Nada aqui abre conexão de rede.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

import pandas as pd

from storio_archiver.archive.deps import FlowDeps
from storio_archiver.archive.factories import local_info as real_local_info
from storio_archiver.archive.factories import make_writer
from storio_archiver.p5.client import P5Client
from storio_archiver.scanner.deps import ScanDeps
from storio_archiver.scanner.service import FolderScanner

COLUMNS = ["Caminho", "Status", "Job ID", "Data", "Tamanho"]


class PlanilhaFalsa:
    """Planilha em memória com os métodos públicos do SheetClient que o fluxo e a varredura usam."""

    def __init__(self, caminhos: list[str]) -> None:
        """Começa com uma linha "Processar" para cada caminho."""
        self.read_only = False
        self.lock = threading.Lock()
        self.rows: list[list[str]] = [[path, "Processar", "", "", ""] for path in caminhos]
        self.calls: list[tuple[Any, ...]] = []

    def read_data(self) -> pd.DataFrame:
        """Devolve a grade como tabela (colunas na ordem da planilha de verdade)."""
        with self.lock:
            self.calls.append(("read_data",))
            return pd.DataFrame([list(row) for row in self.rows], columns=COLUMNS)

    def validate_data(self, df: pd.DataFrame) -> bool:
        """A grade falsa é sempre válida."""
        return True

    def get_status_of_row(self, row_number: int) -> str:
        """Devolve o status atual da linha (linha 2 = primeira de dados)."""
        with self.lock:
            return self.rows[row_number - 2][1]

    def update_status(self, folder_path: str, status: str, row_number: int) -> bool:
        """Grava o status na grade."""
        with self.lock:
            self.calls.append(("status", status, row_number))
            self.rows[row_number - 2][1] = status
            return True

    def update_job_id(self, job_id: str, row_number: int) -> bool:
        """Grava o Job ID na grade."""
        with self.lock:
            self.calls.append(("job", job_id, row_number))
            self.rows[row_number - 2][2] = job_id
            return True

    def append_autologagem_rows(self, items: list[dict[str, Any]]) -> tuple[bool, int, str]:
        """Acrescenta as pastas com o status "AutoLogagem", como a planilha de verdade."""
        with self.lock:
            for item in items:
                self.rows.append([str(item.get("local_path", "")), "AutoLogagem", "", "", ""])
            self.calls.append(("append", len(items)))
            return True, len(items), f"{len(items)} linhas adicionadas."


class FabricasFalsas:
    """Fábricas do e2e: a planilha falsa, cliente P5 sempre simulado e leitura local real."""

    def __init__(self, runtime: Any, planilha: PlanilhaFalsa) -> None:
        """Guarda o runtime (relógio, rastreador, configuração viva e parada) e a planilha comum."""
        self.runtime = runtime
        self.planilha = planilha

    def reader_factory(self, settings: Any) -> PlanilhaFalsa:
        """Devolve sempre a mesma planilha em memória."""
        return self.planilha

    def writer_factory(self, p5_config: dict[str, Any], dry_run: bool) -> P5Client:
        """Devolve SEMPRE um cliente P5 em simulação, qualquer que seja o dry_run pedido."""
        runtime = self.runtime
        return make_writer(p5_config, True, clock=runtime.clock, tracker=runtime.tracker, env={})

    def local_info(
        self, path_str: str, dry_run: bool, scan_callback: Callable[[int, int], None] | None = None
    ) -> tuple[bool, int, int, str]:
        """Leitura local real (a pasta temporária do e2e existe de verdade)."""
        read = real_local_info(self.runtime.clock, self.runtime.store.current().path_map)
        return read(path_str, dry_run, scan_callback)

    def flow_deps(self) -> FlowDeps:
        """Monta o FlowDeps com a parada do runtime (a mesma que request_stop usa)."""
        runtime = self.runtime
        return FlowDeps(
            store=runtime.store,
            clock=runtime.clock,
            stop=runtime.stop,
            reader_factory=self.reader_factory,
            writer_factory=self.writer_factory,
            local_info=self.local_info,
            config_path=runtime.paths.config_file,
        )

    def scanner(self, writer: P5Client | None, dry_run: bool) -> FolderScanner:
        """Cria a varredura sempre com dry_run=True (catálogo simulado)."""
        settings = self.runtime.store.current()
        deps = ScanDeps(
            clock=self.runtime.clock,
            tracker=self.runtime.tracker,
            path_map=settings.path_map,
            volume=settings.p5_volume,
        )
        return FolderScanner(writer=writer, dry_run=True, deps=deps)

    def non_interactive(self) -> FabricasFalsas:
        """Devolve a própria (não há OAuth no e2e)."""
        return self

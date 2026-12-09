"""Varredura e comparação: pastas digitadas x catálogo do P5 x planilha (espelha o FolderScanner legado)."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

import pandas as pd

from storio_archiver.core.winpath import win_basename
from storio_archiver.p5 import pathmap
from storio_archiver.p5.client import P5Client
from storio_archiver.p5.tracker import P5Tracker
from storio_archiver.scanner import catalog, resolver, stats
from storio_archiver.scanner.deps import ScanDeps
from storio_archiver.scanner.journal import ScanLog
from storio_archiver.scanner.records import build_record, default_p5_info
from storio_archiver.scanner.sheet_index import SheetIndex, build_sheet_index

__all__ = ["FolderScanner", "ScanDeps"]

PROGRESS_MAX = 100
ProgressCallback = Callable[[int, int, str], None]


class FolderScanner:
    """Resolve as pastas digitadas, consulta o catálogo do P5, mede o disco e cruza tudo com a planilha."""

    def __init__(
        self, writer: P5Client | None = None, dry_run: bool = False, *, deps: ScanDeps | None = None
    ) -> None:
        """Guarda o cliente P5 (`writer`, pode ser None), o modo simulação e as dependências."""
        self.writer = writer
        self.dry_run = dry_run
        self.deps = deps if deps is not None else ScanDeps()
        self._log = ScanLog(getattr(writer, "config", None) if writer else None)

    @property
    def tracker(self) -> P5Tracker:
        """Devolve o rastreador P5 em uso: o do writer (o mesmo do fluxo) ou, sem writer, o de ScanDeps."""
        tracker = getattr(getattr(self.writer, "deps", None), "tracker", None) if self.writer else None
        return tracker if tracker is not None else self.deps.tracker

    @staticmethod
    def is_drive_root(path_str: str) -> bool:
        """Verifica se o caminho informado é a raiz de uma unidade (ex.: "Y:\\", "Y:/", "Y:")."""
        return resolver.is_drive_root(path_str)

    @staticmethod
    def is_project_folder(path_str: str) -> bool:
        """Diz se o caminho já é um projeto (nome AAMMDD_ ou 3 partes ou mais)."""
        return resolver.is_project_folder(path_str)

    def resolve_single_path(self, path_str: str, expand_subdirs: bool = True) -> list[str]:
        """Resolve um caminho pela hierarquia raiz → categoria → projeto e devolve a lista de projetos."""
        return resolver.resolve_single_path(path_str, expand_subdirs, deps=self.deps, log=self._log)

    def parse_input_paths(self, text_input: str, expand_subdirs: bool = True) -> list[str]:
        """Interpreta o texto colado (um caminho por linha) e devolve os projetos sem repetição."""
        with self._log.timed("Leitura dos caminhos digitados", step="parse_input"):
            return resolver.parse_input_paths(text_input, expand_subdirs, deps=self.deps, log=self._log)

    def convert_path(self, local_path: str) -> str:
        """Converte o caminho do Windows para o caminho do volume no servidor P5."""
        if self.writer:
            return self.writer.convert_path(local_path)
        return pathmap.convert_path(local_path, self.deps.volume)

    def query_p5_indexing(
        self,
        p5_paths: list[str],
        path_to_job: Mapping[str, Any] | None = None,
        progress_callback: ProgressCallback | None = None,
    ) -> dict[str, dict[str, Any]]:
        """Consulta o catálogo do P5 em um lote único (ou simula) e devolve caminho P5 -> registro."""
        with self._log.timed("Consulta ao catálogo do P5", step="catalog", paths=len(p5_paths)):
            return catalog.query_p5_indexing(
                p5_paths,
                path_to_job,
                progress_callback,
                writer=self.writer,
                dry_run=self.dry_run,
                tracker=self.tracker,
                log=self._log,
            )

    def get_quick_folder_stats(self, local_path_str: str, max_depth: int = 4) -> tuple[int, int, float]:
        """Devolve (arquivos, bytes, GB) da pasta de forma rápida; (0, 0, 0.0) se ela não existir."""
        return stats.get_quick_folder_stats(local_path_str, max_depth, deps=self.deps, log=self._log)

    def scan_and_compare(
        self,
        text_input: str,
        df_sheet: pd.DataFrame | None = None,
        progress_callback: ProgressCallback | None = None,
        expand_subdirs: bool = True,
    ) -> list[dict[str, Any]]:
        """Executa a varredura completa e devolve um registro por pasta, pronto para a tabela."""
        with self._log.timed("Varredura e comparação", step="scan"):
            local_paths = self.parse_input_paths(text_input, expand_subdirs=expand_subdirs)
            if not local_paths:
                msg = "Nenhum caminho válido foi identificado no texto inserido."
                self._log.inherited("warning", msg, "", code="SCAN-INPUT-EMPTY")
                return []
            with self._log.timed("Índice da planilha", step="sheet_index"):
                index = build_sheet_index(df_sheet, self._log)
            path_pairs, path_to_job = self._pair_paths(local_paths, index)
            self._progress(progress_callback, 10, "Consultando catálogo do Archiware P5...")
            p5_results = self.query_p5_indexing(
                [p5_path for _, p5_path in path_pairs],
                path_to_job=path_to_job,
                progress_callback=progress_callback,
            )
            total_items = len(path_pairs)
            msg = f"Calculando tamanhos em disco para {total_items} pastas..."
            self._progress(progress_callback, 40, msg)
            stats_map = self._collect_stats([local_path for local_path, _ in path_pairs])
            records = self._build_records(path_pairs, p5_results, index, stats_map, progress_callback)
            self._progress(progress_callback, 100, "Varredura e comparação finalizadas!")
            self._log_done(records, total_items)
            return records

    def _pair_paths(
        self, local_paths: list[str], index: SheetIndex
    ) -> tuple[list[tuple[str, str]], dict[str, str]]:
        """Converte cada caminho para o P5 e separa o Job ID que a planilha já tem para ele."""
        path_pairs: list[tuple[str, str]] = []
        path_to_job: dict[str, str] = {}
        with self._log.timed("Conversão dos caminhos para o P5", step="convert", paths=len(local_paths)):
            for local_path in local_paths:
                p5_path = self.convert_path(local_path)
                path_pairs.append((local_path, p5_path))
                sheet_info = index.lookup(local_path)
                if sheet_info and sheet_info.get("job_id"):
                    path_to_job[p5_path] = str(sheet_info["job_id"]).strip()
        return path_pairs, path_to_job

    def _fetch_stats(self, local_path: str) -> tuple[str, tuple[int, int, float]]:
        """Mede uma pasta e devolve (caminho, medição); roda nas threads do pool."""
        return local_path, self.get_quick_folder_stats(local_path)

    def _collect_stats(self, local_paths: list[str]) -> dict[str, tuple[int, int, float]]:
        """Mede todas as pastas em paralelo, com recuo para a medição em sequência."""
        with self._log.timed("Medição das pastas no disco", step="stats", paths=len(local_paths)):
            return stats.collect_stats(
                local_paths,
                self._fetch_stats,
                self.get_quick_folder_stats,
                self.deps.executor_factory,
                self._log,
            )

    def _build_records(
        self,
        path_pairs: list[tuple[str, str]],
        p5_results: Mapping[str, dict[str, Any]],
        index: SheetIndex,
        stats_map: Mapping[str, tuple[int, int, float]],
        progress_callback: ProgressCallback | None,
    ) -> list[dict[str, Any]]:
        """Cruza cada pasta com o P5 e a planilha e monta os registros, avisando o progresso de 50 a 98."""
        records: list[dict[str, Any]] = []
        total_items = len(path_pairs)
        with self._log.timed("Cruzamento P5 x planilha x disco", step="records", paths=total_items):
            for idx, (local_path, p5_path) in enumerate(path_pairs, 1):
                pct = int(50 + (idx / total_items) * 48)
                msg = f"Cruzando [{idx}/{total_items}]: {win_basename(local_path)}"
                self._progress(progress_callback, pct, msg)
                record, rule = build_record(
                    local_path,
                    p5_path,
                    p5_results.get(p5_path, default_p5_info()),
                    index.lookup(local_path),
                    stats_map.get(local_path, stats.EMPTY_STATS),
                    self.deps.from_timestamp,
                )
                dev = (
                    f"path='{local_path}', regra={rule}, status_p5='{record['p5_status_str']}', "
                    f"planilha={index.match_kind(local_path)}, selecionado={record['selected']}"
                )
                self._log.extra("trace", "Registro da pasta montado.", dev, code="SCAN-RECORD")
                records.append(record)
        return records

    def _progress(self, progress_callback: ProgressCallback | None, pct: int, msg: str) -> None:
        """Registra o progresso e avisa quem pediu (pct, 100, mensagem), como o legado."""
        self._log.extra("trace", "Progresso da varredura.", f"pct={pct}, msg='{msg}'", code="SCAN-PROGRESS")
        if progress_callback:
            progress_callback(pct, PROGRESS_MAX, msg)

    def _log_done(self, records: list[dict[str, Any]], total_items: int) -> None:
        """Registra o resumo final da varredura com as mesmas contagens do legado."""
        p5_indexed = sum(1 for record in records if record["is_p5_indexed"])
        in_sheet = sum(1 for record in records if record["in_sheet"])
        self._log.inherited(
            "success",
            f"Varredura e comparação concluídas para {total_items} pastas.",
            f"p5_indexed={p5_indexed}, in_sheet={in_sheet}",
            code="SCAN-DONE",
        )

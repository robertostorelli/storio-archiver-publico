"""Dublês e montagem para os testes do serviço de varredura (área B): planilha falsa, fábricas e gravador."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from storio_archiver.archive.factories import make_writer
from storio_archiver.config.redaction import redactor_for
from storio_archiver.config.store import ConfigStore
from storio_archiver.core.clock import FakeClock
from storio_archiver.core.events import Event, EventBus
from storio_archiver.core.paths import AppPaths
from storio_archiver.p5.tracker import P5Tracker
from storio_archiver.scanner.deps import ScanDeps
from storio_archiver.scanner.service import FolderScanner
from storio_archiver.services.scan_service import ScanService

CONFIG_INI = (
    "[P5]\nip = 192.0.2.1\nuser = usuario-sintetico\npassword = senha-sintetica\nvolume = LTO_TESTE\n\n"
    "[GoogleSheets]\nID = ID-FALSO-0000000000000000\npage = Fila\n"
)
WAIT = 10.0


def make_record(name: str, **changes: Any) -> dict[str, Any]:
    """Monta um registro de varredura no formato do scanner, com valores neutros."""
    record: dict[str, Any] = {
        "selected": False,
        "folder_name": name,
        "local_path": f"Y:\\01_PROJETOS\\{name}",
        "p5_path": f"/Volumes/LTO_TESTE/01_PROJETOS/{name}",
        "is_p5_indexed": False,
        "p5_status_str": "Não Logado",
        "in_sheet": False,
        "sheet_status": "Não Cadastrado",
        "archive_date": "--",
        "archive_size": "--",
        "archive_size_bytes": 0,
        "lto_tape": "--",
        "size": "1.234 B",
        "size_bytes": 1234,
        "file_count": 3,
    }
    record.update(changes)
    return record


def sample_records() -> list[dict[str, Any]]:
    """Quatro registros variados: pendente, arquivado com fita, arquivado sem prova e erro já na planilha."""
    return [
        make_record("260105_ALFA", selected=True),
        make_record(
            "250301_CHARLIE",
            is_p5_indexed=True,
            p5_status_str="Arquivado",
            archive_date="01/03/2025 10:00",
            archive_size="2.000 B",
            archive_size_bytes=2000,
            lto_tape="LTO001",
            size="9.000 B",
            size_bytes=9000,
            file_count=7,
            in_sheet=True,
            sheet_status="Concluido",
        ),
        make_record("240101_Bravo", is_p5_indexed=True, p5_status_str="Logado", size_bytes=50, size="50 B"),
        make_record(
            "230909_delta",
            p5_status_str="Erro P5",
            in_sheet=True,
            sheet_status="Processar",
            size_bytes=0,
            size="--",
            file_count=0,
        ),
    ]


class FakeSheet:
    """Planilha falsa em memória: mesmos métodos que o serviço usa, com portões para segurar a thread."""

    def __init__(self, data: Any = None) -> None:
        """Começa gravável, sem erro e sem portão."""
        self.data = data
        self.read_only = False
        self.calls: list[tuple[str, Any]] = []
        self.read_error: Exception | None = None
        self.append_error: BaseException | None = None
        self.append_result: tuple[Any, Any, Any] | None = None
        self.gate: threading.Event | None = None
        self.entered = threading.Event()
        self.threads: list[str] = []

    def _hold(self) -> None:
        """Avisa que a thread chegou e espera o portão, se houver."""
        self.threads.append(threading.current_thread().name)
        self.entered.set()
        if self.gate is not None:
            assert self.gate.wait(WAIT), "o portão do teste não foi aberto"

    def read_data(self) -> Any:
        """Devolve os dados configurados (None imita a leitura que não trouxe nada)."""
        self.calls.append(("read_data", None))
        self._hold()
        if self.read_error is not None:
            raise self.read_error
        return self.data

    def append_autologagem_rows(self, items: list[dict[str, Any]]) -> tuple[Any, Any, Any]:
        """Registra a inclusão e devolve o resultado configurado (padrão: sucesso com todas as linhas)."""
        self.calls.append(("append", list(items)))
        self._hold()
        if self.append_error is not None:
            raise self.append_error
        if self.append_result is not None:
            return self.append_result
        return True, len(items), f"{len(items)} linhas adicionadas."

    def appended(self) -> list[list[dict[str, Any]]]:
        """Devolve as listas entregues a append_autologagem_rows, na ordem."""
        return [payload for name, payload in self.calls if name == "append"]


class ScriptedScanner:
    """Varredura roteirizada: devolve os registros dados sem tocar em disco nem no P5."""

    def __init__(self, records: list[dict[str, Any]], error: Exception | None = None) -> None:
        """Guarda o roteiro."""
        self.records = records
        self.error = error
        self.calls: list[dict[str, Any]] = []

    def scan_and_compare(
        self,
        text_input: str,
        df_sheet: Any = None,
        progress_callback: Any = None,
        expand_subdirs: bool = True,
    ) -> list[dict[str, Any]]:
        """Anota a chamada, avisa dois progressos e devolve os registros (ou levanta o erro do roteiro)."""
        self.calls.append({"text": text_input, "df_sheet": df_sheet, "expand_subdirs": expand_subdirs})
        if progress_callback is not None:
            progress_callback(10, 100, "Consultando catálogo do Archiware P5...")
            progress_callback(10, 100, "Consultando catálogo do Archiware P5...")
        if self.error is not None:
            raise self.error
        if progress_callback is not None:
            progress_callback(100, 100, "Varredura e comparação finalizadas!")
        return self.records


@dataclass
class FakeFactories:
    """Fábricas falsas (atendem FactoriesLike): planilha em memória e cliente P5 real em simulação."""

    runtime: Any
    sheet: FakeSheet
    scripted: ScriptedScanner | None = None
    interactive: bool = True
    tracker: P5Tracker = None  # type: ignore[assignment]
    log: list[tuple[Any, ...]] = field(default_factory=list)
    reader_error: Exception | None = None

    def __post_init__(self) -> None:
        """Cria o rastreador único da execução."""
        if self.tracker is None:
            self.tracker = P5Tracker(self.runtime.clock)

    def reader_factory(self, settings: Any) -> FakeSheet:
        """Devolve a planilha falsa e anota com que permissão ela foi pedida."""
        self.log.append(("reader", self.interactive, settings.spreadsheet_page))
        if self.reader_error is not None:
            raise self.reader_error
        return self.sheet

    def writer_factory(self, p5_config: dict[str, Any], dry_run: bool) -> Any:
        """Anota o pedido e devolve SEMPRE um cliente P5 em simulação (não abre conexão)."""
        self.log.append(("writer", self.interactive, dry_run, p5_config.get("ip")))
        return make_writer(p5_config, True, clock=self.runtime.clock, tracker=self.tracker, env={})

    def scanner(self, writer: Any, dry_run: bool) -> Any:
        """Anota o pedido e devolve a varredura roteirizada ou a real com catálogo simulado."""
        self.log.append(("scanner", self.interactive, dry_run, writer is not None))
        if self.scripted is not None:
            return self.scripted
        deps = ScanDeps(clock=self.runtime.clock, tracker=self.tracker, volume="LTO_TESTE")
        return FolderScanner(writer=writer, dry_run=True, deps=deps)

    def non_interactive(self) -> FakeFactories:
        """Devolve fábricas iguais (mesmos registros e mesma planilha) sem permissão de OAuth."""
        return FakeFactories(
            self.runtime, self.sheet, self.scripted, False, self.tracker, self.log, self.reader_error
        )

    def made(self, kind: str) -> list[tuple[Any, ...]]:
        """Devolve as chamadas anotadas de um tipo ("reader", "writer" ou "scanner")."""
        return [entry for entry in self.log if entry[0] == kind]


class FakeWatch:
    """Dublê do SheetWatch: guarda cada aviso recebido."""

    def __init__(self, error: Exception | None = None) -> None:
        """Começa sem avisos."""
        self.notes: list[tuple[bool, str]] = []
        self.error = error

    def note(self, read_only: bool, source: str) -> None:
        """Guarda o aviso (ou levanta o erro configurado)."""
        if self.error is not None:
            raise self.error
        self.notes.append((read_only, source))


class Recorder:
    """Assinante do barramento que guarda os eventos SCAN na ordem em que saem."""

    def __init__(self) -> None:
        """Começa vazio."""
        self.events: list[Event] = []

    def __call__(self, event: Event) -> None:
        """Guarda o evento se ele for da varredura."""
        if event.type == "SCAN":
            self.events.append(event)

    def names(self) -> list[str]:
        """Devolve os nomes (`data["event"]`) na ordem de publicação."""
        return [event.data["event"] for event in self.events]

    def last(self, name: str) -> dict[str, Any]:
        """Devolve o `data` do último evento com esse nome."""
        return [event.data for event in self.events if event.data["event"] == name][-1]

    def clear(self) -> None:
        """Esquece o que já foi visto."""
        self.events.clear()


@dataclass
class Kit:
    """O serviço montado para um teste, com tudo o que o cerca."""

    service: ScanService
    runtime: Any
    factories: FakeFactories
    sheet: FakeSheet
    seen: Recorder
    watch: FakeWatch

    def scan(self, text: str = "Y:\\01_PROJETOS", expand: bool = True, **options: Any) -> None:
        """Roda uma varredura até o fim e confere que foi aceita."""
        assert self.service.start(text, expand, **options) == "started"
        assert self.service.join(WAIT)

    def rev(self) -> int:
        """Devolve a revisão atual da lista."""
        return self.service.snapshot()["rev"]

    def selected_names(self) -> list[str]:
        """Devolve os nomes das linhas marcadas, na ordem atual."""
        return [row["cells"][0] for row in self.service.rows() if row["selected"]]


def make_runtime(root: Path, config: bool = True) -> Any:
    """Monta o mínimo de runtime que o serviço usa: configuração real, barramento real e relógio falso."""
    if config:
        (root / "config.ini").write_bytes(CONFIG_INI.encode("utf-8"))
    paths = AppPaths(
        root, root / "logs", root, root / "config.ini", root / "ingest.log", root / ".lock", False
    )
    clock = FakeClock()
    store = ConfigStore(paths, {})
    redactor = redactor_for(store.current())  # o mesmo mascarador do app: senhas e ID da planilha
    return SimpleNamespace(store=store, bus=EventBus(clock), clock=clock, redactor=redactor)


def make_kit(
    root: Path,
    records: list[dict[str, Any]] | None = None,
    *,
    config: bool = True,
    real_scanner: bool = False,
    error: Exception | None = None,
) -> Kit:
    """Monta o serviço com dublês; por padrão a varredura é roteirizada com `sample_records()`."""
    runtime = make_runtime(root, config)
    sheet = FakeSheet()
    scripted = None
    if not real_scanner:
        scripted = ScriptedScanner(sample_records() if records is None else records, error)
    factories = FakeFactories(runtime, sheet, scripted)
    watch = FakeWatch()
    seen = Recorder()
    runtime.bus.subscribe(seen)
    return Kit(ScanService(runtime, factories, watch), runtime, factories, sheet, seen, watch)

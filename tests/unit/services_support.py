"""Apoio dos testes da área A do M2: runtime sintético, fábricas falsas, planilha em memória e coletores."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from storio_archiver.archive.deps import FlowDeps
from storio_archiver.archive.factories import make_writer
from storio_archiver.config.redaction import redactor_for
from storio_archiver.config.store import ConfigStore
from storio_archiver.core.clock import FakeClock
from storio_archiver.core.events import Event, EventBus
from storio_archiver.core.paths import AppPaths
from storio_archiver.core.stop import StopToken
from storio_archiver.logs.levels import TRACE, register_levels
from storio_archiver.p5.states import SSHState
from storio_archiver.p5.tracker import P5Tracker
from storio_archiver.services.archive_service import ArchiveService
from storio_archiver.services.console import RunConsole
from storio_archiver.services.sheet_watch import SheetWatch

ALFA = "Y:\\PROJETOS\\260101_ALFA"
BETA = "Y:\\PROJETOS\\260102_BETA"
SENHA = "senha-p5-sintetica"
CONFIG = (
    "[P5]\nip = 192.0.2.1\nuser = operador\npassword = " + SENHA + "\n\n"
    "[GoogleSheets]\nID = ID-FALSO-PLANILHA-0123456789\nPage = Aba de teste\nprocessar_Logado = false\n\n"
    "[Scheduler]\nscheduler_enabled = {enabled}\nscheduler_start = {start}\nscheduler_end = {end}\n"
)
WAIT = 10.0


def make_paths(root: Path) -> AppPaths:
    """Monta os caminhos do app dentro da pasta temporária do teste."""
    return AppPaths(
        root, root / "logs", root, root / "config.ini", root / "ingest.log", root / ".lock", False
    )


def make_store(
    root: Path, enabled: bool = False, start: str = "21:00", end: str = "06:00", config: bool = True
) -> ConfigStore:
    """Cria a configuração viva de verdade sobre um config.ini sintético (ou sem ele)."""
    if config:
        text = CONFIG.format(enabled=str(enabled).lower(), start=start, end=end)
        (root / "config.ini").write_bytes(text.encode("utf-8"))
    return ConfigStore(make_paths(root), {})


def outside_window() -> tuple[str, str]:
    """Devolve uma janela de uma hora que começa daqui a duas horas (a hora atual fica sempre fora)."""
    now = datetime.now()
    return (now + timedelta(hours=2)).strftime("%H:%M"), (now + timedelta(hours=3)).strftime("%H:%M")


class FakeLogging:
    """Log falso do runtime: só anota os pedidos de descarga."""

    def __init__(self) -> None:
        """Começa sem nenhuma descarga pedida."""
        self.flushes: list[float] = []

    def flush(self, timeout: float = 5.0) -> bool:
        """Anota o prazo pedido e diz que descarregou."""
        self.flushes.append(timeout)
        return True

    def levels(self) -> dict[str, str]:
        """Níveis fixos."""
        return {"ingest": "DEBUG"}


@dataclass
class FakeRuntime:
    """Runtime sintético com os campos de ServiceRuntime (e `services`, como o do app)."""

    paths: AppPaths
    store: ConfigStore
    clock: Any
    bus: EventBus
    mode: str = "window"
    version: str = "0.0.0-teste"
    stop: StopToken = field(default_factory=StopToken)
    logging: FakeLogging = field(default_factory=FakeLogging)
    env: dict[str, str] = field(default_factory=dict)
    redactor: Any = None
    tracker: Any = None
    services: Any = None


def make_runtime(root: Path, *, mode: str = "window", clock: Any = None, **config: Any) -> FakeRuntime:
    """Monta o runtime sintético: ConfigStore real, EventBus real e relógio falso (ou o dado)."""
    store = make_store(root, **config)
    used = clock if clock is not None else FakeClock()
    runtime = FakeRuntime(paths=make_paths(root), store=store, clock=used, bus=EventBus(used), mode=mode)
    runtime.redactor = redactor_for(store.current())
    runtime.tracker = P5Tracker(used)
    return runtime


class FakeSheet:
    """Planilha falsa em memória: as escritas mudam a grade, como a planilha de verdade."""

    def __init__(self, shared: Shared) -> None:
        """Liga o leitor à grade comum; nasce com read_only falso, como o leitor real."""
        self.shared = shared
        self.read_only = False

    def read_data(self) -> pd.DataFrame | None:
        """Devolve a grade como tabela (ou None, se a leitura estiver quebrada) e fixa o read_only."""
        self.shared.calls.append(("read_data",))
        if self.shared.unreadable:
            return None
        self.read_only = self.shared.read_only
        rows = [list(row) for row in self.shared.rows]
        return pd.DataFrame(rows, columns=["Caminho", "Status", "Job ID"])

    def validate_data(self, df: pd.DataFrame) -> bool:
        """A grade falsa é sempre válida."""
        return True

    def get_status_of_row(self, row_number: int) -> str:
        """Devolve o status atual da linha."""
        return self.shared.rows[row_number - 2][1]

    def update_status(self, folder_path: str, status: str, row_number: int) -> bool:
        """Grava o status na grade e anota a chamada."""
        self.shared.calls.append(("status", status, row_number))
        self.shared.rows[row_number - 2][1] = status
        return True

    def update_job_id(self, job_id: str, row_number: int) -> bool:
        """Grava o Job ID na grade e anota a chamada."""
        self.shared.calls.append(("job", job_id, row_number))
        self.shared.rows[row_number - 2][2] = job_id
        return True


class FakeWriter:
    """Cliente P5 falso roteirizado: aprova tudo; `during_job` roda no meio do monitoramento."""

    ssh_state = SSHState.DISCONNECTED

    def __init__(self, shared: Shared) -> None:
        """Liga o cliente ao estado comum do teste."""
        self.shared = shared
        self.last_job_id_inferred = False
        self.closed = 0

    def check_connection(self) -> bool:
        """Conexão boa, a não ser que o teste a derrube."""
        return self.shared.connection_ok

    def convert_path(self, local_path: str) -> str:
        """Conversão fixa."""
        return "/Volumes/acervo/" + local_path.rsplit("\\", 1)[-1]

    def check_tape_space(self, plan_id: str, required_bytes: int) -> tuple[bool, str]:
        """Fita sempre aprovada."""
        return True, "ok"

    def archive_folder(self, plan_id: str, client_name: str, p5_path: str) -> tuple[bool, str]:
        """Devolve um Job ID por submissão (deduzido, se o teste pedir)."""
        self.shared.jobs += 1
        self.last_job_id_inferred = self.shared.inferred
        return True, f"700{self.shared.jobs}"

    def monitor_job(self, **kwargs: Any) -> tuple[bool, str]:
        """Roda o gancho (se houver), informa o progresso e conclui o job com o status do teste."""
        if self.shared.during_job is not None:
            self.shared.during_job()
        kwargs["progress_callback"](
            {"job_id": kwargs["job_id"], "pct": 100, "elapsed": 7, "eta": 0, "speed": 12.5}
        )
        return self.shared.final_status in ("Concluido", "Concluido com Alerta"), self.shared.final_status

    def close(self) -> None:
        """Conta o fechamento e levanta o que o teste mandar (para a exceção tardia)."""
        self.closed += 1
        self.shared.closed += 1
        if self.shared.close_raises is not None:
            raise self.shared.close_raises


@dataclass
class Shared:
    """O que todas as fábricas falsas de um teste dividem: grade, chamadas e botões de falha."""

    rows: list[list[str]]
    read_only: bool = False
    unreadable: bool = False
    connection_ok: bool = True
    inferred: bool = False
    final_status: str = "Concluido"
    fake_writer: bool = False  # True: cliente falso mesmo em simulação
    during_job: Callable[[], None] | None = None
    close_raises: BaseException | None = None
    calls: list[tuple[Any, ...]] = field(default_factory=list)
    readers: list[FakeSheet] = field(default_factory=list)
    writers: list[Any] = field(default_factory=list)
    writer_args: list[tuple[bool, bool]] = field(default_factory=list)  # (dry_run, interativo)
    deps_from: list[bool] = field(default_factory=list)  # allow_interactive de quem montou o FlowDeps
    jobs: int = 0
    closed: int = 0


class FakeFactories:
    """Atende FactoriesLike: planilha em memória, P5 real em simulação ou cliente falso, zero rede."""

    def __init__(self, runtime: FakeRuntime, shared: Shared, allow_interactive: bool = True) -> None:
        """Guarda o runtime e o estado comum."""
        self.runtime = runtime
        self.shared = shared
        self.allow_interactive = allow_interactive

    def reader_factory(self, settings: Any) -> FakeSheet:
        """Cria um leitor novo sobre a mesma grade."""
        self.shared.readers.append(FakeSheet(self.shared))
        return self.shared.readers[-1]

    def writer_factory(self, p5_config: dict[str, Any], dry_run: bool) -> Any:
        """Em simulação, o cliente P5 real (que não abre conexão); fora dela, sempre o cliente falso."""
        self.shared.writer_args.append((dry_run, self.allow_interactive))
        if dry_run and not self.shared.fake_writer:
            runtime = self.runtime
            writer: Any = make_writer(p5_config, True, clock=runtime.clock, tracker=runtime.tracker, env={})
        else:
            writer = FakeWriter(self.shared)
        self.shared.writers.append(writer)
        return writer

    def local_info(
        self, path_str: str, dry_run: bool, scan_callback: Callable[[int, int], None] | None = None
    ) -> tuple[bool, int, int, str]:
        """Tamanhos fixos, com um aviso de progresso como a leitura real faz."""
        if scan_callback is not None:
            scan_callback(2, 2048)
        return True, 2048, 2, ""

    def flow_deps(self) -> FlowDeps:
        """Monta o FlowDeps com a parada do runtime (a mesma que request_stop usa)."""
        self.shared.deps_from.append(self.allow_interactive)
        return FlowDeps(
            store=self.runtime.store,
            clock=self.runtime.clock,
            stop=self.runtime.stop,
            reader_factory=self.reader_factory,
            writer_factory=self.writer_factory,
            local_info=self.local_info,
        )

    def scanner(self, writer: Any, dry_run: bool) -> Any:
        """A área A não varre."""
        raise NotImplementedError

    def non_interactive(self) -> FakeFactories:
        """Devolve as mesmas fábricas (mesmo estado comum) sem permissão para o OAuth."""
        return FakeFactories(self.runtime, self.shared, allow_interactive=False)


class FakeAwake:
    """Anota quem pediu e quem devolveu o "manter acordado" (ação, thread)."""

    def __init__(self, result: bool = True, error: Exception | None = None) -> None:
        """Guarda o que acquire devolve (ou levanta)."""
        self.result = result
        self.error = error
        self.calls: list[tuple[str, str, int]] = []

    def acquire(self, reason: str) -> bool:
        """Anota o pedido e devolve (ou levanta) o que o teste mandou."""
        self.calls.append(("acquire", reason, threading.get_ident()))
        if self.error is not None:
            raise self.error
        return self.result

    def release(self) -> None:
        """Anota a devolução."""
        self.calls.append(("release", "", threading.get_ident()))


class FlowEvents:
    """Assina o barramento e guarda os eventos de estado, com espera por condição."""

    def __init__(self, bus: EventBus) -> None:
        """Começa a guardar tudo o que for publicado a partir de agora."""
        self.events: list[Event] = []
        self._changed = threading.Condition()
        self.cancel = bus.subscribe(self._on_event)

    def _on_event(self, event: Event) -> None:
        """Guarda o evento e acorda quem espera."""
        with self._changed:
            self.events.append(event)
            self._changed.notify_all()

    def flow(self) -> list[tuple[str, dict[str, Any]]]:
        """Devolve (nome do evento, retrato) de cada FLOW publicado, na ordem."""
        with self._changed:
            return [(e.data["event"], e.data["flow"]) for e in self.events if e.type == "FLOW"]

    def names(self) -> list[str]:
        """Devolve só os nomes dos eventos FLOW, na ordem."""
        return [name for name, _ in self.flow()]

    def of(self, kind: str) -> list[dict[str, Any]]:
        """Devolve os dados dos eventos de um tipo (ex.: WARNINGS)."""
        with self._changed:
            return [e.data for e in self.events if e.type == kind]

    def wait(self, check: Callable[[str, dict[str, Any]], bool], timeout: float = WAIT) -> dict[str, Any]:
        """Espera um FLOW que satisfaça a condição e devolve o retrato dele; falha se o prazo acabar."""
        deadline = time.monotonic() + timeout
        with self._changed:
            while True:
                for event in self.events:
                    if event.type == "FLOW" and check(event.data["event"], event.data["flow"]):
                        return event.data["flow"]
                remaining = deadline - time.monotonic()
                assert remaining > 0, f"o evento esperado não chegou; chegaram: {self.names_unlocked()}"
                self._changed.wait(remaining)

    def names_unlocked(self) -> list[str]:
        """Nomes dos FLOW já guardados (para a mensagem de falha, com a condição já presa)."""
        return [e.data["event"] for e in self.events if e.type == "FLOW"]


class LogCapture(logging.Handler):
    """Guarda os registros de log da árvore do app, com código, detalhe e contexto."""

    def __init__(self) -> None:
        """Começa vazio e aceita todos os níveis."""
        super().__init__(level=1)
        self.items: list[dict[str, Any]] = []

    def emit(self, record: logging.LogRecord) -> None:
        """Guarda nível, mensagem, detalhe, código, contexto e se veio com traceback."""
        self.items.append(
            {
                "level": record.levelname,
                "msg": record.getMessage(),
                "dev": getattr(record, "dev", ""),
                "code": getattr(record, "code", ""),
                "context": dict(getattr(record, "context", {}) or {}),
                "traceback": record.exc_info is not None,
                "area": record.name.rsplit(".", 1)[-1],
            }
        )

    def by_code(self, code: str) -> list[dict[str, Any]]:
        """Devolve os registros com o código dado."""
        return [item for item in list(self.items) if item["code"] == code]


@contextmanager
def capturing_logs() -> Iterator[LogCapture]:
    """Liga a captura na árvore "storio.archiver" em TRACE enquanto o bloco roda."""
    register_levels()
    root = logging.getLogger("storio.archiver")
    handler = LogCapture()
    before = root.level
    root.setLevel(TRACE)
    root.addHandler(handler)
    try:
        yield handler
    finally:
        root.removeHandler(handler)
        root.setLevel(before)


@dataclass
class Bench:
    """Bancada pronta: runtime, fábricas falsas, serviço do fluxo e os coletores."""

    runtime: FakeRuntime
    shared: Shared
    factories: FakeFactories
    awake: FakeAwake
    console: RunConsole
    watch: SheetWatch
    service: ArchiveService
    events: FlowEvents

    def finish(self, timeout: float = WAIT) -> dict[str, Any]:
        """Espera a thread do fluxo terminar e devolve o retrato final."""
        assert self.service.join(timeout), "a thread do fluxo não terminou"
        return self.service.snapshot()


def make_bench(root: Path, rows: list[list[str]] | None = None, **runtime_args: Any) -> Bench:
    """Monta a bancada do ArchiveService com a grade dada (padrão: dois itens para processar)."""
    runtime = make_runtime(root, **runtime_args)
    grid = rows if rows is not None else [[ALFA, "Processar", ""], [BETA, "Processar", ""]]
    shared = Shared(rows=grid)
    factories = FakeFactories(runtime, shared)
    awake = FakeAwake()
    console = RunConsole(runtime.bus)
    console.attach()
    watch = SheetWatch(runtime.clock)
    events = FlowEvents(runtime.bus)
    service = ArchiveService(runtime, factories, awake, console, watch)
    return Bench(runtime, shared, factories, awake, console, watch, service, events)


def log_line(bus: EventBus, text: str, level: str = "INFO") -> Event:
    """Publica uma linha de log no barramento, como o EventBusHandler faz."""
    return bus.publish(
        "LOG_LINE", {"line": text, "level": level, "code": "", "area": "x", "msg": text}, "log"
    )

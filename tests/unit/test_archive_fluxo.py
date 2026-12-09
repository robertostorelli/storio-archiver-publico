"""Testes do fluxo de gravação em processo: configuração viva real, parada, contexto do log e fábricas."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from storio_archiver.archive import FlowDeps, run_backup_flow
from storio_archiver.archive.factories import build_flow_deps
from storio_archiver.config.store import ConfigStore
from storio_archiver.core.clock import FakeClock, SystemClock
from storio_archiver.core.paths import AppPaths
from storio_archiver.core.stop import StopToken
from storio_archiver.logs import codes
from storio_archiver.logs.levels import TRACE, register_levels
from storio_archiver.p5.client import P5Client
from storio_archiver.p5.states import SSHState
from storio_archiver.p5.tracker import P5Tracker
from storio_archiver.sheets.client import SheetClient

ALFA = "Y:\\PROJETOS\\260101_ALFA"
BETA = "Y:\\PROJETOS\\260102_BETA"
SENHA = "senha-p5-sintetica"
FLOW_LOGGERS = ("storio.archiver.flow", "storio.archiver.scheduler")
CONFIG = (
    "[P5]\nip = 203.0.113.9\nuser = operador\npassword = " + SENHA + "\n\n"
    "[GoogleSheets]\nID = ID-FALSO-PLANILHA-0123456789\nPage = Aba de teste\nprocessar_Logado = false\n\n"
    "[Scheduler]\nscheduler_enabled = {enabled}\nscheduler_start = {start}\nscheduler_end = {end}\n"
)


class Capture(logging.Handler):
    """Guarda os registros de log com o contexto que cada um levou."""

    def __init__(self) -> None:
        """Começa vazio e aceita todos os níveis."""
        super().__init__(level=1)
        self.items: list[dict[str, Any]] = []

    def emit(self, record: logging.LogRecord) -> None:
        """Guarda nível, mensagem, detalhe, código, campos e contexto."""
        if not record.name.startswith(FLOW_LOGGERS):
            return  # só o fluxo e o agendador (a configuração e o P5 têm os seus próprios testes)
        self.items.append(
            {
                "level": record.levelname,
                "msg": record.getMessage(),
                "dev": getattr(record, "dev", ""),
                "code": getattr(record, "code", ""),
                "fields": dict(getattr(record, "fields", {}) or {}),
                "context": dict(getattr(record, "context", {}) or {}),
                "origin": f"{Path(record.pathname).name}:{record.funcName}",
            }
        )

    def by_code(self, code: str) -> list[dict[str, Any]]:
        """Devolve os registros com o código dado."""
        return [item for item in self.items if item["code"] == code]


@pytest.fixture
def capture() -> Iterator[Capture]:
    """Liga a captura na árvore "storio.archiver" em TRACE durante o teste."""
    register_levels()
    root = logging.getLogger("storio.archiver")
    handler = Capture()
    before = root.level
    root.setLevel(TRACE)
    root.addHandler(handler)
    try:
        yield handler
    finally:
        root.removeHandler(handler)
        root.setLevel(before)


class Reader:
    """Planilha falsa em memória: as escritas mudam a grade, como a planilha de verdade."""

    def __init__(self, rows: list[list[str]]) -> None:
        """Guarda a grade (a mesma lista é vista por todos os leitores do teste)."""
        self.rows = rows
        self.writes: list[tuple[Any, ...]] = []

    def read_data(self) -> pd.DataFrame:
        """Devolve a grade como tabela."""
        return pd.DataFrame([list(row) for row in self.rows], columns=["Caminho", "Status", "Job ID"])

    def validate_data(self, df: pd.DataFrame) -> bool:
        """A grade falsa é sempre válida."""
        return True

    def get_status_of_row(self, row_number: int) -> str:
        """Devolve o status atual da linha."""
        return self.rows[row_number - 2][1]

    def update_status(self, folder_path: str, status: str, row_number: int) -> bool:
        """Grava o status na grade."""
        self.writes.append(("status", status, row_number))
        self.rows[row_number - 2][1] = status
        return True

    def update_job_id(self, job_id: str, row_number: int) -> bool:
        """Grava o Job ID na grade."""
        self.writes.append(("job", job_id, row_number))
        self.rows[row_number - 2][2] = job_id
        return True


class Writer:
    """Cliente P5 falso que sempre aprova; `during_job` roda no meio do monitoramento."""

    ssh_state = SSHState.DISCONNECTED
    last_job_id_inferred = False

    def __init__(self, during_job: Callable[[], None] | None = None) -> None:
        """Guarda o gancho do monitoramento."""
        self.during_job = during_job
        self.closed = 0
        self.jobs = 0

    def check_connection(self) -> bool:
        """Conexão sempre boa."""
        return True

    def convert_path(self, local_path: str) -> str:
        """Conversão fixa."""
        return "/Volumes/acervo/" + local_path.rsplit("\\", 1)[-1]

    def check_tape_space(self, plan_id: str, required_bytes: int) -> tuple[bool, str]:
        """Fita sempre aprovada."""
        return True, "ok"

    def archive_folder(self, plan_id: str, client_name: str, p5_path: str) -> tuple[bool, str]:
        """Devolve um Job ID por submissão."""
        self.jobs += 1
        return True, f"700{self.jobs}"

    def monitor_job(self, **kwargs: Any) -> tuple[bool, str]:
        """Roda o gancho (se houver) e conclui o job."""
        if self.during_job is not None:
            self.during_job()
        kwargs["progress_callback"]({"job_id": kwargs["job_id"], "pct": 100})
        return True, "Concluido"

    def close(self) -> None:
        """Conta o fechamento."""
        self.closed += 1


class HookClock(FakeClock):
    """Relógio falso que chama um gancho a cada espera (para mudar a configuração "durante" ela)."""

    def __init__(self, start: datetime, on_sleep: Callable[[int], None] | None = None) -> None:
        """Guarda o gancho, que recebe o número da espera."""
        super().__init__(start)
        self.on_sleep = on_sleep

    def sleep(self, seconds: float, stop: StopToken | None = None) -> bool:
        """Chama o gancho e segue como o relógio falso."""
        if self.on_sleep is not None:
            self.on_sleep(len(self.sleeps) + 1)
        return super().sleep(seconds, stop)


def make_store(root: Path, enabled: bool = True, start: str = "21:00", end: str = "06:00") -> ConfigStore:
    """Cria a configuração viva DE VERDADE sobre um config.ini sintético."""
    text = CONFIG.format(enabled=str(enabled).lower(), start=start, end=end)
    (root / "config.ini").write_bytes(text.encode("utf-8"))
    paths = AppPaths(
        root, root / "logs", root, root / "config.ini", root / "ingest.log", root / ".lock", False
    )
    return ConfigStore(paths, {})


class Bench:
    """Bancada do teste: configuração viva, relógio, parada, planilha falsa e os eventos recebidos."""

    def __init__(
        self, store: ConfigStore, clock: Any, rows: list[list[str]], writer: Writer | None = None
    ) -> None:
        """Monta o FlowDeps com fábricas que contam os leitores e clientes criados."""
        self.store = store
        self.rows = rows
        self.stop = StopToken()
        self.readers: list[Reader] = []
        self.writers: list[Writer] = []
        self.events: list[tuple[str, dict]] = []
        self.on_event: Callable[[str, dict], None] | None = None
        self.writer_template = writer
        self.deps = FlowDeps(
            store=store,
            clock=clock,
            stop=self.stop,
            reader_factory=self.new_reader,
            writer_factory=self.new_writer,
            local_info=lambda path, dry_run, callback: (True, 2048, 2, ""),
        )

    def new_reader(self, settings: Any) -> Reader:
        """Cria um leitor novo sobre a mesma grade."""
        self.readers.append(Reader(self.rows))
        return self.readers[-1]

    def new_writer(self, p5_config: dict[str, Any], dry_run: bool) -> Writer:
        """Cria um cliente P5 falso novo (com o gancho do modelo, se houver)."""
        hook = self.writer_template.during_job if self.writer_template is not None else None
        self.writers.append(Writer(hook))
        return self.writers[-1]

    def callback(self, event_type: str, data: dict) -> None:
        """Guarda o evento e chama o gancho do teste."""
        self.events.append((event_type, dict(data)))
        if self.on_event is not None:
            self.on_event(event_type, data)

    def run(self, dry_run: bool = False, **kwargs: Any) -> None:
        """Roda o fluxo com esta bancada."""
        run_backup_flow(dry_run, self.callback, deps=self.deps, **kwargs)

    def of(self, event_type: str) -> list[dict]:
        """Devolve os payloads dos eventos de um tipo."""
        return [data for kind, data in self.events if kind == event_type]


# ---------------------------------------------------------------- configuração viva (ConfigStore real)


def test_desligar_o_agendador_na_tela_libera_o_fluxo_em_5s(tmp_path: Path, capture: Capture) -> None:
    store = make_store(tmp_path)
    clock = HookClock(datetime(2026, 1, 5, 12, 0, 0))
    clock.on_sleep = lambda n: store.set_scheduler(False) if n == 3 else None
    bench = Bench(store, clock, [[ALFA, "Processar", ""]])
    bench.run()
    assert clock.sleeps == [5, 5, 5]
    assert len(bench.of("WAITING_SCHEDULE")) == 3
    assert bench.of("FINISHED") == [{"success_count": 1, "error_count": 0, "status": "success"}]
    seen = capture.by_code("FLOW-CONFIG-SEEN")
    assert [item["dev"] for item in seen] == ["scheduler_enabled: True -> False"]
    assert capture.by_code("SCHED-DISABLED")[0]["dev"] == "batidas=3, aviso_de_espera_registrado=True"
    assert "scheduler_enabled = false" in (tmp_path / "config.ini").read_text(encoding="utf-8")


def test_mudar_o_horario_na_tela_muda_a_janela_em_andamento(tmp_path: Path, capture: Capture) -> None:
    store = make_store(tmp_path)
    clock = HookClock(datetime(2026, 1, 5, 12, 0, 0))
    clock.on_sleep = lambda n: store.set_scheduler(True, "12:00", "13:00") if n == 2 else None
    bench = Bench(store, clock, [[ALFA, "Processar", ""]])
    bench.on_event = lambda kind, data: (
        bench.stop.request("fim do teste") if kind == "ITEM_COMPLETE" else None
    )
    bench.run()
    assert clock.sleeps == [5, 5, 300]  # duas batidas fora da janela; a parada vale na espera de 5 minutos
    waiting = bench.of("WAITING_SCHEDULE")
    assert [(data["start"], data["end"]) for data in waiting] == [("21:00", "06:00")] * 2 + [
        ("12:00", "13:00")
    ]
    assert waiting[-1]["cycle_complete"] is True
    assert bench.of("FINISHED") == [{"success_count": 1, "error_count": 0, "status": "stopped"}]
    resumed = capture.by_code("SCHED-RESUME")
    assert [item["dev"] for item in resumed] == [
        "Horário atual (12:00:10) - Janela configurada: 12:00 às 13:00"
    ]
    changes = capture.by_code("FLOW-CONFIG-SEEN")[0]["dev"]
    assert changes == "scheduler_start: '21:00' -> '12:00'; scheduler_end: '06:00' -> '13:00'"


def test_processar_logado_na_tela_vale_para_o_item_seguinte(tmp_path: Path) -> None:
    store = make_store(tmp_path, enabled=False)
    store.set_processar_logado(True)
    bench = Bench(store, FakeClock(), [[ALFA, "Logado", ""], [BETA, "Logado", ""]])
    bench.on_event = lambda kind, data: store.set_processar_logado(False) if kind == "ITEM_COMPLETE" else None
    bench.run()
    assert [data["status"] for data in bench.of("ITEM_COMPLETE")] == ["Concluido", "Logado"]
    assert bench.of("FINISHED") == [{"success_count": 1, "error_count": 0, "status": "success"}]
    assert bench.rows == [[ALFA, "Concluido", "7001"], [BETA, "Logado", ""]]


def test_caminho_do_config_vai_para_o_log_mesmo_sem_o_campo(tmp_path: Path, capture: Capture) -> None:
    store = make_store(tmp_path, enabled=False)
    Bench(store, FakeClock(), []).run()
    loaded = capture.by_code("FLOW-LOAD-CONFIG")[0]
    assert loaded["dev"].startswith(f"config_path='{tmp_path / 'config.ini'}', use_ssh=False")
    bench = Bench(store, FakeClock(), [])
    bench.deps.config_path = "C:\\Storio\\config.ini"
    bench.run()
    assert capture.by_code("FLOW-LOAD-CONFIG")[1]["dev"].startswith("config_path='C:\\Storio\\config.ini'")


# ---------------------------------------------------------------- parada com relógio e threads de verdade


def outside_window() -> tuple[str, str]:
    """Devolve uma janela de uma hora que começa daqui a duas horas (a hora atual fica sempre fora)."""
    now = datetime.now()
    return (now + timedelta(hours=2)).strftime("%H:%M"), (now + timedelta(hours=3)).strftime("%H:%M")


def test_parada_interrompe_a_espera_real_do_agendador(tmp_path: Path) -> None:
    start, end = outside_window()
    bench = Bench(make_store(tmp_path, True, start, end), SystemClock(), [[ALFA, "Processar", ""]])
    waiting = threading.Event()
    bench.on_event = lambda kind, data: waiting.set() if kind == "WAITING_SCHEDULE" else None
    thread = threading.Thread(target=bench.run, daemon=True)
    thread.start()
    assert waiting.wait(10), "o fluxo não chegou à espera do agendador"
    bench.stop.request("botão Parar")
    thread.join(5)
    assert not thread.is_alive(), "a espera de 5 s não foi interrompida pelo pedido de parada"
    assert bench.of("FINISHED") == [{"success_count": 0, "error_count": 0, "status": "stopped"}]
    assert bench.readers == [] and bench.writers == []


def test_parada_pedida_durante_o_job_espera_o_item_terminar(tmp_path: Path) -> None:
    bench = Bench(
        make_store(tmp_path, enabled=False), SystemClock(), [[ALFA, "Processar", ""], [BETA, "Processar", ""]]
    )
    bench.writer_template = Writer(lambda: bench.stop.request("botão Parar"))
    thread = threading.Thread(target=bench.run, daemon=True)
    thread.start()
    thread.join(10)
    assert not thread.is_alive()
    assert bench.readers[0].writes == [
        ("status", "Processando", 2),
        ("job", "7001", 2),
        ("status", "Concluido", 2),
    ]
    assert bench.of("FINISHED") == [{"success_count": 1, "error_count": 0, "status": "stopped"}]
    assert bench.rows[1] == [BETA, "Processar", ""]  # o segundo item nem começou
    assert [writer.closed for writer in bench.writers] == [1]


def test_sem_pedido_de_parada_o_sinal_nao_muda(tmp_path: Path) -> None:
    bench = Bench(make_store(tmp_path, enabled=False), FakeClock(), [[ALFA, "Processar", ""]])
    bench.run()
    assert bench.stop.requested is False and bench.stop.reason == ""
    assert bench.of("FINISHED")[0]["status"] == "success"


# ---------------------------------------------------------------- log verboso


def test_contexto_do_log_run_id_ciclo_item_e_job(tmp_path: Path, capture: Capture) -> None:
    store = make_store(tmp_path, True, "00:00", "23:59")
    bench = Bench(
        store, FakeClock(datetime(2026, 1, 5, 12, 0, 0)), [[ALFA, "Processar", ""], [BETA, "Processar", ""]]
    )
    bench.on_event = lambda kind, data: bench.stop.request("fim") if kind == "WAITING_SCHEDULE" else None
    bench.run()
    assert bench.of("FINISHED")[0] == {"success_count": 2, "error_count": 0, "status": "stopped"}
    run_ids = {item["context"].get("run_id") for item in capture.items}
    assert len(run_ids) == 1 and None not in run_ids
    assert len(next(iter(run_ids))) == 12
    in_cycle = [
        item for item in capture.items if item["code"] not in ("FLOW-RUN", "FLOW-START", "FLOW-CYCLE")
    ]
    assert {item["context"].get("cycle") for item in in_cycle} == {1}
    summaries = capture.by_code("FLOW-ITEM-SUMMARY")
    assert [(s["context"]["item"], s["context"]["row"], s["context"]["path"]) for s in summaries] == [
        (1, 2, ALFA),
        (2, 3, BETA),
    ]
    final = capture.by_code("FLOW-FINAL-STATUS")
    assert [item["context"]["job_id"] for item in final] == ["7001", "7002"]
    assert "item" not in capture.by_code("FLOW-CYCLE-SUMMARY")[0]["context"]
    assert "job_id" not in capture.by_code("FLOW-ITEM-START")[1]["context"]


def test_execucoes_diferentes_tem_run_id_diferente(tmp_path: Path, capture: Capture) -> None:
    store = make_store(tmp_path, enabled=False)
    Bench(store, FakeClock(), []).run()
    Bench(store, FakeClock(), []).run()
    starts = [item["context"]["run_id"] for item in capture.by_code("FLOW-START")]
    assert len(starts) == 2 and starts[0] != starts[1]


def test_etapas_chamadas_e_resumos_registrados(tmp_path: Path, capture: Capture) -> None:
    bench = Bench(make_store(tmp_path, enabled=False), FakeClock(), [[ALFA, "Processar", ""]])
    bench.run()
    steps = capture.by_code("FLOW-STEP")
    assert [(item["fields"]["step"], item["fields"]["phase"]) for item in steps] == [
        ("local_scan", "start"),
        ("local_scan", "end"),
        ("monitor", "start"),
        ("monitor", "end"),
    ]
    assert all("duration_ms" in item["fields"] for item in steps if item["fields"]["phase"] == "end")
    calls = [item["fields"]["call"] for item in capture.by_code("FLOW-CALL-RESULT")]
    assert calls == [
        "fábrica do leitor da planilha",
        "fábrica do cliente P5",
        "p5.check_connection",
        "planilha.read_data",
        "planilha.validate_data",
        "planilha.get_status_of_row",
        "planilha.update_status",
        "p5.convert_path",
        "p5.check_tape_space",
        "p5.archive_folder",
        "planilha.update_job_id",
        "planilha.update_status",
    ]
    ends = [item for item in capture.by_code("FLOW-CALL") if item["fields"]["phase"] == "end"]
    assert len(ends) == len(calls) and all("duration_ms" in item["fields"] for item in ends)
    assert (
        capture.by_code("FLOW-ITEM-SUMMARY")[0]["dev"]
        == "index=1, row=2, status='Concluido', contagem=success"
    )
    assert capture.by_code("FLOW-CYCLE-SUMMARY")[0]["dev"] == "sucesso=1, erro=0, pulados=0, total=1"
    assert capture.by_code("FLOW-FILTER")[0]["dev"].endswith(
        "alvos=['processar', 'autologagem'], indices=[0]"
    )
    assert capture.by_code("FLOW-LIVE-STATUS")[0]["dev"] == (
        "row=2, status_vivo='Processar', alvos=['processar', 'autologagem']"
    )
    states = [item["dev"] for item in capture.by_code("FLOW-STATE")]
    assert states == [
        "iniciando -> conectando",
        "conectando -> lendo_planilha",
        "lendo_planilha -> processando",
        "processando -> finalizado",
    ]
    traced = [item["fields"]["event"] for item in capture.by_code("FLOW-EVENT")]
    assert traced == [kind for kind, _data in bench.events if kind != "LOG"]
    for name in ("FLOW-RUN", "FLOW-CYCLE", "FLOW-ITEM"):
        assert [item["fields"]["phase"] for item in capture.by_code(name)] == ["start", "end"]


def test_origem_registrada_e_a_funcao_que_pediu_o_log(tmp_path: Path, capture: Capture) -> None:
    clock = HookClock(datetime(2026, 1, 5, 12, 0, 0))
    bench = Bench(make_store(tmp_path), clock, [[ALFA, "Processar", ""]])
    clock.on_sleep = lambda n: store_off(bench) if n == 1 else None
    bench.run()
    origins = {item["code"]: item["origin"] for item in capture.items}
    assert origins["FLOW-START"] == "flow.py:_run_cycles"
    assert origins["SCHED-WAITING"] == "schedule.py:_log_waiting"
    assert origins["SCHED-TICK"] == "schedule.py:wait_for_window"
    assert origins["FLOW-ITEM-START"] == "item.py:process_item"
    assert origins["FLOW-STEP"] == "item.py:_monitor_and_finish"
    assert origins["FLOW-STATE"] == "context.py:set_state"
    assert origins["FLOW-CYCLE-DONE"] == "cycle.py:_finish_cycle"


def store_off(bench: Bench) -> None:
    """Desliga o agendador na configuração viva da bancada."""
    bench.store.set_scheduler(False)


def test_batida_do_agendador_em_trace(tmp_path: Path, capture: Capture) -> None:
    clock = HookClock(datetime(2026, 1, 5, 12, 0, 0))
    bench = Bench(make_store(tmp_path), clock, [])
    clock.on_sleep = lambda n: bench.stop.request("fim") if n == 3 else None
    bench.run()
    ticks = capture.by_code("SCHED-TICK")
    assert [(item["level"], item["fields"]["tick"]) for item in ticks] == [
        ("TRACE", 1),
        ("TRACE", 2),
        ("TRACE", 3),
    ]
    assert len(capture.by_code("SCHED-WAITING")) == 1


def test_todo_codigo_registrado_esta_no_catalogo_e_sem_senha(tmp_path: Path, capture: Capture) -> None:
    bench = Bench(
        make_store(tmp_path, enabled=False), FakeClock(), [[ALFA, "Processar", ""], ["", "Processar", ""]]
    )
    bench.run()
    used = {item["code"] for item in capture.items}
    assert "" not in used and all(codes.is_known(code) for code in used)
    text = repr(capture.items) + repr(bench.events)
    assert SENHA not in text


# ---------------------------------------------------------------- o log novo nunca derruba o fluxo


class OddTable:
    """Retorno de read_data que parece tabela (colunas e forma) mas não tem tamanho."""

    columns = ("Caminho", "Status")
    shape = (0, 2)


class OddReader(Reader):
    """Planilha falsa que devolve a tabela estranha e a reprova na validação, como o leitor real faria."""

    def read_data(self) -> Any:
        """Devolve o objeto sem tamanho."""
        return OddTable()

    def validate_data(self, df: Any) -> bool:
        """Reprova a tabela estranha."""
        return False


class OddWriter(Writer):
    """Cliente P5 falso cujo monitor entrega um progresso que não é dicionário."""

    def monitor_job(self, **kwargs: Any) -> tuple[bool, str]:
        """Entrega None como progresso e conclui o job."""
        kwargs["progress_callback"](None)
        return True, "Concluido"


def test_retorno_estranho_da_planilha_nao_derruba_o_fluxo_pelo_log(tmp_path: Path, capture: Capture) -> None:
    bench = Bench(make_store(tmp_path, enabled=False), FakeClock(), [])
    bench.deps.reader_factory = lambda settings: OddReader([])
    bench.run()
    # Como no legado: a planilha reprovada encerra com critical_error (o resumo do retorno é só log).
    assert bench.of("FINISHED") == [{"success_count": 0, "error_count": 0, "status": "critical_error"}]
    assert [writer.closed for writer in bench.writers] == [1]
    results = [item["dev"] for item in capture.by_code("FLOW-CALL-RESULT")]
    assert any(dev.startswith("resultado=<") and "OddTable" in dev for dev in results)


def test_progresso_que_nao_e_dicionario_passa_adiante_mesmo_com_trace_ligado(
    tmp_path: Path, capture: Capture
) -> None:
    bench = Bench(make_store(tmp_path, enabled=False), FakeClock(), [[ALFA, "Processar", ""]])
    bench.deps.writer_factory = lambda p5_config, dry_run: (
        bench.writers.append(OddWriter()) or bench.writers[-1]
    )
    events: list[tuple[str, Any]] = []
    run_backup_flow(False, lambda kind, data: events.append((kind, data)), deps=bench.deps)
    # O legado repassa o que o monitor entregar (prog_cb, main.py:355-356); o TRACE não pode impedir.
    assert ("JOB_PROGRESS", None) in events
    assert [data for kind, data in events if kind == "FINISHED"] == [
        {"success_count": 1, "error_count": 0, "status": "success"}
    ]
    traced = [
        item["dev"] for item in capture.by_code("FLOW-EVENT") if item["fields"]["event"] == "JOB_PROGRESS"
    ]
    assert traced == ["type=JOB_PROGRESS, keys=NoneType"]
    assert [writer.closed for writer in bench.writers] == [1]


class SameDictWriter(Writer):
    """Cliente P5 falso que entrega sempre o MESMO dicionário de progresso e o guarda."""

    def __init__(self) -> None:
        """Cria o dicionário que será entregue."""
        super().__init__()
        self.progress = {"job_id": "7001", "pct": 40}

    def monitor_job(self, **kwargs: Any) -> tuple[bool, str]:
        """Entrega o dicionário guardado e conclui o job."""
        kwargs["progress_callback"](self.progress)
        return True, "Concluido"


def test_progresso_do_job_chega_ao_callback_sem_copia(tmp_path: Path) -> None:
    bench = Bench(make_store(tmp_path, enabled=False), FakeClock(), [[ALFA, "Processar", ""]])
    bench.deps.writer_factory = lambda p5_config, dry_run: (
        bench.writers.append(SameDictWriter()) or bench.writers[-1]
    )
    received: list[Any] = []
    run_backup_flow(
        False, lambda kind, data: received.append(data) if kind == "JOB_PROGRESS" else None, deps=bench.deps
    )
    # Como no legado (prog_cb, main.py:355-356): o callback recebe o próprio objeto do monitor, não uma cópia.
    assert len(received) == 1 and received[0] is bench.writers[0].progress


# ---------------------------------------------------------------- fábricas reais


def test_fabricas_reais_ligam_planilha_p5_e_leitura_local(tmp_path: Path) -> None:
    store = make_store(tmp_path, enabled=False)
    clock, tracker, env = FakeClock(), P5Tracker(), {"NSDCHAT_PATH": ""}
    deps = build_flow_deps(
        store, clock, StopToken(), tracker, env, tmp_path / "config.ini", allow_interactive=False
    )
    reader = deps.reader_factory(store.current())
    assert isinstance(reader, SheetClient)
    assert (reader.spreadsheet_id, reader.page_name) == ("ID-FALSO-PLANILHA-0123456789", "Aba de teste")
    assert reader.credentials_path == store.current().google_creds_path
    assert reader.deps.env is env and reader.deps.clock is clock and reader.deps.allow_interactive is False
    first = deps.writer_factory(store.current().p5_config(), True)
    second = deps.writer_factory(store.current().p5_config(), True)
    assert isinstance(first, P5Client) and first is not second and first.dry_run is True
    assert (
        first.deps.tracker is tracker and second.deps.tracker is tracker
    )  # o MESMO rastreador do Monitor P5
    assert first.deps.clock is clock and first.deps.env is env
    assert first.config["password"] == SENHA
    folder = tmp_path / "pasta"
    folder.mkdir()
    (folder / "a.bin").write_bytes(b"12345")
    assert deps.local_info(str(folder), False, None) == (True, 5, 1, "")
    assert deps.config_path == tmp_path / "config.ini"


def test_fluxo_completo_em_simulacao_com_o_cliente_p5_real(tmp_path: Path, capture: Capture) -> None:
    store = make_store(tmp_path, enabled=False)
    clock, tracker = FakeClock(), P5Tracker()
    real = build_flow_deps(store, clock, StopToken(), tracker, {}, allow_interactive=False)
    bench = Bench(store, clock, [[ALFA, "Processar", ""]])
    bench.deps.writer_factory = real.writer_factory
    bench.deps.local_info = real.local_info
    bench.run(dry_run=True)
    assert bench.of("FINISHED") == [{"success_count": 1, "error_count": 0, "status": "success"}]
    assert bench.of("SCANNING") == [{"files": 1500, "size": 250 * 1024**3}]
    assert [data["pct"] for data in bench.of("JOB_PROGRESS")] == list(range(0, 101, 10))
    assert clock.sleeps == [0.5] * 11
    assert bench.readers[0].writes == []  # simulação sem escrita não toca a planilha
    # O rastreador compartilhado (o mesmo que o Monitor P5 lê) viu a última ação do fluxo.
    assert tracker.get_snapshot()["current_action"] == "Validando fita e espaço em disco no Plano 10002"

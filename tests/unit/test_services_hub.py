"""Testes do que a web recebe: retrato único, avisos, encerramento e a montagem dos serviços."""

from __future__ import annotations

import importlib
import json
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from services_support import (
    ALFA,
    BETA,
    Bench,
    FakeFactories,
    LogCapture,
    Shared,
    capturing_logs,
    log_line,
    make_bench,
)

from storio_archiver.core.clock import SystemClock
from storio_archiver.core.stop import StopToken
from storio_archiver.services import archive_service
from storio_archiver.services.archive_service import ArchiveService
from storio_archiver.services.hub import PARTS, Services, default_part

OTHER_AREAS = (
    "storio_archiver.core.awake",
    "storio_archiver.services.log_service",
    "storio_archiver.services.monitor_service",
    "storio_archiver.services.scan_service",
    "storio_archiver.services.settings_service",
)


@pytest.fixture
def logs() -> Iterator[LogCapture]:
    """Captura os registros de log do app durante o teste."""
    with capturing_logs() as capture:
        yield capture


class Part:
    """Dublê de um serviço de outra área: retrato fixo e registro das chamadas."""

    def __init__(self, portrait: dict[str, Any] | None = None, error: Exception | None = None) -> None:
        """Guarda o retrato que devolve (ou o erro que levanta)."""
        self.portrait = portrait if portrait is not None else {}
        self.error = error
        self.calls: list[tuple[Any, ...]] = []

    def snapshot(self) -> dict[str, Any]:
        """Devolve o retrato (ou levanta o erro do teste)."""
        self.calls.append(("snapshot",))
        if self.error is not None:
            raise self.error
        return dict(self.portrait)

    def connection(self) -> dict[str, Any]:
        """O retrato da conexão, no dublê do monitor."""
        return self.snapshot()

    def join(self, timeout: float | None = None) -> bool:
        """Anota a espera pedida."""
        self.calls.append(("join", timeout))
        return True

    def detach(self) -> None:
        """Anota a soltura (ou levanta o erro do teste)."""
        self.calls.append(("detach",))
        if self.error is not None:
            raise self.error


def make_services(bench: Bench, **parts: Any) -> Services:
    """Monta o Services com o ArchiveService real da bancada e dublês das outras áreas."""
    settings = parts.get("settings", Part({"config_exists": True, "debug": False}))
    services = Services(
        runtime=bench.runtime,
        archive=bench.service,
        scan=parts.get("scan", Part({"phase": "idle", "busy": False})),
        settings=settings,
        monitor=parts.get("monitor", Part({"mode": "local", "text": "Inativa (Local / AWSock)"})),
        logs=parts.get("logs", Part()),
        watch=bench.watch,
        quit=StopToken(),
    )
    bench.watch.set_listener(services.publish_warnings)
    bench.runtime.services = services
    return services


# ------------------------------------------------------------------------------------ retrato único


def test_retrato_unico_junta_as_partes(tmp_path: Path) -> None:
    bench = make_bench(tmp_path)
    services = make_services(bench)
    portrait = services.snapshot()
    assert list(portrait) == [
        "flow",
        "scan",
        "settings",
        "connection",
        "schedule",
        "warnings",
        "listeners",
        "degraded",
    ]
    assert portrait["degraded"] == []
    assert portrait["flow"] == bench.service.snapshot() and portrait["flow"]["phase"] == "idle"
    assert portrait["scan"] == {"phase": "idle", "busy": False}
    assert portrait["settings"] == {"config_exists": True, "debug": False}
    assert portrait["connection"] == {"mode": "local", "text": "Inativa (Local / AWSock)"}
    assert portrait["warnings"] == {"pend01": True, "pend02": False, "pend03": None, "config_missing": False}
    assert portrait["listeners"] == []
    assert json.loads(json.dumps(portrait)) == portrait
    assert services.warnings() == portrait["warnings"]


def test_escutas_informadas_aparecem_no_retrato(tmp_path: Path) -> None:
    services = make_services(make_bench(tmp_path))
    listeners = [
        {"scheme": "http", "host": "127.0.0.1", "port": 8765, "lan": False},
        {"scheme": "https", "host": "0.0.0.0", "port": 8766, "lan": True},
    ]
    services.set_listeners(listeners)
    listeners[0]["port"] = 1  # o serviço guardou cópia
    portrait = services.snapshot()
    assert [item["port"] for item in portrait["listeners"]] == [8765, 8766]
    portrait["listeners"][1]["port"] = 2  # e devolve cópia
    assert services.snapshot()["listeners"][1] == {
        "scheme": "https",
        "host": "0.0.0.0",
        "port": 8766,
        "lan": True,
    }


def test_avisos_de_pendencia(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def script(dry_run: bool, emit: Any, *args: Any, deps: Any) -> None:
        emit("START", {"total_items": 1})
        emit("START_ITEM", {"index": 1, "path": ALFA})
        emit("JOB_SUBMITTED", {"job_id": "77", "job_id_inferred": True})
        emit("FINISHED", {"success_count": 1, "error_count": 0, "status": "success"})

    monkeypatch.setattr(archive_service, "run_backup_flow", script)
    bench = make_bench(tmp_path)
    settings = Part({"config_exists": False})
    services = make_services(bench, settings=settings)
    assert services.warnings() == {"pend01": True, "pend02": False, "pend03": None, "config_missing": True}
    settings.portrait["config_exists"] = True
    assert bench.service.start("dryrun") == "started"
    bench.finish()
    bench.watch.note(True, "fluxo")
    assert services.warnings() == {"pend01": True, "pend02": True, "pend03": True, "config_missing": False}
    assert services.snapshot()["flow"]["inferred_text"] == "Item 1: 260101_ALFA (job 77)"
    bench.watch.note(False, "varredura")
    assert services.warnings()["pend03"] is False


def test_mudanca_na_planilha_publica_os_avisos(tmp_path: Path) -> None:
    bench = make_bench(tmp_path)
    services = make_services(bench)
    bench.watch.note(True, "varredura")
    bench.watch.note(True, "fluxo")  # sem mudança: nada publicado
    published = bench.events.of("WARNINGS")
    assert published == [
        {"warnings": {"pend01": True, "pend02": False, "pend03": True, "config_missing": False}}
    ]
    assert [e.topic for e in bench.events.events if e.type == "WARNINGS"] == ["state"]
    bench.watch.note(False, "fluxo")
    assert [data["warnings"]["pend03"] for data in bench.events.of("WARNINGS")] == [True, False]
    services.publish_warnings()  # chamada direta também publica
    assert len(bench.events.of("WARNINGS")) == 3


def test_fluxo_em_somente_leitura_publica_o_aviso_sozinho(tmp_path: Path) -> None:
    bench = make_bench(tmp_path, rows=[[ALFA, "Processar", ""]])
    make_services(bench)
    bench.shared.read_only = True
    assert bench.service.start("dryrun") == "started"
    bench.finish()
    assert [data["warnings"]["pend03"] for data in bench.events.of("WARNINGS")] == [True]
    names = [e.data.get("event", e.type) for e in bench.events.events if e.type in ("FLOW", "WARNINGS")]
    assert names.index("WARNINGS") < names.index("START_ITEM"), "o aviso sai antes do primeiro item"


@pytest.mark.parametrize("broken", ["scan", "settings", "monitor"])
def test_parte_que_falha_vira_padrao_com_aviso(tmp_path: Path, logs: LogCapture, broken: str) -> None:
    bench = make_bench(tmp_path)
    services = make_services(bench, **{broken: Part(error=RuntimeError("parte quebrada"))})
    portrait = services.snapshot()
    key = "connection" if broken == "monitor" else broken
    assert portrait[key] == default_part(key, bench.runtime) and portrait["flow"]["phase"] == "idle"
    assert portrait["degraded"] == [key]
    failed = logs.by_code("SVC-SNAPSHOT-FAIL")
    assert len(failed) == 1 and failed[0]["level"] == "ERROR" and f"parte={key}" in failed[0]["dev"]
    assert portrait["warnings"]["config_missing"] is False, "sem o retrato, vale a configuração viva"


def test_parte_que_falha_depois_de_ler_mantem_a_ultima_leitura(tmp_path: Path, logs: LogCapture) -> None:
    bench = make_bench(tmp_path)
    scan = Part({"phase": "done", "busy": False, "total": 3})
    services = make_services(bench, scan=scan)
    assert services.snapshot()["scan"]["total"] == 3
    scan.error = RuntimeError("quebrou depois")
    portrait = services.snapshot()
    assert portrait["scan"] == {"phase": "done", "busy": False, "total": 3}
    assert portrait["degraded"] == ["scan"]
    portrait["scan"]["total"] = 99  # a última leitura boa é guardada em cópia
    assert services.snapshot()["scan"]["total"] == 3
    scan.error = None
    assert services.snapshot()["degraded"] == []


def test_retrato_nunca_levanta_nem_com_tudo_quebrado(tmp_path: Path, logs: LogCapture) -> None:
    bench = make_bench(tmp_path, config=False)
    error = ValueError("quebrou")
    services = make_services(
        bench, scan=Part(error=error), settings=Part(error=error), monitor=Part(error=error)
    )
    bench.service.snapshot = lambda: 1 / 0  # type: ignore[method-assign]
    portrait = services.snapshot()
    for name in PARTS:
        assert portrait[name] == default_part(name, bench.runtime)
    assert portrait["degraded"] == ["flow", "scan", "settings", "connection"]
    assert portrait["warnings"] == {"pend01": True, "pend02": False, "pend03": None, "config_missing": True}
    assert {item["dev"].split(",")[0] for item in logs.by_code("SVC-SNAPSHOT-FAIL")} == {
        "parte=flow",
        "parte=scan",
        "parte=settings",
        "parte=connection",
    }
    services.snapshot = lambda: {"flow": "não é dict"}  # type: ignore[method-assign]
    services.publish_warnings()


def test_padrao_de_configuracoes_sem_configuracao_legivel(tmp_path: Path) -> None:
    bench = make_bench(tmp_path)
    bench.runtime.store.current = lambda: 1 / 0  # type: ignore[method-assign]
    data = default_part("settings", bench.runtime)
    assert data["ui_scale"] == 100 and data["config_exists"] is False and data["log_revert"] == {}


def test_retrato_que_nao_e_dicionario_vira_padrao(tmp_path: Path) -> None:
    bench = make_bench(tmp_path)
    scan = Part()
    scan.snapshot = lambda: ["lista"]  # type: ignore[method-assign]
    portrait = make_services(bench, scan=scan).snapshot()
    assert portrait["scan"] == default_part("scan", bench.runtime) and portrait["degraded"] == ["scan"]


def test_publicar_avisos_nunca_levanta(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bench = make_bench(tmp_path)
    services = make_services(bench)

    def broken_publish(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("barramento fora do ar")

    monkeypatch.setattr(bench.runtime.bus, "publish", broken_publish)
    services.publish_warnings()
    bench.watch.note(True, "fluxo")
    assert bench.watch.read_only() is True


@pytest.mark.parametrize(
    ("mode", "is_local", "expected"),
    [
        ("window", True, True),
        ("window", False, False),
        ("server", True, False),
        ("server", False, False),
        ("cli", True, False),
    ],
)
def test_oauth_so_pelo_papel_local_no_modo_janela(
    tmp_path: Path, mode: str, is_local: bool, expected: bool
) -> None:
    services = make_services(make_bench(tmp_path, mode=mode))
    assert services.interactive(is_local) is expected


# ------------------------------------------------------------------------------------ encerramento


def test_encerrar_sem_fluxo_solta_as_assinaturas_e_pode_repetir(tmp_path: Path, logs: LogCapture) -> None:
    bench = make_bench(tmp_path)
    settings, scan = Part({"config_exists": True}), Part()
    services = make_services(bench, settings=settings, scan=scan)
    log_line(bench.runtime.bus, "antes")
    services.shutdown()
    services.shutdown()
    assert settings.calls.count(("detach",)) == 1
    assert [call[0] for call in scan.calls] == ["join"] and 0 <= scan.calls[0][1] <= 5.0
    log_line(bench.runtime.bus, "depois de encerrar")
    assert [line["line"] for line in bench.service.console_lines()] == ["antes"], (
        "o console soltou o barramento"
    )
    assert logs.by_code("APP-CLOSE-WITH-FLOW") == [] and bench.runtime.stop.requested is False
    assert bench.events.names() == []


def test_encerrar_com_fluxo_pede_a_parada_e_espera_a_thread(tmp_path: Path, logs: LogCapture) -> None:
    bench = make_bench(tmp_path, rows=[], clock=SystemClock(), enabled=True, start="00:00", end="00:00")
    services = make_services(bench)
    assert bench.service.start("live") == "started"
    bench.events.wait(lambda name, flow: name == "WAITING_SCHEDULE")
    services.shutdown(timeout=10)
    assert bench.service.is_running() is False, "o encerramento esperou a thread do fluxo"
    assert bench.service.snapshot()["result"]["status"] == "stopped"
    assert bench.runtime.stop.reason == "pedido pela tela (encerramento)"
    warned = logs.by_code("APP-CLOSE-WITH-FLOW")
    assert (
        len(warned) == 1 and warned[0]["level"] == "WARNING" and "item_em_andamento=False" in warned[0]["dev"]
    )
    services.shutdown()
    assert len(logs.by_code("APP-CLOSE-WITH-FLOW")) == 1


def test_encerrar_no_meio_de_um_item_nao_espera_o_item(tmp_path: Path, logs: LogCapture) -> None:
    bench = make_bench(tmp_path, rows=[[ALFA, "Processar", ""], [BETA, "Processar", ""]])
    in_job, leave = threading.Event(), threading.Event()

    def long_job() -> None:
        in_job.set()
        leave.wait(20)

    bench.shared.during_job = long_job
    bench.shared.fake_writer = True
    services = make_services(bench)
    assert bench.service.start("live") == "started"
    assert in_job.wait(10)
    began = time.monotonic()
    try:
        services.shutdown(timeout=5.0)
        elapsed = time.monotonic() - began
        assert elapsed < 2.0, f"o encerramento esperou o item ({elapsed:.1f} s)"
        assert bench.service.is_running() is True and bench.service.is_recording() is True
        assert bench.service.snapshot()["stop_text"] == "Vai parar depois deste item."
        assert "item_em_andamento=True" in logs.by_code("APP-CLOSE-WITH-FLOW")[0]["dev"]
    finally:
        leave.set()
    final = bench.finish()
    assert final["result"]["status"] == "stopped" and bench.shared.rows[0][1] == "Concluido"


def test_encerrar_respeita_o_prazo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    leave = threading.Event()
    monkeypatch.setattr(archive_service, "run_backup_flow", lambda *args, **kwargs: leave.wait(20))
    bench = make_bench(tmp_path)
    services = make_services(bench)
    assert bench.service.start("dryrun") == "started"
    began = time.monotonic()
    try:
        with capturing_logs():
            services.shutdown(timeout=0.2)
        assert 0.15 <= time.monotonic() - began < 2.0
        assert bench.service.is_running() is True
    finally:
        leave.set()
    bench.finish()


def test_encerrar_engole_erro_das_partes(tmp_path: Path) -> None:
    bench = make_bench(tmp_path)
    broken = Part(error=RuntimeError("não soltou"))
    scan = Part()
    scan.join = lambda timeout=None: 1 / 0  # type: ignore[method-assign]
    services = make_services(bench, settings=broken, scan=scan)
    services.shutdown()
    log_line(bench.runtime.bus, "depois")
    assert bench.service.console_lines() == [], "mesmo com as outras partes quebradas, o console é solto"


# ---------------------------------------------------------------------------------------- montagem


def test_services_guarda_o_que_o_contrato_diz(tmp_path: Path) -> None:
    bench = make_bench(tmp_path)
    services = make_services(bench)
    assert isinstance(services.archive, ArchiveService) and services.watch is bench.watch
    assert isinstance(services.quit, StopToken) and services.quit is not bench.runtime.stop
    assert services.quit.requested is False and services.listeners == []
    services.quit.request("encerrar pela tela")
    assert bench.runtime.stop.requested is False, "o pedido de encerramento não é a parada do fluxo"
    assert bench.runtime.services is services


def test_montagem_dos_servicos(tmp_path: Path) -> None:
    for name in OTHER_AREAS:  # as outras áreas entregam estes módulos; sem eles a montagem real não roda
        try:
            importlib.import_module(name)
        except ImportError:
            pytest.skip(f"a montagem real depende de {name} (fecha na integração)")
    from storio_archiver.app.bootstrap import build_runtime, shutdown_runtime
    from storio_archiver.app.wiring import build_services

    runtime = build_runtime("server", str(tmp_path), env={"HOME": str(tmp_path)})
    try:
        assert runtime.services is None
        factories = FakeFactories(runtime, Shared(rows=[]))  # type: ignore[arg-type]
        services = build_services(runtime, factories=factories)
        try:
            assert runtime.services is services and isinstance(services, Services)
            assert isinstance(services.archive, ArchiveService)
            assert services.archive._factories is factories, "uma única fábrica para a execução"
            assert services.scan._factories is factories and services.scan._watch is services.watch
            assert services.archive._watch is services.watch
            portrait = services.snapshot()
            assert set(portrait) == {
                "flow",
                "scan",
                "settings",
                "connection",
                "schedule",
                "warnings",
                "listeners",
                "degraded",
            }
            assert portrait["flow"]["phase"] == "idle" and portrait["warnings"]["config_missing"] is True
            assert (
                services.archive.start("live") == "no_config" and services.archive.auto_start() == "no_config"
            )
            cursor = runtime.bus.cursor()
            services.watch.note(True, "varredura")
            kinds = [event.type for event in runtime.bus.since(cursor, ["state"])[0]]
            assert "WARNINGS" in kinds, "o SheetWatch está ligado a publish_warnings"
            runtime.logging.flush()
            assert services.archive.console_lines(), "o console está ligado ao barramento desde a montagem"
            assert services.interactive(True) is False, "no --server ninguém dispara o OAuth"
        finally:
            services.shutdown()
            services.shutdown()
    finally:
        shutdown_runtime(runtime)


@pytest.mark.parametrize(("mode", "interactive"), [("window", True), ("server", False)])
def test_montagem_sem_fabrica_cria_uma_so_com_oauth_so_na_janela(
    tmp_path: Path, mode: str, interactive: bool
) -> None:
    for name in OTHER_AREAS:
        try:
            importlib.import_module(name)
        except ImportError:
            pytest.skip(f"a montagem real depende de {name} (fecha na integração)")
    from storio_archiver.app.bootstrap import build_runtime, shutdown_runtime
    from storio_archiver.app.factories import AppFactories
    from storio_archiver.app.wiring import build_services

    runtime = build_runtime(mode, str(tmp_path), env={"HOME": str(tmp_path)})
    try:
        services = build_services(runtime)
        try:
            made = services.archive._factories
            assert isinstance(made, AppFactories) and made.allow_interactive is interactive
            assert services.scan._factories is made, "a mesma fábrica para fluxo e varredura"
            quiet = made.non_interactive()
            assert isinstance(quiet, AppFactories) and quiet is not made
            assert quiet.allow_interactive is False and made.allow_interactive is interactive
            assert (quiet.runtime, quiet.tracker, quiet.env) == (made.runtime, made.tracker, made.env)
            assert quiet.tracker is runtime.tracker, "o Monitor P5 enxerga tudo pelo mesmo rastreador"
            assert quiet.flow_deps().stop is runtime.stop, "a parada da tela chega ao fluxo"
        finally:
            services.shutdown()
    finally:
        shutdown_runtime(runtime)


def test_padrao_de_cada_parte_tem_as_chaves_do_retrato_real(tmp_path: Path) -> None:
    for name in OTHER_AREAS:
        try:
            importlib.import_module(name)
        except ImportError:
            pytest.skip(f"a montagem real depende de {name} (fecha na integração)")
    from storio_archiver.app.bootstrap import build_runtime, shutdown_runtime
    from storio_archiver.app.wiring import build_services

    runtime = build_runtime("server", str(tmp_path), env={"HOME": str(tmp_path)})
    try:
        factories = FakeFactories(runtime, Shared(rows=[]))  # type: ignore[arg-type]
        services = build_services(runtime, factories=factories)
        try:
            portrait = services.snapshot()
            for name in PARTS:
                assert set(default_part(name, runtime)) == set(portrait[name]), name
        finally:
            services.shutdown()
    finally:
        shutdown_runtime(runtime)

"""Testes de concorrência do ArchiveService: um fluxo por vez e parada em cada ponto seguro."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any

import pytest
from services_support import ALFA, BETA, Bench, capturing_logs, make_bench, outside_window

from storio_archiver.core.clock import SystemClock
from storio_archiver.services import archive_service

ALWAYS = {"enabled": True, "start": "00:00", "end": "00:00"}  # início igual ao fim: janela sempre ativa
ROUNDS = 300


class GatedFlow:
    """Fluxo falso que fica "rodando" até o teste liberar; conta quantas vezes foi chamado."""

    def __init__(self) -> None:
        """Começa fechado e sem chamadas."""
        self.release = threading.Event()
        self.entered = threading.Event()
        self.calls = 0
        self._lock = threading.Lock()

    def __call__(self, dry_run: bool, event_callback: Any, *args: Any, deps: Any) -> None:
        """Conta a chamada, espera a liberação e encerra com o status que a parada pedir."""
        with self._lock:
            self.calls += 1
        self.entered.set()
        self.release.wait(30)
        status = "stopped" if deps.stop.requested else "success"
        event_callback("FINISHED", {"success_count": 0, "error_count": 0, "status": status})


def in_threads(count: int, action: Any) -> list[Any]:
    """Solta `count` threads na mesma barreira e devolve o que cada uma devolveu (ou a exceção)."""
    barrier = threading.Barrier(count)
    results: list[Any] = [None] * count

    def run(slot: int) -> None:
        barrier.wait(10)
        try:
            results[slot] = action(slot)
        except BaseException as exc:  # pragma: no cover - só em caso de falha
            results[slot] = exc

    threads = [threading.Thread(target=run, args=(slot,)) for slot in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert not any(thread.is_alive() for thread in threads)
    return results


def real_bench(root: Path, rows: list[list[str]], **config: Any) -> Bench:
    """Bancada com relógio de verdade: as esperas do fluxo só terminam pelo pedido de parada."""
    return make_bench(root, rows=rows, clock=SystemClock(), **config)


def stop_and_finish(
    bench: Bench, expected_text: str = "Parando no próximo ponto seguro..."
) -> dict[str, Any]:
    """Pede a parada, confere o retrato do pedido e espera o FINISHED "stopped"."""
    assert bench.service.request_stop("janela") == "stopping"
    asked = bench.service.snapshot()
    if asked["busy"] and asked["result"] is None:
        assert (asked["stop_requested"], asked["stop_text"]) == (True, expected_text)
    final = bench.finish()
    assert final["result"]["status"] == "stopped" and final["result"]["title"] == "Gravação parada"
    assert (final["phase"], final["busy"], final["stop_requested"], final["stop_text"]) == (
        "idle",
        False,
        False,
        "",
    )
    names = bench.events.names()
    assert names.index("STOP_REQUESTED") < names.index("FINISHED") < names.index("ENDED")
    assert names.count("FINISHED") == 1
    return final


# ---------------------------------------------------------------------------------- dois inícios


def test_dois_inicios_um_fluxo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    flow = GatedFlow()
    monkeypatch.setattr(archive_service, "run_backup_flow", flow)
    bench = make_bench(tmp_path)
    codes = in_threads(
        8, lambda slot: bench.service.start("dryrun" if slot % 2 else "live", origin=f"t{slot}")
    )
    try:
        assert sorted(codes) == ["busy"] * 7 + ["started"]
        assert flow.entered.wait(10) and flow.calls == 1
        assert bench.service.is_running() is True and bench.service.snapshot()["run_no"] == 1
        assert bench.events.names().count("STARTING") == 1
        assert bench.runtime.logging.flushes == [1.0], "só o início aceito limpa o console"
    finally:
        flow.release.set()
    bench.finish()
    assert flow.calls == 1 and bench.events.names().count("ENDED") == 1
    live_threads = [thread for thread in threading.enumerate() if thread.name == "storio-fluxo"]
    assert live_threads == []


def test_novo_inicio_so_depois_do_ended(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    closing = threading.Event()
    leave = threading.Event()

    def flow(dry_run: bool, emit: Any, *args: Any, deps: Any) -> None:
        emit("FINISHED", {"success_count": 0, "error_count": 0, "status": "success"})
        closing.set()  # o fluxo já avisou o fim, mas ainda "fecha o cliente P5"
        leave.wait(10)

    monkeypatch.setattr(archive_service, "run_backup_flow", flow)
    bench = make_bench(tmp_path)
    assert bench.service.start("dryrun") == "started"
    assert closing.wait(10)
    try:
        snapshot = bench.service.snapshot()
        assert (snapshot["phase"], snapshot["busy"]) == ("idle", True), "busy é a marca, não a fase"
        assert bench.service.start("dryrun") == "busy"
        assert bench.service.request_stop() == "idle", "com a fase já ociosa não há o que parar"
        assert bench.service.join(0.05) is False
    finally:
        leave.set()
    bench.finish()
    assert bench.service.start("dryrun") == "started"
    leave.set()
    bench.finish()


# --------------------------------------------------------------------- parar em cada ponto seguro


def test_parar_sem_fluxo_devolve_ocioso(tmp_path: Path) -> None:
    bench = make_bench(tmp_path)
    assert bench.service.request_stop("janela") == "idle"
    assert bench.runtime.stop.requested is False and bench.events.names() == []


def test_parar_na_espera_do_agendador(tmp_path: Path) -> None:
    start, end = outside_window()
    bench = real_bench(tmp_path, [[ALFA, "Processar", ""]], enabled=True, start=start, end=end)
    with capturing_logs() as logs:
        assert bench.service.start("live", origin="janela") == "started"
        waiting = bench.events.wait(lambda name, flow: name == "WAITING_SCHEDULE")
        assert (waiting["phase"], waiting["waiting"]["variant"]) == ("waiting", "outside")
        assert waiting["item_title"] == "Item Atual: Agendador Ativo (Monitoramento 24/7)"
        final = stop_and_finish(bench)
    assert bench.shared.readers == [] and bench.shared.writers == [], "parou antes de conectar"
    assert final["result"]["text"] == (
        "A gravação foi parada a pedido.\n\nItens arquivados: 0\nErros encontrados: 0"
    )
    stop_log = logs.by_code("SVC-FLOW-STOP")
    assert (
        len(stop_log) == 1 and stop_log[0]["level"] == "WARNING" and "origem='janela'" in stop_log[0]["dev"]
    )
    assert bench.runtime.stop.reason == "pedido pela tela (janela)"


@pytest.mark.parametrize(
    ("case", "variant"),
    [("connection", "retry"), ("sheet", "retry"), ("empty", "idle"), ("cycle", "idle")],
    ids=["falha_de_conexao", "planilha_ilegivel", "fila_vazia", "fim_de_ciclo"],
)
def test_parar_em_cada_espera_de_300_segundos(tmp_path: Path, case: str, variant: str) -> None:
    rows = [] if case == "empty" else [[ALFA, "Processar", ""]]
    bench = real_bench(tmp_path, rows, **ALWAYS)
    bench.shared.connection_ok = case != "connection"
    bench.shared.unreadable = case == "sheet"
    flag = {
        "connection": "connection_error",
        "sheet": "sheet_error",
        "empty": "idle_waiting",
        "cycle": "cycle_complete",
    }[case]
    seen: list[dict[str, Any]] = []
    real_reduce = archive_service.reduce_flow

    def spy(state: Any, event_type: str, data: Any, **kwargs: Any) -> Any:
        if event_type == "WAITING_SCHEDULE":
            seen.append(dict(data))
        return real_reduce(state, event_type, data, **kwargs)

    archive_service.reduce_flow = spy  # type: ignore[assignment]
    try:
        assert bench.service.start("live") == "started"
        waiting = bench.events.wait(lambda name, flow: name == "WAITING_SCHEDULE")
        assert waiting["waiting"]["variant"] == variant and seen[0].get(flag) is True
        final = stop_and_finish(bench)
    finally:
        archive_service.reduce_flow = real_reduce  # type: ignore[assignment]
    done = 1 if case == "cycle" else 0
    assert (final["result"]["success_count"], final["result"]["error_count"]) == (done, 0)
    assert bench.shared.closed == 1, "o cliente P5 do ciclo é fechado antes de a thread terminar"
    if case == "cycle":
        assert bench.shared.rows == [[ALFA, "Concluido", "7001"]]


def test_parar_durante_um_item_so_vale_depois_do_status_final(tmp_path: Path) -> None:
    bench = real_bench(tmp_path, [[ALFA, "Processar", ""], [BETA, "Processar", ""]])
    codes: list[str] = []
    during: list[dict[str, Any]] = []

    def stop_in_the_middle() -> None:
        codes.append(bench.service.request_stop("rede 192.0.2.7"))
        codes.append(bench.service.request_stop("rede 192.0.2.7"))
        during.append(bench.service.snapshot())

    bench.shared.during_job = stop_in_the_middle
    assert bench.service.start("live") == "started"
    final = bench.finish()
    assert codes == ["stopping", "already_stopping"]
    assert (during[0]["stop_requested"], during[0]["stop_text"]) == (True, "Vai parar depois deste item.")
    assert during[0]["item_active"] is True and bench.service.is_recording() is False
    writes = [call for call in bench.shared.calls if call[0] in ("status", "job")]
    assert writes == [("status", "Processando", 2), ("job", "7001", 2), ("status", "Concluido", 2)]
    assert bench.shared.rows == [[ALFA, "Concluido", "7001"], [BETA, "Processar", ""]]
    names = bench.events.names()
    assert names.index("STOP_REQUESTED") < names.index("ITEM_COMPLETE") < names.index("FINISHED")
    assert names.count("STOP_REQUESTED") == 1 and names.count("START_ITEM") == 1
    assert (final["result"]["status"], final["result"]["success_count"]) == ("stopped", 1)
    assert final["overall_text"] == "1 / 2 (50%)" and final["stop_requested"] is False


def test_parar_no_ultimo_item_vale_o_finished_que_vier(tmp_path: Path) -> None:
    bench = real_bench(tmp_path, [[ALFA, "Processar", ""]])
    bench.shared.during_job = lambda: bench.service.request_stop("janela")
    assert bench.service.start("live") == "started"
    final = bench.finish()
    assert final["result"]["status"] == "success", "era o último item: o fluxo terminou por conta própria"
    assert (final["stop_requested"], final["stop_text"], final["busy"]) == (False, "", False)


def test_parar_duas_vezes_devolve_already_stopping(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    flow = GatedFlow()
    monkeypatch.setattr(archive_service, "run_backup_flow", flow)
    bench = make_bench(tmp_path)
    assert bench.service.start("live") == "started"
    assert flow.entered.wait(10)
    try:
        codes = in_threads(6, lambda slot: bench.service.request_stop(f"t{slot}"))
        assert sorted(codes) == ["already_stopping"] * 5 + ["stopping"]
        assert bench.service.request_stop() == "already_stopping"
        assert bench.events.names().count("STOP_REQUESTED") == 1
        assert bench.runtime.stop.requested is True
    finally:
        flow.release.set()
    assert bench.finish()["result"]["status"] == "stopped"
    assert bench.service.request_stop() == "idle"


def test_parar_colado_no_inicio_nunca_perde_o_pedido(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bench = make_bench(tmp_path)
    accepted = 0
    real_clear = bench.runtime.stop.clear

    def slow_clear() -> None:
        time.sleep(0.001)  # alarga a janela: se o clear() ficasse fora da trava, um «Parar» entraria aqui
        real_clear()

    monkeypatch.setattr(bench.runtime.stop, "clear", slow_clear)
    for round_no in range(ROUNDS):
        flow = GatedFlow()
        monkeypatch.setattr(archive_service, "run_backup_flow", flow)

        def action(slot: int) -> str:
            if slot == 0:
                return bench.service.start("dryrun")
            return bench.service.request_stop(f"t{slot}")

        try:
            codes = in_threads(4, action)
            assert codes[0] == "started", codes
            assert set(codes[1:]) <= {"stopping", "already_stopping", "idle"}
            assert codes[1:].count("stopping") <= 1
            snapshot = bench.service.snapshot()
            stopping = "stopping" in codes[1:]
            assert snapshot["stop_requested"] is stopping, (round_no, codes)
            if snapshot["stop_requested"]:
                assert bench.runtime.stop.requested is True, f"rodada {round_no}: o pedido foi apagado"
                accepted += 1
        finally:
            flow.release.set()
        final = bench.finish()
        assert final["result"]["status"] == ("stopped" if stopping else "success"), (round_no, codes)
        assert final["stop_requested"] is False and final["run_no"] == round_no + 1
    assert bench.events.names().count("ENDED") == ROUNDS
    assert 0 < accepted <= ROUNDS, "nenhuma rodada pegou um «Parar» aceito: o teste não exercitou a corrida"


def test_stop_clear_e_begin_run_na_mesma_entrada_da_trava(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    flow = GatedFlow()
    monkeypatch.setattr(archive_service, "run_backup_flow", flow)
    bench = make_bench(tmp_path)
    seen: list[tuple[bool, bool]] = []
    real_clear = bench.runtime.stop.clear

    def clear_under_lock() -> None:
        seen.append((bench.service._lock.locked(), bench.service._state.active))
        real_clear()

    monkeypatch.setattr(bench.runtime.stop, "clear", clear_under_lock)
    real_begin = archive_service.begin_run

    def begin_under_lock(*args: Any, **kwargs: Any) -> Any:
        seen.append((bench.service._lock.locked(), bench.runtime.stop.requested))
        return real_begin(*args, **kwargs)

    monkeypatch.setattr(archive_service, "begin_run", begin_under_lock)
    real_flush = bench.runtime.logging.flush

    def flush_outside_lock(timeout: float = 5.0) -> bool:
        assert bench.service._lock.locked() is False, (
            "a descarga do log espera até 1 s: nunca com a trava presa"
        )
        return real_flush(timeout)

    monkeypatch.setattr(bench.runtime.logging, "flush", flush_outside_lock)
    bench.runtime.stop.request("antigo")
    assert bench.service.start("dryrun") == "started"
    flow.release.set()
    bench.finish()
    assert seen == [(True, False), (True, False)], (
        "clear() e begin_run() acontecem com a trava presa, nessa ordem"
    )


def test_publicacao_acontece_fora_da_trava(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bench = make_bench(tmp_path, rows=[[ALFA, "Processar", ""]])
    locked: list[tuple[str, bool]] = []

    def watcher(event: Any) -> None:
        if event.type == "FLOW":
            locked.append((event.data["event"], bench.service._lock.locked()))
            bench.service.snapshot()  # um assinante que lê o retrato não pode travar o serviço

    bench.runtime.bus.subscribe(watcher)
    assert bench.service.start("dryrun") == "started"
    bench.finish()
    bench.service.dismiss_result()
    assert {"STARTING", "FINISHED", "ENDED", "DISMISSED"} <= {name for name, _ in locked}
    assert not any(is_locked for _, is_locked in locked)
    assert bench.runtime.bus.dropped_errors == 0


# ----------------------------------------------------------------------- falha ao criar a thread


def test_falha_ao_criar_a_thread_nao_deixa_a_marca_presa(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    flow = GatedFlow()
    flow.release.set()
    monkeypatch.setattr(archive_service, "run_backup_flow", flow)
    bench = make_bench(tmp_path)
    real_start = threading.Thread.start

    def broken_start(thread: threading.Thread) -> None:
        if thread.name == "storio-fluxo":
            raise RuntimeError("can't start new thread")
        real_start(thread)

    with capturing_logs() as logs:
        with monkeypatch.context() as patch:
            patch.setattr(threading.Thread, "start", broken_start)
            with pytest.raises(RuntimeError, match="can't start new thread"):
                bench.service.start("live", origin="janela")
        assert bench.service.is_running() is False and bench.service.join(0) is True
        snapshot = bench.service.snapshot()
        assert (snapshot["busy"], snapshot["phase"], snapshot["run_no"]) == (False, "idle", 1)
        assert bench.events.names() == ["STARTING", "ENDED"]
        crash = logs.by_code("SVC-FLOW-CRASH")
        assert len(crash) == 1 and crash[0]["level"] == "ERROR" and "RuntimeError" in crash[0]["dev"]
    assert flow.calls == 0 and bench.awake.calls == []
    assert bench.service.start("live") == "started", "a marca não ficou presa"
    bench.finish()
    assert flow.calls == 1


def test_join_nunca_diz_terminado_com_o_fluxo_aceito(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    flow = GatedFlow()
    monkeypatch.setattr(archive_service, "run_backup_flow", flow)
    bench = make_bench(tmp_path)
    seen: list[tuple[bool, bool]] = []
    real_flush = bench.runtime.logging.flush

    def flush_and_look(timeout: float = 5.0) -> bool:
        # Entre a marca e o Thread.start: quem encerra o app aqui não pode achar que o fluxo acabou.
        seen.append((bench.service.is_running(), bench.service.join(0)))
        return real_flush(timeout)

    monkeypatch.setattr(bench.runtime.logging, "flush", flush_and_look)
    assert bench.service.start("dryrun") == "started"
    flow.release.set()
    bench.finish()
    assert seen == [(True, False)]
    assert bench.service.join(0) is True

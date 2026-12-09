"""Testes do ArchiveService: início, eventos, exceções, PEND-03, início automático e dispensa do resultado."""

from __future__ import annotations

import re
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from services_support import (
    ALFA,
    BETA,
    Bench,
    FakeAwake,
    LogCapture,
    capturing_logs,
    log_line,
    make_bench,
)

from storio_archiver.services import archive_service
from storio_archiver.services.archive_service import EVENT_TYPE, MODES, ArchiveService
from storio_archiver.services.flow_texts import AUTOSTART_MESSAGE

FLOW_NAMES = {
    "LOG",
    "START",
    "START_ITEM",
    "SCANNING",
    "JOB_SUBMITTED",
    "JOB_PROGRESS",
    "ITEM_COMPLETE",
    "WAITING_SCHEDULE",
    "FINISHED",
    "STARTING",
    "STOP_REQUESTED",
    "DISMISSED",
    "ENDED",
}


@pytest.fixture
def logs() -> Iterator[LogCapture]:
    """Captura os registros de log do app durante o teste."""
    with capturing_logs() as capture:
        yield capture


class FlowScript:
    """Fica no lugar de run_backup_flow: anota os argumentos e roda o roteiro do teste."""

    def __init__(self, script: Any = None) -> None:
        """Guarda o roteiro (recebe o callback de eventos e as dependências)."""
        self.script = script
        self.calls: list[dict[str, Any]] = []

    def __call__(
        self, dry_run: bool, event_callback: Any, sheet_write: bool = False, ignore_schedule: bool = False,
        *, deps: Any,
    ) -> None:  # fmt: skip
        """Anota a chamada e roda o roteiro; sem roteiro, encerra com sucesso."""
        self.calls.append(
            {
                "dry_run": dry_run,
                "sheet_write": sheet_write,
                "ignore_schedule": ignore_schedule,
                "deps": deps,
                "stop_requested": deps.stop.requested,
                "thread": threading.current_thread().name,
                "ident": threading.get_ident(),
            }
        )
        if self.script is not None:
            self.script(event_callback, deps)
        else:
            event_callback("FINISHED", {"success_count": 0, "error_count": 0, "status": "success"})


def scripted(monkeypatch: pytest.MonkeyPatch, script: Any = None) -> FlowScript:
    """Troca o fluxo de verdade por um roteiro."""
    flow = FlowScript(script)
    monkeypatch.setattr(archive_service, "run_backup_flow", flow)
    return flow


# ------------------------------------------------------------------------------ fluxo de verdade


def test_simulacao_do_comeco_ao_fim(tmp_path: Path, logs: LogCapture) -> None:
    bench = make_bench(tmp_path)
    old = log_line(bench.runtime.bus, "linha da execução anterior")
    assert bench.service.console_lines()[0]["seq"] == old.seq
    assert bench.service.start("dryrun", origin="janela", interactive=True) == "started"
    final = bench.finish()
    assert (final["phase"], final["busy"], final["active"], final["item_active"]) == (
        "idle",
        False,
        False,
        False,
    )
    assert (final["mode"], final["mode_label"], final["run_no"]) == ("dryrun", "SIMULAÇÃO/DRYRUN (Seguro)", 1)
    assert (
        final["overall_text"] == "2 / 2 (100%)" and final["success_count"] == 2 and final["error_count"] == 0
    )
    assert final["result"]["status"] == "success" and final["result"]["level"] == "ok"
    assert final["result"]["text"] == (
        "Gravação concluída com sucesso!\n\nItens arquivados: 2\nErros encontrados: 0"
    )
    assert final["status_text"] == "Processamento finalizado." and final["step"] == "conclusao"
    assert final["size_text"] == "0.0 GB / 2 arq" and final["eta_text"] == "Finalizado"
    names = bench.events.names()
    assert names[0] == "STARTING" and names[-2:] == ["FINISHED", "ENDED"]
    assert set(names) <= FLOW_NAMES
    assert [name for name in names if name in ("START", "START_ITEM", "ITEM_COMPLETE")] == [
        "START",
        "START_ITEM",
        "ITEM_COMPLETE",
        "START_ITEM",
        "ITEM_COMPLETE",
    ]
    assert {"LOG", "SCANNING", "JOB_SUBMITTED", "JOB_PROGRESS"} <= set(names)
    assert bench.shared.rows == [[ALFA, "Processar", ""], [BETA, "Processar", ""]]  # simulação não grava
    assert bench.shared.writer_args == [(True, True)] and bench.shared.deps_from == [True]
    assert bench.runtime.logging.flushes == [1.0]
    assert bench.service.console_lines() == [], "o console é limpo a cada início aceito"
    assert bench.console.start_seq() >= old.seq
    started = logs.by_code("SVC-FLOW-START")
    assert len(started) == 1 and started[0]["level"] == "INFO"
    assert "modo=dryrun" in started[0]["dev"] and "origem='janela'" in started[0]["dev"]
    assert bench.service.is_running() is False and bench.service.is_recording() is False


def test_passos_seguem_os_logs_do_fluxo_de_verdade(tmp_path: Path) -> None:
    bench = make_bench(tmp_path, rows=[[ALFA, "Processar", ""]])
    assert bench.service.start("dryrun") == "started"
    bench.finish()
    steps: list[str] = []
    for _, flow in bench.events.flow():
        if flow["step"] and (not steps or steps[-1] != flow["step"]):
            steps.append(flow["step"])
    assert steps == ["conexao", "planilha", "leitura_local", "fita", "envio", "gravando", "conclusao"]


def test_gravacao_real_grava_na_planilha_e_conta_alerta(tmp_path: Path) -> None:
    bench = make_bench(tmp_path, rows=[[ALFA, "Processar", ""]])
    bench.shared.final_status = "Concluido com Alerta"
    assert bench.service.start("live", origin="rede 192.0.2.7") == "started"
    final = bench.finish()
    assert bench.shared.rows == [[ALFA, "Concluido com Alerta", "7001"]]
    assert bench.shared.writer_args == [(False, False)], "sem interactive, as fábricas são as não interativas"
    assert (final["alert_count"], final["success_count"], final["result"]["level"]) == (1, 1, "alerta")
    assert final["job_id"] == "7001" and final["last_item_status"] == "Concluido com Alerta"


def test_cada_evento_publica_o_retrato(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    payloads: list[dict[str, Any]] = []

    def script(emit: Any, deps: Any) -> None:
        events = [
            ("LOG", {"msg": "Lendo dados da planilha Google Sheets...", "level": "info", "complex": ""}),
            ("LOG", {"msg": "Lendo dados da planilha Google Sheets...", "level": "info", "complex": ""}),
            ("LOG", {"msg": "uma linha qualquer", "level": "info", "complex": ""}),
            ("START", {"total_items": 1}),
            ("START_ITEM", {"index": 1, "total": 1, "path": ALFA}),
            ("JOB_PROGRESS", {"job_id": "1", "pct": 10, "elapsed": 1, "eta": 9, "speed": 1.0}),
            ("JOB_PROGRESS", {"job_id": "1", "pct": 10, "elapsed": 1, "eta": 9, "speed": 1.0}),
            ("EVENTO_NOVO", {"x": 1}),
            ("ITEM_COMPLETE", {"index": 1, "path": ALFA, "status": "Concluido"}),
            ("FINISHED", {"success_count": 1, "error_count": 0, "status": "success"}),
        ]
        for name, data in events:
            payloads.append(data)
            before = dict(data)
            emit(name, data)
            assert data == before, "o dicionário do evento não pode ser alterado"

    scripted(monkeypatch, script)
    bench = make_bench(tmp_path)
    assert bench.service.start("dryrun") == "started"
    bench.finish()
    published = [e for e in bench.events.events if e.type == EVENT_TYPE]
    assert all(e.topic == "state" and set(e.data) == {"event", "flow"} for e in published)
    assert bench.events.names() == [
        "STARTING",
        "LOG",  # o segundo LOG igual, o LOG sem passo, o JOB_PROGRESS repetido e o evento novo não publicam
        "START",
        "START_ITEM",
        "JOB_PROGRESS",
        "ITEM_COMPLETE",
        "FINISHED",
        "ENDED",
    ]
    snapshot_keys = set(bench.service.snapshot())
    assert all(set(flow) == snapshot_keys for _, flow in bench.events.flow())
    by_name = dict(bench.events.flow())
    assert by_name["STARTING"]["phase"] == "preparing" and by_name["STARTING"]["busy"] is True
    assert by_name["JOB_PROGRESS"]["item_pct"] == 10.0 and by_name["JOB_PROGRESS"]["phase"] == "running"
    assert by_name["FINISHED"]["phase"] == "idle" and by_name["FINISHED"]["busy"] is True
    assert by_name["ENDED"]["busy"] is False and by_name["ENDED"]["result"]["status"] == "success"
    by_name["ENDED"]["result"]["title"] = "mexido"  # o retrato publicado é cópia
    assert bench.service.snapshot()["result"]["title"] == "Processo concluído"


# --------------------------------------------------------------------------------- início e recusas


@pytest.mark.parametrize(
    ("mode", "dry_run", "sheet_write"),
    [("live", False, False), ("dryrun", True, False), ("dryrun_sheet", True, True)],
)
def test_modos_viram_os_argumentos_do_legado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str, dry_run: bool, sheet_write: bool
) -> None:
    flow = scripted(monkeypatch)
    bench = make_bench(tmp_path)
    assert MODES[mode] == (dry_run, sheet_write)
    assert bench.service.start(mode, ignore_schedule=(mode == "dryrun_sheet")) == "started"
    bench.finish()
    call = flow.calls[0]
    assert (call["dry_run"], call["sheet_write"]) == (dry_run, sheet_write)
    assert call["ignore_schedule"] is (mode == "dryrun_sheet")
    assert call["deps"].stop is bench.runtime.stop and call["thread"] == "storio-fluxo"
    assert bench.service.snapshot()["mode"] == mode


def test_modos_do_contrato() -> None:
    assert MODES == {"live": (False, False), "dryrun": (True, False), "dryrun_sheet": (True, True)}
    assert EVENT_TYPE == "FLOW"
    assert (archive_service.MODE_LIVE, archive_service.MODE_DRYRUN) == ("live", "dryrun")
    assert archive_service.MODE_DRYRUN_SHEET == "dryrun_sheet"


def test_modo_invalido_e_sem_config_nao_iniciam(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    flow = scripted(monkeypatch)
    bench = make_bench(tmp_path, config=False)
    assert bench.service.start("ao_vivo") == "invalid_mode"  # a ordem: modo inválido antes de tudo
    assert bench.service.start("live") == "no_config"
    assert bench.service.start("dryrun", confirm_read_only=True) == "no_config"
    assert flow.calls == [] and bench.events.names() == []
    assert bench.service.snapshot()["run_no"] == 0 and bench.service.join(0) is True
    assert bench.runtime.logging.flushes == [] and bench.awake.calls == []


def test_ordem_das_recusas(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    release = threading.Event()
    scripted(monkeypatch, lambda emit, deps: release.wait(10))
    bench = make_bench(tmp_path)
    bench.watch.note(True, "varredura")
    assert bench.service.start("live") == "confirm_read_only"
    assert bench.service.start("live", confirm_read_only=True) == "started"
    try:
        assert bench.service.start("live") == "busy", "ocupado vem antes da confirmação do PEND-03"
        assert bench.service.start("dryrun") == "busy"
        assert bench.service.start("x") == "invalid_mode"
    finally:
        release.set()
    bench.finish()


def test_pedido_antigo_de_parada_nao_mata_o_fluxo_novo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    flow = scripted(monkeypatch)
    bench = make_bench(tmp_path)
    bench.runtime.stop.request("pedido antigo")
    assert bench.service.start("dryrun") == "started"
    final = bench.finish()
    assert flow.calls[0]["stop_requested"] is False and bench.runtime.stop.reason == ""
    assert final["stop_requested"] is False and final["result"]["status"] == "success"


def test_parada_antiga_nao_mata_o_fluxo_de_verdade(tmp_path: Path) -> None:
    bench = make_bench(tmp_path, rows=[[ALFA, "Processar", ""]])
    bench.runtime.stop.request("pedido antigo")
    assert bench.service.start("dryrun") == "started"
    assert bench.finish()["result"]["status"] == "success"


def test_interativo_falso_usa_as_fabricas_nao_interativas(tmp_path: Path) -> None:
    bench = make_bench(tmp_path, rows=[])
    assert bench.service.start("dryrun", interactive=False) == "started"
    bench.finish()
    assert bench.service.start("dryrun", interactive=True) == "started"
    bench.finish()
    assert bench.service.start("dryrun") == "started"  # o padrão é não interativo
    bench.finish()
    assert bench.shared.deps_from == [False, True, False]
    assert [interactive for _, interactive in bench.shared.writer_args] == [False, True, False]


def test_linhas_do_servico_levam_o_contexto_da_execucao(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, logs: LogCapture
) -> None:
    def script(emit: Any, deps: Any) -> None:
        raise ValueError("quebrou")

    scripted(monkeypatch, script)
    bench = make_bench(tmp_path)
    assert bench.service.start("dryrun", origin="rede 192.0.2.7") == "started"
    bench.finish()
    context = logs.by_code("SVC-FLOW-CRASH")[0]["context"]
    assert re.fullmatch(r"[0-9a-f]{8}", context["run_id"]) and context["origin"] == "rede 192.0.2.7"
    assert logs.by_code("SVC-FLOW-END")[-1]["context"]["run_id"] == context["run_id"]


# ----------------------------------------------------------------------------------- exceções


def test_excecao_no_fluxo_vira_erro_e_finished_critico(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, logs: LogCapture
) -> None:
    def script(emit: Any, deps: Any) -> None:
        emit("START", {"total_items": 3})
        emit("START_ITEM", {"index": 1, "path": ALFA})
        emit("ITEM_COMPLETE", {"index": 1, "status": "Concluido"})
        emit("START_ITEM", {"index": 2, "path": BETA})
        emit("ITEM_COMPLETE", {"index": 2, "status": "Erro"})
        emit("START_ITEM", {"index": 3, "path": BETA})
        raise RuntimeError("planilha sumiu")

    scripted(monkeypatch, script)
    bench = make_bench(tmp_path)
    assert bench.service.start("live", origin="janela") == "started"
    final = bench.finish()
    crash = logs.by_code("SVC-FLOW-CRASH")
    assert len(crash) == 1 and crash[0]["level"] == "ERROR" and crash[0]["traceback"] is True
    assert crash[0]["msg"] == "Erro inesperado no fluxo principal da GUI: planilha sumiu"
    assert crash[0]["dev"] == "exception=planilha sumiu"
    result = final["result"]
    assert (result["status"], result["success_count"], result["error_count"]) == ("critical_error", 1, 2)
    assert result["level"] == "erro" and result["title"] == "Erro crítico"
    assert (final["phase"], final["busy"], final["item_active"]) == ("idle", False, False)
    assert bench.events.names()[-2:] == ["FINISHED", "ENDED"]
    assert bench.service.start("dryrun") == "started", "depois do erro, um novo início é aceito"
    bench.finish()


def test_excecao_depois_do_finished_nao_entrega_outro(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, logs: LogCapture
) -> None:
    def script(emit: Any, deps: Any) -> None:
        emit("FINISHED", {"success_count": 4, "error_count": 0, "status": "success"})
        raise RuntimeError("falha ao fechar")

    scripted(monkeypatch, script)
    bench = make_bench(tmp_path)
    assert bench.service.start("live") == "started"
    final = bench.finish()
    assert len(logs.by_code("SVC-FLOW-CRASH")) == 1
    assert bench.events.names().count("FINISHED") == 1
    assert (final["result"]["status"], final["result"]["success_count"]) == ("success", 4)


def test_baseexception_tardia_nao_sobe_e_o_estado_termina_ocioso(tmp_path: Path, logs: LogCapture) -> None:
    hooked: list[Any] = []
    previous = threading.excepthook
    threading.excepthook = hooked.append
    try:
        bench = make_bench(tmp_path, rows=[[ALFA, "Processar", ""]])
        bench.shared.close_raises = KeyboardInterrupt("interrompido no close")
        assert bench.service.start("live") == "started"
        final = bench.finish()
    finally:
        threading.excepthook = previous
    assert hooked == [], "a exceção não pode escapar da thread"
    abort = logs.by_code("SVC-FLOW-ABORT")
    assert len(abort) == 1 and abort[0]["level"] == "ERROR" and "KeyboardInterrupt" in abort[0]["dev"]
    assert bench.events.names().count("FINISHED") == 1 and bench.events.names()[-1] == "ENDED"
    assert (final["phase"], final["busy"], final["result"]["status"]) == ("idle", False, "success")
    assert bench.awake.calls[-1][0] == "release"


def test_baseexception_sem_finished_vira_erro_critico(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, logs: LogCapture
) -> None:
    def script(emit: Any, deps: Any) -> None:
        emit("START", {"total_items": 1})
        raise SystemExit(3)

    scripted(monkeypatch, script)
    bench = make_bench(tmp_path)
    assert bench.service.start("live") == "started"
    final = bench.finish()
    assert len(logs.by_code("SVC-FLOW-ABORT")) == 1 and logs.by_code("SVC-FLOW-CRASH") == []
    assert (final["result"]["status"], final["result"]["error_count"]) == ("critical_error", 1)
    assert (final["phase"], final["busy"]) == ("idle", False)


def test_erro_ao_aplicar_um_evento_nao_chega_ao_fluxo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, logs: LogCapture
) -> None:
    real = archive_service.reduce_flow

    def fragile(state: Any, event_type: str, data: Any, **kwargs: Any) -> Any:
        if event_type == "START":
            raise RuntimeError("redutor quebrado")
        return real(state, event_type, data, **kwargs)

    def script(emit: Any, deps: Any) -> None:
        emit("START", {"total_items": 1})  # se isto levantasse, o fluxo morreria aqui
        emit("FINISHED", {"success_count": 0, "error_count": 0, "status": "no_work"})

    monkeypatch.setattr(archive_service, "reduce_flow", fragile)
    scripted(monkeypatch, script)
    bench = make_bench(tmp_path)
    assert bench.service.start("live") == "started"
    final = bench.finish()
    failed = logs.by_code("SVC-FLOW-EVENT-FAIL")
    assert len(failed) == 1 and failed[0]["level"] == "ERROR" and "evento='START'" in failed[0]["dev"]
    assert logs.by_code("SVC-FLOW-CRASH") == [] and final["result"]["status"] == "no_work"
    assert "START" not in bench.events.names()


# ----------------------------------------------------------------------------- computador acordado


def test_computador_acordado_na_mesma_thread_do_fluxo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    flow = scripted(monkeypatch)
    bench = make_bench(tmp_path)
    assert bench.service.start("dryrun") == "started"
    bench.finish()
    assert [(action, reason) for action, reason, _ in bench.awake.calls] == [
        ("acquire", "gravação em andamento"),
        ("release", ""),
    ]
    idents = {ident for _, _, ident in bench.awake.calls}
    assert idents == {flow.calls[0]["ident"]} and threading.get_ident() not in idents


@pytest.mark.parametrize("error", [RuntimeError("quebrou"), KeyboardInterrupt()])
def test_computador_acordado_e_solto_mesmo_com_excecao(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: BaseException
) -> None:
    def script(emit: Any, deps: Any) -> None:
        raise error

    scripted(monkeypatch, script)
    bench = make_bench(tmp_path)
    with capturing_logs():
        assert bench.service.start("dryrun") == "started"
        bench.finish()
    assert [action for action, _, _ in bench.awake.calls] == ["acquire", "release"]
    assert len({ident for _, _, ident in bench.awake.calls}) == 1


@pytest.mark.parametrize("awake", [FakeAwake(result=False), FakeAwake(error=OSError("sem permissão"))])
def test_falha_ao_manter_acordado_vira_aviso_e_o_fluxo_segue(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, logs: LogCapture, awake: FakeAwake
) -> None:
    flow = scripted(monkeypatch)
    bench = make_bench(tmp_path)
    service = ArchiveService(bench.runtime, bench.factories, awake, bench.console, bench.watch)
    assert service.start("dryrun") == "started"
    assert service.join(10)
    warning = logs.by_code("SVC-AWAKE-FAIL")
    assert len(warning) == 1 and warning[0]["level"] == "WARNING"
    assert len(flow.calls) == 1 and service.snapshot()["result"]["status"] == "success"
    assert [action for action, _, _ in awake.calls] == ["acquire", "release"]


# ------------------------------------------------------------------------- resultado e dispensa


def test_resultado_fica_ate_dispensar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    scripted(monkeypatch)
    bench = make_bench(tmp_path)
    assert bench.service.dismiss_result() == "nothing"
    assert bench.service.start("dryrun") == "started"
    bench.finish()
    assert bench.service.snapshot()["result"]["title"] == "Processo concluído"
    assert bench.service.snapshot()["result"] is not None, "ler o retrato não apaga o resultado"
    assert bench.service.dismiss_result("janela") == "dismissed"
    assert bench.service.snapshot()["result"] is None
    assert bench.events.flow()[-1][0] == "DISMISSED" and bench.events.flow()[-1][1]["result"] is None
    assert bench.service.dismiss_result() == "nothing"
    assert bench.events.names().count("DISMISSED") == 1


def test_inicio_novo_apaga_o_resultado_anterior(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    release = threading.Event()
    scripted(monkeypatch)
    bench = make_bench(tmp_path)
    bench.service.start("dryrun")
    bench.finish()
    scripted(monkeypatch, lambda emit, deps: release.wait(10))
    assert bench.service.start("dryrun") == "started"
    try:
        snapshot = bench.service.snapshot()
        assert snapshot["result"] is None and snapshot["run_no"] == 2 and snapshot["busy"] is True
        assert bench.service.is_running() is True
    finally:
        release.set()
    bench.finish()


# -------------------------------------------------------------------------------------- PEND-03


def test_confirmacao_extra_do_pend03(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, logs: LogCapture
) -> None:
    flow = scripted(monkeypatch)
    bench = make_bench(tmp_path)
    assert bench.service.start("live") == "started", "sem leitura conhecida (None), não há confirmação extra"
    bench.finish()
    bench.watch.note(True, "fluxo")
    assert bench.service.start("live") == "confirm_read_only"
    assert bench.service.is_running() is False and len(flow.calls) == 1
    assert bench.service.start("dryrun") == "started", "a simulação não pede a confirmação extra"
    bench.finish()
    assert logs.by_code("SVC-FLOW-READONLY-ACCEPTED") == []
    assert bench.service.start("live", confirm_read_only=True, origin="janela") == "started"
    bench.finish()
    accepted = logs.by_code("SVC-FLOW-READONLY-ACCEPTED")
    assert len(accepted) == 1 and accepted[0]["level"] == "WARNING"
    bench.watch.note(False, "varredura")
    assert bench.service.start("live", confirm_read_only=True) == "started"
    bench.finish()
    assert len(logs.by_code("SVC-FLOW-READONLY-ACCEPTED")) == 1, "sem somente leitura, nada a registrar"
    assert len(flow.calls) == 4


def test_fluxo_avisa_a_planilha_em_somente_leitura(tmp_path: Path) -> None:
    bench = make_bench(tmp_path, rows=[[ALFA, "Processar", ""]])
    seen: list[Any] = []
    bench.watch.set_listener(lambda: seen.append((bench.watch.read_only(), bench.service.snapshot()["busy"])))
    bench.shared.read_only = True
    assert bench.service.start("dryrun") == "started"
    bench.finish()
    assert bench.watch.snapshot()["read_only"] is True and bench.watch.snapshot()["source"] == "fluxo"
    assert seen == [(True, True)], "o ouvinte é chamado uma vez, com o fluxo em andamento e fora da trava"
    bench.shared.read_only = False
    assert bench.service.start("dryrun") == "started"
    bench.finish()
    assert bench.watch.read_only() is False and seen == [(True, True), (False, True)]
    assert len(bench.shared.readers) == 2, "o embrulho devolve o leitor da fábrica, sem criar outro"


def test_leitura_que_falha_nao_apaga_o_aviso(tmp_path: Path) -> None:
    bench = make_bench(tmp_path, rows=[[ALFA, "Processar", ""]])
    bench.watch.note(True, "fluxo")
    bench.shared.unreadable = True  # o leitor novo nasce com read_only falso, mas nada foi lido
    assert bench.service.start("dryrun") == "started"
    final = bench.finish()
    assert final["result"]["status"] == "critical_error" and bench.watch.read_only() is True


def test_fila_vazia_prova_a_leitura(tmp_path: Path) -> None:
    bench = make_bench(tmp_path, rows=[])
    bench.watch.note(True, "varredura")
    assert bench.service.start("dryrun") == "started"
    final = bench.finish()
    assert final["result"]["status"] == "no_work" and bench.watch.read_only() is False
    assert final["result"]["text"].endswith("com status 'Processar' ou 'AutoLogagem'.")


def test_processar_logado_e_lido_na_hora_do_evento(tmp_path: Path) -> None:
    bench = make_bench(tmp_path, rows=[])
    bench.runtime.store.set_processar_logado(True)
    assert bench.service.start("dryrun") == "started"
    final = bench.finish()
    assert final["result"]["text"].endswith("com status 'Processar', 'AutoLogagem' ou 'Logado'.")


# ----------------------------------------------------------------------------- início automático


def test_inicio_automatico_uma_vez_com_a_mensagem_do_legado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, logs: LogCapture
) -> None:
    flow = scripted(monkeypatch)
    bench = make_bench(tmp_path, enabled=True, mode="server")
    bench.watch.note(True, "varredura")  # PEND-47: o início automático não passa pela confirmação extra
    assert bench.service.auto_start() == "started"
    final = bench.finish()
    assert (final["mode"], final["auto_started"], final["run_no"]) == ("live", True, 1)
    assert (flow.calls[0]["dry_run"], flow.calls[0]["sheet_write"]) == (False, False)
    assert bench.shared.deps_from == [False], "no --server o início automático não abre o OAuth"
    message = logs.by_code("SVC-AUTOSTART")
    assert len(message) == 1 and message[0]["level"] == "SUCCESS"
    assert (
        message[0]["msg"]
        == AUTOSTART_MESSAGE
        == (
            "[AGENDADOR 24/7] O agendador está ATIVO. O sistema entrou automaticamente em modo de "
            "vigilância e gravação LTO sem necessidade de clicar em 'Iniciar Gravação Real'."
        )
    )
    codes = [item["code"] for item in logs.items if item["code"] in ("SVC-FLOW-START", "SVC-AUTOSTART")]
    assert codes == ["SVC-FLOW-START", "SVC-AUTOSTART"], (
        "a mensagem sai depois do início (e do console limpo)"
    )
    assert "origem='agendador'" in logs.by_code("SVC-FLOW-START")[0]["dev"]
    assert bench.service.auto_start() == "already_tried"
    assert bench.service.auto_start("outra origem") == "already_tried"
    assert len(flow.calls) == 1 and len(logs.by_code("SVC-AUTOSTART")) == 1
    assert logs.by_code("SVC-FLOW-READONLY-ACCEPTED") == []


@pytest.mark.parametrize(("mode", "interactive"), [("window", True), ("server", False)])
def test_inicio_automatico_so_e_interativo_na_janela(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str, interactive: bool
) -> None:
    bench = make_bench(tmp_path, rows=[], enabled=True, start="00:00", end="00:00", mode=mode)
    assert bench.service.auto_start() == "started"
    bench.events.wait(lambda name, flow: name == "WAITING_SCHEDULE")
    assert bench.service.request_stop("teste") == "stopping"
    bench.finish()
    assert bench.shared.deps_from == [interactive]


def test_inicio_automatico_so_com_o_agendador_ligado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, logs: LogCapture
) -> None:
    flow = scripted(monkeypatch)
    bench = make_bench(tmp_path, enabled=False)
    assert bench.service.auto_start() == "scheduler_off"
    bench.runtime.store.set_scheduler(True)
    assert bench.service.auto_start() == "already_tried", "ligar o agendador depois não inicia sozinho"
    assert flow.calls == [] and bench.events.names() == [] and logs.by_code("SVC-AUTOSTART") == []


def test_inicio_automatico_sem_config_avisa_e_nao_inicia(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, logs: LogCapture
) -> None:
    flow = scripted(monkeypatch)
    bench = make_bench(tmp_path, config=False)
    assert bench.runtime.store.current().scheduler_enabled is True, "o padrão embutido é agendador ligado"
    assert bench.service.auto_start() == "no_config"
    skipped = logs.by_code("SVC-AUTOSTART-SKIP")
    assert len(skipped) == 1 and skipped[0]["level"] == "WARNING"
    assert bench.service.auto_start() == "already_tried"
    assert flow.calls == [] and not (tmp_path / "config.ini").exists()


def test_inicio_automatico_com_fluxo_em_curso_devolve_ocupado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, logs: LogCapture
) -> None:
    release = threading.Event()
    flow = scripted(monkeypatch, lambda emit, deps: release.wait(10))
    bench = make_bench(tmp_path, enabled=True)
    assert bench.service.start("dryrun") == "started"
    try:
        assert bench.service.auto_start() == "busy"
        assert bench.service.auto_start() == "already_tried"
    finally:
        release.set()
    bench.finish()
    assert len(flow.calls) == 1 and logs.by_code("SVC-AUTOSTART") == []


def test_inicio_automatico_nunca_de_novo_depois_de_parar(tmp_path: Path, logs: LogCapture) -> None:
    bench: Bench = make_bench(tmp_path, rows=[], enabled=True, start="00:00", end="00:00")
    assert bench.service.auto_start() == "started"
    waiting = bench.events.wait(lambda name, flow: name == "WAITING_SCHEDULE")
    assert waiting["phase"] == "waiting" and waiting["waiting"]["variant"] == "idle"
    assert bench.service.request_stop("janela") == "stopping"
    final = bench.finish()
    assert final["result"]["status"] == "stopped" and final["result"]["level"] == "parado"
    assert bench.service.auto_start() == "already_tried"
    assert bench.service.is_running() is False and bench.service.snapshot()["run_no"] == 1
    assert bench.runtime.store.current().scheduler_enabled is True

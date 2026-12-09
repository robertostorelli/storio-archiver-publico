"""Testes do estado do fluxo: a tabela evento -> mudança de estado, com os textos exatos da tela do legado."""

from __future__ import annotations

import ast
import dataclasses
import json
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from storio_archiver.archive import events
from storio_archiver.services import flow_reducers, flow_texts, state
from storio_archiver.services.state import FlowState, begin_run, end_run, flow_to_dict, reduce_flow

NOW = datetime(2026, 11, 28, 21, 0, 7)
ALFA = "Y:\\PROJETOS\\260101_ALFA"
ARCHIVE_DIR = Path(flow_texts.__file__).resolve().parents[1] / "archive"


def apply(current: FlowState, event_type: str, data: dict[str, Any], logado: bool = False) -> FlowState:
    """Aplica um evento com a hora fixa do teste."""
    return reduce_flow(current, event_type, data, processar_logado=logado, now=NOW)


def running(total: int = 2) -> FlowState:
    """Estado de um fluxo iniciado, já com o START de `total` itens."""
    started = begin_run(FlowState(), "live", "PRODUÇÃO/LIVE", False, NOW)
    return apply(started, "START", {"total_items": total})


def in_item(index: int = 1, total: int = 2) -> FlowState:
    """Estado com o item `index` em andamento."""
    return apply(running(total), "START_ITEM", {"index": index, "total": 99, "path": ALFA})


def changed(before: FlowState, after: FlowState) -> dict[str, Any]:
    """Devolve só os campos que mudaram entre dois estados."""
    return {
        item.name: getattr(after, item.name)
        for item in dataclasses.fields(FlowState)
        if getattr(before, item.name) != getattr(after, item.name)
    }


# ------------------------------------------------------------------------------- retrato e início


def test_constantes_do_contrato() -> None:
    assert (state.PHASE_IDLE, state.PHASE_PREPARING, state.PHASE_RUNNING, state.PHASE_WAITING) == (
        "idle",
        "preparing",
        "running",
        "waiting",
    )
    assert state.STEPS == ("conexao", "planilha", "leitura_local", "fita", "envio", "gravando", "conclusao")
    assert (state.WAIT_OUTSIDE, state.WAIT_PAUSED, state.WAIT_IDLE, state.WAIT_RETRY) == (
        "outside",
        "paused",
        "idle",
        "retry",
    )
    levels = (state.LEVEL_OK, state.LEVEL_ALERT, state.LEVEL_ERROR, state.LEVEL_INFO, state.LEVEL_STOPPED)
    assert levels == ("ok", "alerta", "erro", "info", "parado")


def test_retrato_ocioso_tem_os_textos_do_legado_e_serve_para_json() -> None:
    portrait = flow_to_dict(FlowState())
    expected = {
        "active": False,
        "busy": False,
        "phase": "idle",
        "mode": "",
        "run_no": 0,
        "item_title": "Item Atual: Nenhum em execução",
        "status_text": "Aguardando início do processo...",
        "item_pct": 0.0,
        "overall_text": "0 / 0 (0%)",
        "size_text": "-- / --",
        "speed_text": "0.0 MB/s",
        "eta_text": "Aguardando...",
        "step": "",
        "job_id": "",
        "inferred_jobs": [],
        "inferred_text": "",
        "waiting": None,
        "result": None,
    }
    assert {key: portrait[key] for key in expected} == expected
    names = {item.name for item in dataclasses.fields(FlowState)}
    assert set(portrait) == names | {"busy"}
    assert json.loads(json.dumps(portrait)) == portrait


def test_retrato_copia_listas_e_dicionarios() -> None:
    current = apply(in_item(), "JOB_SUBMITTED", {"job_id": "9", "job_id_inferred": True})
    current = apply(current, "FINISHED", {"status": "success"})
    portrait = flow_to_dict(current)
    portrait["inferred_jobs"][0]["job_id"] = "mexido"
    portrait["result"]["title"] = "mexido"
    assert current.inferred_jobs[0]["job_id"] == "9" and current.result["title"] == "Processo concluído"
    assert isinstance(portrait["inferred_jobs"], list)


def test_inicio_zera_contadores_e_rotulos() -> None:
    dirty = apply(in_item(2), "SCANNING", {"files": 9, "size": 5 * 1024**3})
    dirty = apply(dirty, "JOB_SUBMITTED", {"job_id": "77", "job_id_inferred": True})
    dirty = apply(dirty, "JOB_PROGRESS", {"pct": 40, "elapsed": 9, "eta": 30, "speed": 88.0})
    dirty = apply(dirty, "ITEM_COMPLETE", {"index": 2, "status": "Erro"})
    dirty = apply(dirty, "WAITING_SCHEDULE", {"now": "21:00:00"})
    dirty = apply(dirty, "FINISHED", {"status": "critical_error", "success_count": 1, "error_count": 1})
    dirty = dataclasses.replace(end_run(dirty), stop_requested=True, stop_text="x")
    fresh = begin_run(dirty, "dryrun", "SIMULAÇÃO/DRYRUN (Seguro)", True, NOW)
    expected = dataclasses.replace(
        FlowState(),
        active=True,
        phase="preparing",
        mode="dryrun",
        mode_label="SIMULAÇÃO/DRYRUN (Seguro)",
        run_no=dirty.run_no + 1,
        auto_started=True,
        started_at="2026-11-28T21:00:07",
        step="conexao",
        item_title=dirty.item_title,  # o legado não mexia nestes dois ao iniciar
        status_text=dirty.status_text,
    )
    assert fresh == expected
    assert fresh.overall_text == "0 / 0 (0%)" and fresh.eta_text == "Aguardando..."
    assert fresh.speed_text == "0.0 MB/s" and fresh.size_text == "-- / --" and fresh.result is None
    assert (fresh.item_title, fresh.status_text) == (
        "Item Atual: Nenhum em execução",
        "Processamento finalizado.",
    )
    assert begin_run(fresh, "live", "PRODUÇÃO/LIVE", False, NOW).run_no == fresh.run_no + 1


def test_fim_da_thread_solta_a_marca() -> None:
    current = dataclasses.replace(in_item(), stop_requested=True, stop_text="Vai parar depois deste item.")
    ended = end_run(current)
    assert (ended.active, ended.phase, ended.item_active, ended.stop_requested) == (
        False,
        "idle",
        False,
        False,
    )
    assert flow_to_dict(ended)["busy"] is False and flow_to_dict(current)["busy"] is True
    assert ended.total_items == current.total_items and ended.item_title == current.item_title


# --------------------------------------------------------------------- a tabela, linha por linha

TABELA: list[tuple[str, FlowState, dict[str, Any], dict[str, Any]]] = [
    (
        "START",
        begin_run(FlowState(), "live", "PRODUÇÃO/LIVE", False, NOW),
        {"total_items": 3},
        {"total_items": 3, "overall_text": "0 / 3 (0%)", "phase": "running", "step": "planilha"},
    ),
    (
        "START_ITEM",
        dataclasses.replace(running(4), step_failed="fita", job_id="55", job_id_inferred=True, item_pct=80.0),
        {"index": 2, "total": 99, "path": ALFA},
        {
            "item_index": 2,
            "item_path": ALFA,
            "item_active": True,
            "item_title": "Item Atual: 260101_ALFA",
            "status_text": "Item 2 de 4 sendo processado...",
            "item_pct": 0.0,
            "overall_done": 1,
            "overall_pct": 25,
            "overall_text": "1 / 4 (25%)",
            "job_id": "",
            "job_id_inferred": False,
            "step_failed": "",
        },
    ),
    (
        "SCANNING",
        in_item(),
        {"files": 1500, "size": 250 * 1024**3},
        {
            "file_count": 1500,
            "size_bytes": 250 * 1024**3,
            "size_text": "250.0 GB / 1500 arq",
            "status_text": "Escaneando pasta local: 1500 arquivos encontrados...",
            "step": "leitura_local",
        },
    ),
    (
        "JOB_SUBMITTED",
        in_item(),
        {"job_id": "12345"},
        {
            "job_id": "12345",
            "status_text": "Arquivamento P5 iniciado. Monitorando Job: 12345",
            "step": "gravando",
        },
    ),
    (
        "JOB_SUBMITTED",
        in_item(),
        {"job_id": "777", "job_id_inferred": True},
        {
            "job_id": "777",
            "status_text": "Arquivamento P5 iniciado. Monitorando Job: 777",
            "job_id_inferred": True,
            "inferred_jobs": ({"index": 1, "path": ALFA, "job_id": "777"},),
            "inferred_text": "Item 1: 260101_ALFA (job 777)",
            "step": "gravando",
        },
    ),
    (
        "JOB_PROGRESS",
        in_item(),
        {"pct": 42, "elapsed": 61, "eta": 3725, "speed": 123.456},
        {
            "item_pct": 42.0,
            "elapsed_seconds": 61.0,
            "eta_seconds": 3725.0,
            "speed_mb": 123.456,
            "speed_text": "123.5 MB/s",
            "eta_text": "01:02:05",
            "status_text": "Gravando para fita: 42% concluído (Decorridos: 61s)",
            "step": "gravando",
        },
    ),
    (
        "ITEM_COMPLETE",
        dataclasses.replace(in_item(1), step="gravando", speed_text="9.0 MB/s", speed_mb=9.0),
        {"index": 1, "path": ALFA, "status": "Concluido"},
        {
            "item_pct": 100.0,
            "speed_text": "0.0 MB/s",
            "speed_mb": 0.0,
            "eta_text": "Finalizado",
            "success_count": 1,
            "overall_done": 1,
            "overall_pct": 50,
            "overall_text": "1 / 2 (50%)",
            "last_item_status": "Concluido",
            "item_active": False,
            "step": "conclusao",
        },
    ),
    (
        "ITEM_COMPLETE",
        dataclasses.replace(in_item(2), step="gravando"),
        {"index": 2, "status": "Concluido com Alerta"},
        {
            "item_pct": 100.0,
            "eta_text": "Finalizado",
            "success_count": 1,
            "alert_count": 1,
            "overall_done": 2,
            "overall_pct": 100,
            "overall_text": "2 / 2 (100%)",
            "last_item_status": "Concluido com Alerta",
            "item_active": False,
            "step": "conclusao",
        },
    ),
    (
        "ITEM_COMPLETE",
        dataclasses.replace(in_item(1), step="fita"),
        {"index": 1, "status": "Erro - Sem Fita"},
        {
            "item_pct": 100.0,
            "eta_text": "Finalizado",
            "error_count": 1,
            "step_failed": "fita",
            "overall_done": 1,
            "overall_pct": 50,
            "overall_text": "1 / 2 (50%)",
            "last_item_status": "Erro - Sem Fita",
            "item_active": False,
            "step": "conclusao",
        },
    ),
]


@pytest.mark.parametrize(("event_type", "before", "data", "expected"), TABELA, ids=[t[0] for t in TABELA])
def test_tabela_evento_estado_com_os_textos_do_legado(
    event_type: str, before: FlowState, data: dict[str, Any], expected: dict[str, Any]
) -> None:
    payload = dict(data)
    after = apply(before, event_type, data)
    assert changed(before, after) == expected
    assert data == payload, "o dicionário do evento não pode ser alterado"
    assert after.active is before.active


def test_item_pulado_conta_como_erro_e_marca_o_passo() -> None:
    before = dataclasses.replace(in_item(1), step="planilha")
    after = apply(before, "ITEM_COMPLETE", {"index": 1, "status": "Logado"})  # PEND-36
    assert (after.success_count, after.error_count, after.step_failed) == (0, 1, "planilha")


def test_start_item_nao_zera_tamanho_velocidade_nem_tempo() -> None:
    before = apply(in_item(1), "SCANNING", {"files": 3, "size": 1024**3})
    before = apply(before, "JOB_PROGRESS", {"pct": 10, "elapsed": 5, "eta": 50, "speed": 7.0})
    after = apply(before, "START_ITEM", {"index": 2, "path": ALFA})
    same = ("size_text", "size_bytes", "file_count", "speed_text", "speed_mb", "eta_text", "elapsed_seconds")
    assert all(getattr(after, name) == getattr(before, name) for name in same)


def test_jobs_deduzidos_acumulam_na_execucao() -> None:
    current = apply(in_item(1, 3), "JOB_SUBMITTED", {"job_id": "11", "job_id_inferred": True})
    current = apply(current, "ITEM_COMPLETE", {"index": 1, "status": "Concluido"})
    current = apply(current, "START_ITEM", {"index": 2, "path": "Y:\\PROJETOS\\BETA"})
    current = apply(current, "JOB_SUBMITTED", {"job_id": "12"})
    assert current.job_id_inferred is False and len(current.inferred_jobs) == 1
    current = apply(current, "START_ITEM", {"index": 3, "path": "Y:\\PROJETOS\\GAMA"})
    current = apply(current, "JOB_SUBMITTED", {"job_id": "13", "job_id_inferred": True})
    assert current.inferred_text == "Item 1: 260101_ALFA (job 11)\nItem 3: GAMA (job 13)"
    assert [job["index"] for job in current.inferred_jobs] == [1, 3]


def test_total_zero_nao_divide_por_zero() -> None:
    started = begin_run(FlowState(), "live", "PRODUÇÃO/LIVE", False, NOW)
    item = apply(started, "START_ITEM", {"index": 1, "path": ALFA})
    assert (item.overall_pct, item.overall_text) == (0, "0 / 0 (0%)")
    assert item.status_text == "Item 1 de 0 sendo processado..."
    done = apply(item, "ITEM_COMPLETE", {"index": 1, "status": "Concluido"})
    assert (done.overall_pct, done.overall_text, done.success_count) == (0, "1 / 0 (0%)", 1)


@pytest.mark.parametrize("event_type", [*events.EVENT_TYPES])
def test_payload_incompleto_nao_quebra(event_type: str) -> None:
    for before in (FlowState(), running(), in_item()):
        after = apply(before, event_type, {})
        assert isinstance(after, FlowState) and after.active is before.active


def test_padroes_de_cada_get_como_no_legado() -> None:
    assert apply(running(), "START", {}).overall_text == "0 / 0 (0%)"
    item = apply(running(2), "START_ITEM", {})
    assert (item.item_title, item.status_text) == ("Item Atual: ", "Item 0 de 2 sendo processado...")
    assert item.overall_text == "-1 / 2 (-50%)"  # a conta do legado com o índice padrão
    assert apply(in_item(), "SCANNING", {}).size_text == "0.0 GB / 0 arq"
    job = apply(in_item(), "JOB_SUBMITTED", {})
    assert job.status_text == "Arquivamento P5 iniciado. Monitorando Job: "
    progress = apply(in_item(), "JOB_PROGRESS", {})
    assert progress.status_text == "Gravando para fita: 0% concluído (Decorridos: 0s)"
    assert (progress.speed_text, progress.eta_text) == ("0.0 MB/s", "Finalizado")
    waiting = apply(running(), "WAITING_SCHEDULE", {})
    assert waiting.waiting == {
        "variant": "outside",
        "start": "21:00",
        "end": "06:00",
        "now": "",
        "text": "Fora da janela de gravação (21:00 às 06:00). Aguardando início às 21:00... ()",
    }
    finished = apply(running(), "FINISHED", {})
    assert finished.result["level"] == "erro" and finished.result["success_count"] == 0


@pytest.mark.parametrize(
    ("event_type", "data"),
    [
        ("DESCONHECIDO", {"x": 1}),
        ("LOGGER_LINE", {"line": "x"}),
        ("START", None),
        ("START", "texto"),
        ("START", {"total_items": "muitos"}),
        ("START_ITEM", {"index": None, "path": ALFA}),
        ("SCANNING", {"files": "x", "size": []}),
        ("JOB_PROGRESS", {"pct": "metade", "speed": "rápido"}),
        ("ITEM_COMPLETE", {"index": {}, "status": "Concluido"}),
        (None, {}),
        (["START"], {}),
    ],
)
def test_evento_desconhecido_ou_payload_estranho_devolve_o_estado(event_type: Any, data: Any) -> None:
    before = in_item()
    assert apply(before, event_type, data) is before


def test_reduce_nunca_mexe_na_marca() -> None:
    idle = FlowState()
    for event_type in events.EVENT_TYPES:
        assert (
            apply(idle, event_type, {"status": "success", "msg": flow_texts.LOG_STEPS[0][0]}).active is False
        )
        assert apply(running(), event_type, {"status": "success"}).active is True


def test_reduce_despacha_por_dicionario_com_uma_funcao_por_evento() -> None:
    assert set(flow_reducers.HANDLERS) == set(events.EVENT_TYPES)
    assert len({id(handler) for handler in flow_reducers.HANDLERS.values()}) == len(events.EVENT_TYPES)
    source = Path(state.__file__).read_text(encoding="utf-8")
    reducer = next(
        node
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.FunctionDef) and node.name == "reduce_flow"
    )
    branches = [node for node in ast.walk(reducer) if isinstance(node, ast.If)]
    assert len(branches) <= 2, "reduce_flow não pode virar uma cadeia de if/elif"


# ------------------------------------------------------------------------------------ evento LOG

LOG_CASES = [
    ("Validando conectividade com o servidor Archiware P5...", "conexao"),
    ("Lendo dados da planilha Google Sheets...", "planilha"),
    ("Escaneando arquivos locais...", "leitura_local"),
    ("Validando espaço e status da fita no P5...", "fita"),
    ("Submetendo gravação ao plano Archiware P5...", "envio"),
]


@pytest.mark.parametrize(("prefix", "step"), LOG_CASES)
def test_log_move_so_o_passo_pelo_comeco_da_mensagem(prefix: str, step: str) -> None:
    before = dataclasses.replace(in_item(), step="gravando")
    after = apply(before, "LOG", {"msg": prefix + " (com um detalhe depois)", "level": "info", "complex": ""})
    assert changed(before, after) == {"step": step}
    assert apply(before, "LOG", {"msg": "prefixo " + prefix}) == before  # só vale no começo


def test_log_sem_passo_nao_muda_nada() -> None:
    before = in_item()
    for msg in ("Encontrados 2 arquivos/pastas pendentes", "", None, 17):
        assert apply(before, "LOG", {"msg": msg}) == before
    assert apply(before, "LOG", {}) == before


def test_log_de_conexao_durante_a_espera_volta_para_preparando() -> None:
    waiting = apply(running(), "WAITING_SCHEDULE", {"cycle_complete": True, "now": "21:05:00"})
    assert waiting.phase == "waiting" and waiting.waiting is not None
    after = apply(waiting, "LOG", {"msg": LOG_CASES[0][0]})
    assert changed(waiting, after) == {"phase": "preparing", "waiting": None, "step": "conexao"}
    assert after.item_title == "Item Atual: Agendador Ativo (Monitoramento 24/7)"  # os textos não mudam


@pytest.mark.parametrize(("prefix", "step"), LOG_CASES[1:])
def test_nenhum_outro_log_mexe_na_fase(prefix: str, step: str) -> None:
    waiting = apply(running(), "WAITING_SCHEDULE", {"idle_waiting": True})
    after = apply(waiting, "LOG", {"msg": prefix})
    assert (after.phase, after.waiting, after.step) == ("waiting", waiting.waiting, step)
    for phase in ("idle", "preparing", "running"):
        before = dataclasses.replace(running(), phase=phase)
        assert apply(before, "LOG", {"msg": LOG_CASES[0][0]}).phase == phase


def test_os_cinco_comecos_de_log_existem_no_codigo_do_fluxo() -> None:
    cycle = (ARCHIVE_DIR / "cycle.py").read_text(encoding="utf-8")
    item = (ARCHIVE_DIR / "item.py").read_text(encoding="utf-8")
    where = {"conexao": cycle, "planilha": cycle, "leitura_local": item, "fita": item, "envio": item}
    assert [step for _, step in flow_texts.LOG_STEPS] == [step for _, step in LOG_CASES]
    for prefix, step in flow_texts.LOG_STEPS:
        assert (prefix, step) in LOG_CASES
        assert f'"{prefix}' in where[step], f"o texto do passo {step} sumiu de archive/: {prefix}"


# ------------------------------------------------------------------------- espera do agendador


@pytest.mark.parametrize(
    ("flags", "variant", "text"),
    [
        (
            {"paused_in_loop": True, "idle_waiting": True, "connection_error": True},
            "paused",
            "Horário limite (06:30) atingido. Aguardando retomada às 21:15... (03:04:05)",
        ),
        (
            {"idle_waiting": True, "sheet_error": True},
            "idle",
            "Fila concluída ou vazia. Agendador ativo: vigiando planilha na janela 21:15-06:30 (03:04:05).",
        ),
        (
            {"cycle_complete": True},
            "idle",
            "Fila concluída ou vazia. Agendador ativo: vigiando planilha na janela 21:15-06:30 (03:04:05).",
        ),
        (
            {"connection_error": True},
            "retry",
            "Falha temporária de conexão/leitura. Agendador tentará reconectar em 5 minutos... (03:04:05)",
        ),
        (
            {"sheet_error": True},
            "retry",
            "Falha temporária de conexão/leitura. Agendador tentará reconectar em 5 minutos... (03:04:05)",
        ),
        (
            {},
            "outside",
            "Fora da janela de gravação (21:15 às 06:30). Aguardando início às 21:15... (03:04:05)",
        ),
    ],
)
def test_quatro_variantes_de_espera(flags: dict[str, bool], variant: str, text: str) -> None:
    before = in_item()
    data = {"start": "21:15", "end": "06:30", "now": "03:04:05", "active": False, **flags}
    after = apply(before, "WAITING_SCHEDULE", data)
    assert changed(before, after) == {
        "phase": "waiting",
        "item_title": "Item Atual: Agendador Ativo (Monitoramento 24/7)",
        "speed_text": "Em Espera (Agendado)",
        "eta_text": "Início/Checagem às 21:15",
        "waiting": {"variant": variant, "start": "21:15", "end": "06:30", "now": "03:04:05", "text": text},
        "status_text": text,
    }


def test_start_depois_da_espera_apaga_a_espera() -> None:
    waiting = apply(running(), "WAITING_SCHEDULE", {})
    after = apply(waiting, "START", {"total_items": 1})
    assert (after.phase, after.waiting) == ("running", None)


# ---------------------------------------------------------------------------------- resultado final


@pytest.mark.parametrize(
    ("status", "alerts", "logado", "level", "title", "text"),
    [
        (
            "success",
            0,
            False,
            "ok",
            "Processo concluído",
            "Gravação concluída com sucesso!\n\nItens arquivados: 5\nErros encontrados: 2",
        ),
        (
            "success",
            1,
            False,
            "alerta",
            "Processo concluído",
            "Gravação concluída com sucesso!\n\nItens arquivados: 5\nErros encontrados: 2",
        ),
        (
            "no_work",
            0,
            False,
            "info",
            "Sem pendências",
            "Não há nenhuma pasta ou arquivo pendente na planilha com status 'Processar' ou 'AutoLogagem'.",
        ),
        (
            "no_work",
            0,
            True,
            "info",
            "Sem pendências",
            "Não há nenhuma pasta ou arquivo pendente na planilha com status "
            "'Processar', 'AutoLogagem' ou 'Logado'.",
        ),
        (
            "stopped",
            0,
            False,
            "parado",
            "Gravação parada",
            "A gravação foi parada a pedido.\n\nItens arquivados: 5\nErros encontrados: 2",
        ),
        (
            "critical_error",
            0,
            False,
            "erro",
            "Erro crítico",
            "Ocorreu um erro impeditivo no processo.\n\nItens salvos com sucesso: 5\nItens com erro: 2",
        ),
        (
            "qualquer_outro",
            3,
            False,
            "erro",
            "Erro crítico",
            "Ocorreu um erro impeditivo no processo.\n\nItens salvos com sucesso: 5\nItens com erro: 2",
        ),
    ],
)
def test_resultado_final_por_status(
    status: str, alerts: int, logado: bool, level: str, title: str, text: str
) -> None:
    before = dataclasses.replace(
        in_item(),
        alert_count=alerts,
        success_count=40,  # a contagem da tela não entra no resultado: valem os números do payload
        stop_requested=True,
        stop_text="Vai parar depois deste item.",
        waiting={"variant": "idle"},
        step="conclusao",
    )
    data = {"success_count": 5, "error_count": 2, "status": status}
    after = apply(before, "FINISHED", data, logado=logado)
    assert after.result == {
        "status": status,
        "level": level,
        "title": title,
        "text": text,
        "success_count": 5,
        "error_count": 2,
        "finished_at": "2026-11-28T21:00:07",
        "mode": "live",
    }
    assert (after.phase, after.item_active, after.stop_requested, after.stop_text) == (
        "idle",
        False,
        False,
        "",
    )
    assert after.waiting is None and after.active is True  # a marca só sai no fim da thread
    assert after.status_text == "Processamento finalizado."
    assert after.item_title == "Item Atual: Nenhum em execução"
    assert after.step_failed == ("conclusao" if status == "critical_error" else "")


def test_erro_critico_marca_o_passo_em_andamento() -> None:
    connecting = begin_run(FlowState(), "live", "PRODUÇÃO/LIVE", False, NOW)
    failed = apply(connecting, "FINISHED", {"status": "critical_error", "error_count": 1})
    assert (failed.step, failed.step_failed) == ("conexao", "conexao")
    no_step = apply(FlowState(), "FINISHED", {"status": "critical_error"})
    assert no_step.step_failed == ""
    stopped = apply(dataclasses.replace(in_item(), step="gravando"), "FINISHED", {"status": "stopped"})
    assert stopped.step_failed == ""


def test_resultado_some_no_inicio_seguinte() -> None:
    finished = end_run(apply(running(), "FINISHED", {"status": "success"}))
    assert finished.result is not None
    assert begin_run(finished, "live", "PRODUÇÃO/LIVE", False, NOW).result is None

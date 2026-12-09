"""Golden do P5, simulação (dry-run) e rastreador: retornos mock, 11 passos de 0,5 s e o mesmo snapshot."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from storio_archiver.p5.tracker import P5Tracker

from .p5_support import (
    call,
    compare,
    events_of,
    ref,
    run_legacy,
    scenario,
    sleeps_of,
    ssh_config,
    step_results,
)

GIB = 1024**3
PLAN = "10002"
FLUXO = [
    call("check_connection"),
    call("convert_path", "Y:\\01_CLIENTE\\260922 PROJETO"),
    call("check_tape_space", PLAN, 3 * GIB),
    call("archive_folder", PLAN, "localhost", ref(1)),
    call("monitor_job", ref(3, 1), 3 * GIB, 250, 120.0, 0.05, callback=True),
    call("close"),
]
BATCH = call("run_commands", ["srvinfo address"])


def _sim(steps: list[dict[str, Any]], **extra: Any) -> dict[str, Any]:
    """Monta um cenário em simulação (nenhuma resposta roteirizada: nada pode chegar ao transporte)."""
    return scenario(steps, [], dry_run=True, **extra)


def _mon(total: Any, files: Any, speed: Any, overhead: Any, callback: Any = True) -> dict[str, Any]:
    """Monta a chamada do monitor simulado para o job "99999"."""
    return call("monitor_job", "99999", total, files, speed, overhead, callback=callback)


CASOS: dict[str, dict[str, Any]] = {
    # --- Simulação: nada é enviado, os retornos são os mock e o monitor dá 11 passos de 0,5 s ---
    "simulacao_fluxo_completo": _sim(FLUXO),
    "simulacao_fluxo_completo_em_ssh": _sim(FLUXO, config=ssh_config()),
    "simulacao_dois_itens_no_mesmo_cliente": _sim(FLUXO[:-1] + FLUXO[1:]),
    "simulacao_sem_callback": _sim([_mon(GIB, 10, 120.0, 0.05, callback=None)]),
    "simulacao_callback_que_levanta": _sim([_mon(GIB, 10, 120.0, 0.05, callback="raise")]),
    "simulacao_velocidade_zero_divide_por_zero": _sim([_mon(GIB, 10, 0, 0.05)]),
    "simulacao_velocidade_zero_ponto_zero": _sim([_mon(GIB, 10, 0.0, 0.05)]),
    "simulacao_total_zero_e_sem_arquivos": _sim([_mon(0, 0, 120.0, 0.05)]),
    "simulacao_job_grande": _sim([_mon(900 * GIB, 250000, 160.5, 0.08)]),
    "simulacao_velocidade_inteira": _sim([_mon(GIB, 1, 120, 1)]),
    "simulacao_fita_com_zero_bytes": _sim([call("check_tape_space", "10005", 0)]),
    "simulacao_fita_com_plano_vazio": _sim([call("check_tape_space", "", 1536 * 1024 * 1024)]),
    "simulacao_submissao_nao_muda_a_acao": _sim(
        [
            call("check_tape_space", PLAN, GIB),
            call("archive_folder", PLAN, "localhost", "/Volumes/acervo/a b/"),
        ]
    ),
    "simulacao_lote_direto": _sim([BATCH, call("run_commands", []), call("run_commands", ["a", "b"])]),
    "simulacao_prefixo_acumula": _sim([call("check_connection"), BATCH, BATCH, BATCH]),
    "simulacao_historico_de_30": _sim([call("run_commands", [f"comando {n}"]) for n in range(35)]),
    "simulacao_close_sem_conexao": _sim([call("close"), call("close")]),
    # --- Rastreador: estado inicial, histórico, job ativo e ação ---
    "rastreador_sem_nenhuma_chamada": scenario([], []),
    "rastreador_snapshot_inicial": scenario([call("tracker.get_snapshot")], []),
    "rastreador_sucesso_e_erro": scenario(
        [BATCH, BATCH, BATCH], ["% um\n", {"exit": 1, "stderr": "falhou"}, ""]
    ),
    "rastreador_historico_real_de_30": scenario(
        [call("run_commands", [f"comando {n}"]) for n in range(33)], [f"resposta {n}\n" for n in range(33)]
    ),
    "rastreador_chamadas_diretas": scenario(
        [
            call("tracker.set_action", "Consultando catálogo P5 para 3 item(ns)"),
            call("tracker.record_execution", ["a", "b"], True, "saída", "Ação própria"),
            call("tracker.record_execution", ["c"], False, "erro", ""),
            call("tracker.record_execution", [], True, ""),
            call("tracker.update_job", "777", "running", 42.25, 88.5, "A001"),
            call("tracker.update_job", "777", "running", 7),
            call("tracker.get_snapshot"),
            call("tracker.clear_job"),
            call("tracker.get_snapshot"),
        ],
        [],
    ),
    "rastreador_acao_do_fluxo_real": scenario(
        [
            call("check_connection"),
            call("check_tape_space", PLAN, GIB),
            call("archive_folder", PLAN, "x", "/a/b"),
        ],
        ["% 203.0.113.9\n", "% pool1 1 LTO Archive A001 0 0\n", "% 12345\n"],
    ),
}


@pytest.fixture(scope="module")
def legado(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """Roda todos os cenários deste arquivo no legado, uma vez, em um subprocesso isolado."""
    base: Path = tmp_path_factory.mktemp("p5_simulacao")
    return run_legacy(base, CASOS)


@pytest.mark.parametrize("nome", sorted(CASOS))
def test_simulacao_e_rastreador_iguais_ao_legado(nome: str, legado: dict[str, Any]) -> None:
    """Retornos, mensagens, esperas, progresso, estados e snapshot do rastreador iguais ao legado."""
    run = compare(legado, nome, CASOS[nome])
    assert run.result["responses_used"] == len(CASOS[nome]["responses"])


def _transport_events(result: dict[str, Any]) -> list[dict[str, Any]]:
    """Devolve os eventos de transporte (nsdchat local ou SSH) de um relato."""
    return events_of(result, "local.run") + events_of(result, "ssh.")


def test_simulacao_nao_fala_com_o_p5(legado: dict[str, Any]) -> None:
    """Em simulação nenhum lote chega ao transporte, nem em modo SSH, e os retornos são os mock."""
    for nome in ("simulacao_fluxo_completo", "simulacao_fluxo_completo_em_ssh"):
        result = legado["results"][nome]
        assert not _transport_events(result), nome
        assert step_results(result) == [
            True,
            "/Volumes/acervo/01_CLIENTE/260922 PROJETO",
            [True, "Fita online e espaço suficiente (Simulado)."],
            [True, "99999"],
            [True, "Concluido"],
            None,
        ], nome
        assert (
            result["steps"][-1]["job_state"] == "Concluído"
            and result["steps"][-1]["ssh_state"] == "Desconectado"
        )
    batch = step_results(legado["results"]["simulacao_lote_direto"])
    assert batch == [[True, "Mock output for dry run"]] * 3


def test_monitor_simulado_tem_11_passos_de_meio_segundo(legado: dict[str, Any]) -> None:
    """O monitor simulado avisa 0, 10, ..., 100 % com 0,5 s entre os passos e velocidade só no meio."""
    result = legado["results"]["simulacao_fluxo_completo"]
    assert sleeps_of(result) == [0.5] * 11
    payloads = [event["payload"] for event in events_of(result, "progress")]
    assert [payload["pct"] for payload in payloads] == list(range(0, 101, 10))
    assert [payload["speed"] for payload in payloads] == [0.0] + [120.0] * 9 + [0.0]
    assert {payload["status"] for payload in payloads} == {"running"}
    assert {payload["job_id"] for payload in payloads} == {"99999"}
    assert len(events_of(result, "clock.time")) == 12


def test_esquisitices_do_rastreador_em_simulacao(legado: dict[str, Any]) -> None:
    """Preservado: "[Simulação]" acumula a cada lote e a submissão simulada não troca a ação."""
    steps = legado["results"]["simulacao_prefixo_acumula"]["steps"]
    action = "Validando conectividade com o servidor P5"
    assert [step["snapshot"]["current_action"] for step in steps] == [
        action,
        "[Simulação] " + action,
        "[Simulação] [Simulação] " + action,
        "[Simulação] [Simulação] [Simulação] " + action,
    ]
    submit = legado["results"]["simulacao_submissao_nao_muda_a_acao"]["steps"]
    assert submit[1]["snapshot"]["current_action"] == "Validando fita e espaço em disco no Plano 10002"
    history = legado["results"]["simulacao_historico_de_30"]["steps"][-1]["snapshot"]
    assert history["history_count"] == 30 and len(history["history"]) == 30
    assert history["history"][0]["commands"] == ["comando 34"]
    assert history["history"][-1]["commands"] == ["comando 5"]
    assert history["last_status"] == "Sucesso" and history["last_output"] == "Mock output for dry run"


def test_velocidade_zero_em_simulacao(legado: dict[str, Any]) -> None:
    """Preservado: write_speed_mb=0 em simulação levanta ZeroDivisionError antes do primeiro passo."""
    result = legado["results"]["simulacao_velocidade_zero_divide_por_zero"]
    assert step_results(result) == ["ZeroDivisionError: division by zero"]
    assert sleeps_of(result) == [] and not events_of(result, "progress")
    assert result["steps"][0]["job_state"] == "Monitorando Gravação"


def test_estado_inicial_do_rastreador(legado: dict[str, Any]) -> None:
    """O rastreador novo nasce com os valores que a classe do legado tem ao ser importada."""
    pristine = legado["pristine"]
    assert pristine == {
        "current_action": "Ocioso (Aguardando tarefas)",
        "active_job_id": None,
        "active_job_info": {},
        "last_commands": [],
        "last_command_time": "",
        "last_output": "",
        "last_status": "OK",
        "history": [],
    }
    snapshot = P5Tracker().get_snapshot()
    assert snapshot.pop("history_count") == 0
    assert snapshot == pristine
    (legacy_snapshot,) = step_results(legado["results"]["rastreador_snapshot_inicial"])
    assert legacy_snapshot == {**pristine, "history_count": 0}


def test_rastreador_guarda_sucesso_e_erro(legado: dict[str, Any]) -> None:
    """Cada lote real entra no topo do histórico com a hora do relógio, o status e a saída limpa."""
    steps = legado["results"]["rastreador_sucesso_e_erro"]["steps"]
    assert [step["snapshot"]["last_status"] for step in steps] == ["Sucesso", "Erro", "Sucesso"]
    assert [step["snapshot"]["last_output"] for step in steps] == ["um", "falhou", ""]
    last = steps[-1]["snapshot"]
    assert [entry["success"] for entry in last["history"]] == [True, False, True]
    assert last["last_command_time"] == "05-01-2026 21:00:00" and last["last_commands"] == ["srvinfo address"]
    real = legado["results"]["rastreador_historico_real_de_30"]["steps"][-1]["snapshot"]
    assert real["history_count"] == 30 and real["history"][-1]["output"] == "resposta 3"

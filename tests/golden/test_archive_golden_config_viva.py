"""Golden da configuração VIVA: mudar agendador, horários e Processar Logado com o fluxo em andamento.

O legado relê `config.SCHEDULER_ENABLED/START/END` e `config.PROCESSAR_LOGADO` a cada uso; o app novo
chama `deps.store.current()` nos mesmos pontos. Aqui a configuração muda NO MEIO do fluxo, por gatilho
(no N-ésimo evento, espera ou chamada), igual nos dois lados, e a lista inteira precisa continuar
idêntica. Além dos cenários com nome, uma varredura troca a configuração em CADA evento de um cenário
base: qualquer ponto de leitura esquecido ou a mais aparece como diferença.
"""

from __future__ import annotations

from typing import Any

import pytest

from .archive_support import (
    END_OF_SCRIPT,
    RETURNED,
    at,
    compare,
    merged_config,
    run_legacy,
    run_new,
    scenario,
)
from .harness import create_sandbox

ALFA = "Y:\\PROJETOS\\260101_ALFA"
BETA = "Y:\\PROJETOS\\260102 BETA com espaço"
GAMA = "Y:\\PROJETOS\\260103_GAMA_ação"
CONFIG_INI = "[P5]\nip = 203.0.113.9\n"
NOITE = {"scheduler_enabled": True, "scheduler_start": "21:00", "scheduler_end": "06:00"}
TRES_ITENS = [[ALFA, "Processar", ""], [BETA, "AutoLogagem", ""], [GAMA, "Processar", ""]]
DOIS_COM_LOGADO = [[ALFA, "Processar", ""], [BETA, "Logado", ""]]

CASOS: dict[str, dict[str, Any]] = {
    "desligar_o_agendador_durante_a_espera": scenario(
        config=NOITE,
        start="12:00:00",
        grid=TRES_ITENS,
        triggers=[at("sleep", 2, set={"scheduler_enabled": False})],
    ),
    "mudar_o_inicio_durante_a_espera": scenario(
        config=NOITE,
        start="12:00:00",
        grid=TRES_ITENS,
        end_at_sleep=4,
        triggers=[at("sleep", 2, set={"scheduler_start": "11:00"})],
    ),
    "mudar_a_janela_durante_a_espera_sem_entrar": scenario(
        config=NOITE,
        start="12:00:00",
        grid=TRES_ITENS,
        end_at_sleep=4,
        triggers=[at("sleep", 2, set={"scheduler_start": "13:00", "scheduler_end": "14:00"})],
    ),
    "mudar_o_fim_no_meio_do_lote": scenario(
        config=NOITE,
        start="22:00:00",
        grid=TRES_ITENS,
        end_at_sleep=2,
        triggers=[at("event.ITEM_COMPLETE", 1, set={"scheduler_start": "23:30", "scheduler_end": "22:00"})],
    ),
    "ligar_o_agendador_no_meio_do_lote": scenario(
        config={**NOITE, "scheduler_enabled": False},
        start="12:00:00",
        grid=TRES_ITENS,
        end_at_sleep=2,
        triggers=[at("event.ITEM_COMPLETE", 1, set={"scheduler_enabled": True})],
    ),
    "desligar_o_agendador_no_meio_do_lote": scenario(
        config=NOITE,
        start="22:00:00",
        grid=TRES_ITENS,
        triggers=[at("event.ITEM_COMPLETE", 2, set={"scheduler_enabled": False})],
    ),
    "desligar_o_agendador_durante_a_espera_de_300s": scenario(
        config=NOITE,
        start="22:00:00",
        grid=[[ALFA, "Concluido", "1"]],
        triggers=[at("sleep", 2, set={"scheduler_enabled": False})],
    ),
    "desligar_o_agendador_na_falha_de_conexao": scenario(
        config=NOITE,
        start="22:00:00",
        grid=TRES_ITENS,
        script={"writer.check_connection": {"*": False}},
        triggers=[at("writer.check_connection", 2, set={"scheduler_enabled": False})],
    ),
    "processar_logado_desligado_no_meio_do_lote": scenario(
        config={"processar_logado": True},
        grid=DOIS_COM_LOGADO,
        triggers=[at("event.ITEM_COMPLETE", 1, set={"processar_logado": False})],
    ),
    "processar_logado_ligado_no_meio_do_lote": scenario(
        grid=TRES_ITENS,
        triggers=[at("event.ITEM_COMPLETE", 1, set={"processar_logado": True}, grid=[[3, "Logado"]])],
    ),
    "processar_logado_ligado_entre_a_leitura_e_o_filtro": scenario(
        grid=DOIS_COM_LOGADO,
        triggers=[at("reader.validate_data", 1, set={"processar_logado": True})],
    ),
    "processar_logado_ligado_entre_ciclos": scenario(
        config=NOITE,
        start="22:00:00",
        grid=DOIS_COM_LOGADO,
        end_at_sleep=3,
        triggers=[at("sleep", 1, set={"processar_logado": True})],
    ),
    "status_editado_na_planilha_no_meio_do_lote": scenario(
        grid=TRES_ITENS,
        triggers=[at("event.ITEM_COMPLETE", 1, grid=[[3, "Cancelado"], [4, " processar"]])],
    ),
}
NOMES = sorted(CASOS)

# Varredura: a mesma troca de configuração aplicada em cada evento, espera e chamada de um cenário base.
BASES: dict[str, dict[str, Any]] = {
    "noite": scenario(config=NOITE, start="20:59:52", grid=DOIS_COM_LOGADO, end_at_sleep=5),
    "pausa": scenario(config=NOITE, start="05:58:30", grid=TRES_ITENS, end_at_sleep=3),
    "direto": scenario(config={"processar_logado": True}, grid=DOIS_COM_LOGADO),
}
TROCAS: dict[str, dict[str, Any]] = {
    "desliga": {"scheduler_enabled": False},
    "liga": {"scheduler_enabled": True},
    "janela_fechada": {"scheduler_start": "09:00", "scheduler_end": "10:00"},
    "janela_aberta": {"scheduler_start": "00:00", "scheduler_end": "23:59"},
    "logado": {"processar_logado": True},
    "sem_logado": {"processar_logado": False},
}
PONTOS = ("event", "sleep", "reader", "writer")


def sweep_scenarios(base_name: str) -> dict[str, dict[str, Any]]:
    """Gera a varredura de uma base: cada troca aplicada em cada ocorrência de cada tipo de ponto."""
    generated: dict[str, dict[str, Any]] = {}
    base = BASES[base_name]
    entries = run_new(base).report["entries"]
    totals = {kind: sum(1 for entry in entries if entry[0] == kind) for kind in PONTOS}
    config = merged_config(base)
    for change_name, change in TROCAS.items():
        if all(config[key] == value for key, value in change.items()):
            continue  # a troca não muda nada nesta base
        for kind in PONTOS:
            for count in range(1, totals[kind] + 1):
                data = scenario(**{**base, "triggers": [at(kind, count, set=change)]})
                if data["end_at_sleep"] is None:
                    data["end_at_sleep"] = 6  # ligar o agendador pode tornar o fluxo sem fim
                generated[f"{base_name}/{change_name}/{kind}{count}"] = data
    return generated


@pytest.fixture(scope="module")
def legacy(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """Roda os cenários com nome no legado, em UM subprocesso isolado."""
    sandbox = create_sandbox(tmp_path_factory.mktemp("archive_config_viva"), config_ini=CONFIG_INI)
    return run_legacy(sandbox, "legacy_flow_batch", CASOS)


@pytest.mark.parametrize("name", NOMES)
def test_mudanca_ao_vivo_igual_ao_legado(legacy: dict[str, Any], name: str) -> None:
    """Com a configuração mudando no meio, legado e novo seguem com a mesma lista de registros."""
    run = compare(legacy, name, CASOS[name])
    assert len(run.of("gatilho")) == len(CASOS[name]["triggers"]), "o gatilho do cenário não disparou"


def test_desligar_o_agendador_na_espera_libera_no_ciclo_seguinte_de_5s(legacy: dict[str, Any]) -> None:
    """Desligar o agendador durante a espera libera o fluxo ao fim daqueles 5 s, sem log de retomada."""
    name = "desligar_o_agendador_durante_a_espera"
    run = compare(legacy, name, CASOS[name])
    assert [entry[1] for entry in run.of("sleep")] == [5, 5]
    assert [e for e in run.of("log") if e[2].startswith("Horário de agendamento alcançado")] == []
    assert run.report["outcome"] == RETURNED
    finished = run.events("FINISHED")[0][1]
    assert finished == {"success_count": 3, "error_count": 0, "status": "success"}
    assert run.by_code("SCHED-DISABLED"), "o app novo registra em DEBUG que a espera acabou por desligamento"


def test_mudar_o_horario_muda_a_janela_em_andamento(legacy: dict[str, Any]) -> None:
    """Trocar o início durante a espera faz a janela nova valer na checagem seguinte (5 s depois)."""
    name = "mudar_o_inicio_durante_a_espera"
    run = compare(legacy, name, CASOS[name])
    assert [entry[1] for entry in run.of("sleep")] == [5, 5, 300, 300]
    retomada = [entry for entry in run.of("log") if entry[2].startswith("Horário de agendamento alcançado")]
    assert [entry[3] for entry in retomada] == [
        "Horário atual (12:00:10) - Janela configurada: 11:00 às 06:00"
    ]
    waiting = [payload for _type, payload in run.events("WAITING_SCHEDULE")]
    assert [payload["start"] for payload in waiting] == ["21:00", "21:00", "11:00", "11:00"]
    outro = "mudar_a_janela_durante_a_espera_sem_entrar"
    run = compare(legacy, outro, CASOS[outro])
    waiting = [payload for _type, payload in run.events("WAITING_SCHEDULE")]
    assert [payload["start"] + "-" + payload["end"] for payload in waiting] == ["21:00-06:00"] * 2 + [
        "13:00-14:00"
    ] * 2
    assert run.report["outcome"] == END_OF_SCRIPT


def test_processar_logado_no_meio_do_lote_afeta_a_revalidacao_do_item_seguinte(
    legacy: dict[str, Any],
) -> None:
    """Alternar Processar Logado depois do item 1 muda a decisão da revalidação do item 2."""
    name = "processar_logado_desligado_no_meio_do_lote"
    run = compare(legacy, name, CASOS[name])
    assert [payload["status"] for _type, payload in run.events("ITEM_COMPLETE")] == ["Concluido", "Logado"]
    assert run.events("FINISHED")[0][1] == {"success_count": 1, "error_count": 0, "status": "success"}
    name = "processar_logado_ligado_no_meio_do_lote"
    run = compare(legacy, name, CASOS[name])
    # A linha 3 virou "Logado" na planilha depois do item 1; com Processar Logado ligado ela segue.
    assert [payload["status"] for _type, payload in run.events("ITEM_COMPLETE")] == ["Concluido"] * 3


def test_mudanca_de_agendador_no_meio_do_lote(legacy: dict[str, Any]) -> None:
    """Ligar o agendador (fora da janela) pausa o lote no item seguinte; desligar encerra com FINISHED."""
    name = "ligar_o_agendador_no_meio_do_lote"
    run = compare(legacy, name, CASOS[name])
    assert [payload["index"] for _type, payload in run.events("START_ITEM")] == [1]
    flags = [
        sorted(set(payload) - {"start", "end", "now", "active"})
        for _type, payload in run.events("WAITING_SCHEDULE")
    ]
    assert flags == [["paused_in_loop"], [], []]
    name = "desligar_o_agendador_no_meio_do_lote"
    run = compare(legacy, name, CASOS[name])
    assert run.events("WAITING_SCHEDULE") == []
    assert run.events("FINISHED")[0][1]["status"] == "success" and run.of("sleep") == []


@pytest.mark.parametrize("base_name", sorted(BASES))
def test_varredura_troca_a_configuracao_em_cada_ponto(
    tmp_path_factory: pytest.TempPathFactory, base_name: str
) -> None:
    """A mesma troca aplicada em cada evento, espera e chamada dá a mesma lista no legado e no novo."""
    scenarios = sweep_scenarios(base_name)
    assert len(scenarios) > 200
    sandbox = create_sandbox(tmp_path_factory.mktemp("archive_varredura"), config_ini=CONFIG_INI)
    legacy = run_legacy(sandbox, "legacy_flow_batch", scenarios)
    outcomes = set()
    for name, data in scenarios.items():
        run = compare(legacy, name, data)
        assert len(run.of("gatilho")) == 1, name
        outcomes.add(run.report["outcome"])
    assert outcomes <= {RETURNED, END_OF_SCRIPT}

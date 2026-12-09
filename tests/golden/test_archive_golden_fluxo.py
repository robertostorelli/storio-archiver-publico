"""Golden do fluxo de gravação SEM agendador: main.run_backup_flow do legado x archive.run_backup_flow.

Cada cenário roda duas vezes, nas duas formas de o legado não esperar a janela: com `ignore_schedule`
(agendador ligado e hora FORA da janela, para provar que ele é mesmo ignorado) e com o agendador
desligado. A comparação é da lista inteira: eventos (payload e ordem das chaves), criação e chamadas do
leitor e do cliente P5 (método, argumentos posicionais e nomeados), esperas, leituras da hora e linhas
de log herdadas (nível, mensagem e detalhe).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from .archive_support import (
    END_OF_SCRIPT,
    P5_PASSWORD,
    RETURNED,
    at,
    compare,
    run_legacy,
    scenario,
    secrets_in,
)
from .harness import create_sandbox

ALFA = "Y:\\PROJETOS\\260101_ALFA"
BETA = "Y:\\PROJETOS\\260102 BETA com espaço"
GAMA = "Y:\\PROJETOS\\260103_GAMA_ação"
DELTA = "\\\\servidor\\compartilhado\\260104_DELTA"
CONFIG_INI = "[P5]\nip = 203.0.113.9\n"
UM_ITEM = [[ALFA, "Processar", ""]]
TRES_ITENS = [[ALFA, "Processar", ""], [BETA, "AutoLogagem", ""], [GAMA, "Processar", ""]]
MISTURADA = [
    [ALFA, " processar ", ""],
    [BETA, "Concluido", "7"],
    [GAMA, "AUTOLOGAGEM", ""],
    [DELTA, "Logado", ""],
    ["Y:\\PROJETOS\\X", "Erro", ""],
    ["Y:\\PROJETOS\\Z", "", ""],
]
CAMINHOS_RUINS = [
    [None, "Processar", ""],
    ["", "Processar", ""],
    ["  ", "Processar", ""],
    ["NaN", "Processar", ""],
    ["none", "Processar", ""],
    ["NULL", "Processar", ""],
    [" '' ", "Processar", ""],
    ['"' + ALFA + '"', "Processar", ""],
    [" '" + BETA + "' ", "Processar", ""],
]
FALHA_AWSOCK = f"nsdchat -s awsock://operador:{P5_PASSWORD}@203.0.113.9 recusou a submissão"
PROGRESSOS = [
    {"status": "waiting", "pct": 0, "elapsed": 0, "eta": 500, "speed": 0.0},
    {"status": "running", "pct": 37.5, "elapsed": 120, "eta": 200, "speed": 118.4, "volume": "LTO001"},
    {"status": "completed", "pct": 100, "elapsed": 320, "eta": 0, "speed": 0.0},
]

# nome -> (trocas do cenário, status esperado do FINISHED ou None quando o fluxo não chega lá).
BASE: dict[str, tuple[dict[str, Any], str | None]] = {
    "sucesso_um_item": ({"grid": UM_ITEM}, "success"),
    "sucesso_varios_itens": ({"grid": TRES_ITENS}, "success"),
    "status_misturados": ({"grid": MISTURADA}, "success"),
    "status_misturados_processar_logado": (
        {"grid": MISTURADA, "config": {"processar_logado": True}},
        "success",
    ),
    "nenhum_pendente": ({"grid": [[ALFA, "Concluido", "1"], [BETA, "Erro", ""]]}, "no_work"),
    "planilha_sem_linhas": ({"grid": []}, "no_work"),
    "falha_de_conexao": (
        {"grid": UM_ITEM, "script": {"writer.check_connection": {"1": False}}},
        "critical_error",
    ),
    "falha_de_conexao_em_simulacao": (
        {"grid": UM_ITEM, "dry_run": True, "script": {"writer.check_connection": {"1": False}}},
        "success",
    ),
    "falha_de_conexao_em_simulacao_com_escrita": (
        {
            "grid": UM_ITEM,
            "dry_run": True,
            "sheet_write": True,
            "script": {"writer.check_connection": {"1": False}},
        },
        "success",
    ),
    "planilha_none": ({"grid": UM_ITEM, "script": {"reader.read_data": {"1": "none"}}}, "critical_error"),
    "planilha_invalida": (
        {"grid": UM_ITEM, "script": {"reader.validate_data": {"1": False}}},
        "critical_error",
    ),
    "planilha_com_uma_coluna": (
        {"script": {"reader.read_data": {"1": {"grid": [[ALFA]], "header": ["Caminho"]}}}},
        None,
    ),
    "indice_fora_do_padrao": (
        {"grid": TRES_ITENS, "script": {"reader.read_data": {"1": {"index": [7, 3, 40]}}}},
        "success",
    ),
    "caminhos_vazios_e_com_aspas": ({"grid": CAMINHOS_RUINS}, "success"),
    "status_alterado_ao_vivo": (
        {
            "grid": TRES_ITENS,
            "script": {"reader.get_status_of_row": {"1": "Concluido", "2": " Pausa ", "3": "PROCESSAR "}},
        },
        "success",
    ),
    "status_vivo_logado_sem_processar_logado": (
        {"grid": UM_ITEM, "script": {"reader.get_status_of_row": {"1": "Logado"}}},
        "success",
    ),
    "status_vivo_logado_com_processar_logado": (
        {
            "grid": UM_ITEM,
            "config": {"processar_logado": True},
            "script": {"reader.get_status_of_row": {"1": " LOGADO"}},
        },
        "success",
    ),
    "status_vivo_none_e_vazio": (
        {"grid": TRES_ITENS, "script": {"reader.get_status_of_row": {"1": None, "2": "", "3": "   "}}},
        "success",
    ),
    "status_vivo_nao_e_texto": ({"grid": UM_ITEM, "script": {"reader.get_status_of_row": {"1": 7}}}, None),
    "falha_local": (
        {
            "grid": TRES_ITENS,
            "script": {"local.info": {"2": {"result": [False, 0, 0, "Caminho local sumiu."], "ticks": []}}},
        },
        "success",
    ),
    "falha_de_espaco": (
        {
            "grid": TRES_ITENS,
            "script": {"writer.check_tape_space": {"1": [False, "Espaço insuficiente no pool"]}},
        },
        "success",
    ),
    "falha_de_submissao": (
        {"grid": TRES_ITENS, "script": {"writer.archive_folder": {"2": [False, "P5 não devolveu Job ID"]}}},
        "success",
    ),
    "falha_de_submissao_com_senha_no_erro": (
        {"grid": UM_ITEM, "script": {"writer.archive_folder": {"1": [False, FALHA_AWSOCK]}}},
        "success",
    ),
    "monitor_falho": (
        {"grid": TRES_ITENS, "script": {"writer.monitor_job": {"1": {"result": [False, "Erro"]}}}},
        "success",
    ),
    "monitor_estado_nao_identificado": (
        {
            "grid": UM_ITEM,
            "script": {"writer.monitor_job": {"1": {"result": [False, "Estado não identificado"]}}},
        },
        "success",
    ),
    "concluido_com_alerta": (
        {
            "grid": TRES_ITENS,
            "script": {"writer.monitor_job": {"2": {"result": [True, "Concluido com Alerta"]}}},
        },
        "success",
    ),
    "varios_progressos": (
        {"grid": UM_ITEM, "script": {"writer.monitor_job": {"1": {"progress": PROGRESSOS, "took": 320}}}},
        "success",
    ),
    "monitor_sem_progresso": (
        {"grid": UM_ITEM, "script": {"writer.monitor_job": {"1": {"progress": []}}}},
        "success",
    ),
    "update_status_falhando": (
        {"grid": TRES_ITENS, "script": {"reader.update_status": {"*": False}}},
        "success",
    ),
    "update_job_id_falhando": (
        {"grid": UM_ITEM, "script": {"reader.update_job_id": {"*": False}}},
        "success",
    ),
    "simulacao_sem_escrita": ({"grid": TRES_ITENS, "dry_run": True}, "success"),
    "simulacao_sem_escrita_com_erros": (
        {
            "grid": CAMINHOS_RUINS[:2] + TRES_ITENS,
            "dry_run": True,
            "script": {"writer.archive_folder": {"1": [False, "falhou"]}},
        },
        "success",
    ),
    "simulacao_com_escrita": ({"grid": TRES_ITENS, "dry_run": True, "sheet_write": True}, "success"),
    "producao_com_sheet_write_ligado": ({"grid": UM_ITEM, "sheet_write": True}, "success"),
    "ssh_como_root": (
        {
            "grid": UM_ITEM,
            "config": {"use_ssh": True},
            "ssh_state": ["Conectado (ROOT)", "CONNECTED_ROOT"],
        },
        "success",
    ),
    "credenciais_configuradas": (
        {"grid": UM_ITEM, "config": {"google_creds_path": "C:\\Storio\\dados\\chave-sintetica.json"}},
        "success",
    ),
    "leitura_da_planilha_levanta": (
        {"grid": UM_ITEM, "script": {"reader.read_data": {"1": {"raise": "RuntimeError: API fora do ar"}}}},
        None,
    ),
    "revalidacao_levanta": (
        {"grid": UM_ITEM, "script": {"reader.get_status_of_row": {"1": {"raise": "OSError: rede caiu"}}}},
        None,
    ),
    "monitor_levanta": (
        {
            "grid": UM_ITEM,
            "script": {"writer.monitor_job": {"1": {"raise": "ValueError: resposta estranha"}}},
        },
        None,
    ),
    "fechamento_do_cliente_levanta": (
        {"grid": UM_ITEM, "script": {"writer.close": {"1": {"raise": "OSError: falha ao fechar"}}}},
        "success",
    ),
    "callback_de_evento_levanta": (
        {"grid": UM_ITEM, "triggers": [at("event.START_ITEM", 1, **{"raise": "RuntimeError: tela caiu"})]},
        None,
    ),
    "criar_leitor_levanta": (
        {"grid": UM_ITEM, "triggers": [at("new.reader", 1, **{"raise": "RuntimeError: sem credencial"})]},
        None,
    ),
    "criar_cliente_p5_levanta": (
        {"grid": UM_ITEM, "triggers": [at("new.writer", 1, **{"raise": "RuntimeError: nsdchat ausente"})]},
        None,
    ),
    "cliente_p5_real_em_simulacao": ({"grid": TRES_ITENS, "dry_run": True, "writer": "real"}, "success"),
    "cliente_p5_real_em_simulacao_com_escrita": (
        {"grid": UM_ITEM, "dry_run": True, "sheet_write": True, "writer": "real"},
        "success",
    ),
    "cliente_p5_real_ssh_em_simulacao": (
        {"grid": [[DELTA, "Processar", ""]], "dry_run": True, "writer": "real", "config": {"use_ssh": True}},
        "success",
    ),
}
# Cenários que usam a leitura local DE VERDADE; "@pasta" e "@ausente" viram caminhos do teste.
COM_DISCO: dict[str, tuple[dict[str, Any], str | None]] = {
    "disco_pasta_real": (
        {"grid": [["@pasta", "Processar", ""]], "local": "real", "time_step": 0.4},
        "success",
    ),
    "disco_pasta_ausente_em_producao": (
        {"grid": [["@ausente", "Processar", ""]], "local": "real"},
        "success",
    ),
    "disco_pasta_ausente_em_simulacao": (
        {"grid": [["@ausente", "Processar", ""]], "local": "real", "dry_run": True},
        "success",
    ),
    "disco_tudo_real_em_simulacao": (
        {
            "grid": [["@pasta", "Processar", ""], ["@ausente", "AutoLogagem", ""]],
            "local": "real",
            "writer": "real",
            "dry_run": True,
        },
        "success",
    ),
}
FORMAS = ("ignorado", "desligado")
NOMES = sorted(f"{name}/{forma}" for name in (*BASE, *COM_DISCO) for forma in FORMAS)


def sem_agendador(changes: dict[str, Any], forma: str) -> dict[str, Any]:
    """Monta o cenário em uma das duas formas sem espera: agendador ignorado (fora da janela) ou desligado."""
    config = dict(changes.get("config", {}))
    config["scheduler_enabled"] = forma == "ignorado"
    return scenario(
        **{**changes, "config": config, "ignore_schedule": forma == "ignorado", "start": "12:00:00"}
    )


def com_caminhos(changes: dict[str, Any], folder: Path, missing: Path) -> dict[str, Any]:
    """Troca "@pasta" e "@ausente" da grade pelos caminhos de verdade do teste."""
    names = {"@pasta": str(folder), "@ausente": str(missing)}
    grid = [[names.get(cell, cell) for cell in row] for row in changes["grid"]]
    return {**changes, "grid": grid}


def make_tree(root: Path) -> Path:
    """Cria uma pasta pequena com subpastas e arquivos de tamanhos conhecidos."""
    folder = root / "260110_PASTA real"
    (folder / "sub" / "mais fundo").mkdir(parents=True)
    (folder / "vazia").mkdir()
    for name, size in (("a.mov", 1500), ("b.wav", 0), ("sub/c ação.mxf", 4096), ("sub/mais fundo/d.txt", 7)):
        (folder / name).write_bytes(b"x" * size)
    return folder


@pytest.fixture(scope="module")
def golden(tmp_path_factory: pytest.TempPathFactory) -> tuple[dict[str, Any], dict[str, Any]]:
    """Monta os cenários (com os caminhos do teste) e roda todos no legado, em UM subprocesso."""
    root = tmp_path_factory.mktemp("archive_fluxo")
    folder, missing = make_tree(root), root / "pasta que não existe"
    scenarios: dict[str, Any] = {}
    for forma in FORMAS:
        for name, (changes, _status) in BASE.items():
            scenarios[f"{name}/{forma}"] = sem_agendador(changes, forma)
        for name, (changes, _status) in COM_DISCO.items():
            scenarios[f"{name}/{forma}"] = sem_agendador(com_caminhos(changes, folder, missing), forma)
    sandbox = create_sandbox(root, config_ini=CONFIG_INI)
    return scenarios, run_legacy(sandbox, "legacy_flow_batch", scenarios)


def expected_status(name: str) -> str | None:
    """Devolve o status de FINISHED esperado para o cenário (None quando uma exceção interrompe o fluxo)."""
    base = name.rsplit("/", 1)[0]
    return {**BASE, **COM_DISCO}[base][1]


@pytest.mark.parametrize("name", NOMES)
def test_fluxo_sem_agendador_igual_ao_legado(
    golden: tuple[dict[str, Any], dict[str, Any]], name: str
) -> None:
    """Legado e novo produzem a mesma lista de eventos, chamadas, esperas e logs, e o desfecho esperado."""
    scenarios, legacy = golden
    run = compare(legacy, name, scenarios[name])
    finished = run.events("FINISHED")
    status = expected_status(name)
    if status is None:
        assert run.report["outcome"].startswith("exceção "), run.report["outcome"]
        assert finished == []
    else:
        assert run.report["outcome"] == RETURNED
        assert [payload["status"] for _type, payload in finished] == [status]
    assert run.of("sleep") == [] or "real" in scenarios[name]["writer"]
    assert run.report["outcome"] != END_OF_SCRIPT
    assert secrets_in(run.of("log")) == [] and secrets_in([e for e in run.of("event") if e[1] == "LOG"]) == []


def test_nomes_dos_cenarios_batem_com_a_lista(golden: tuple[dict[str, Any], dict[str, Any]]) -> None:
    """A lista parametrizada cobre exatamente os cenários montados (nenhum fica sem comparar)."""
    scenarios, legacy = golden
    assert sorted(scenarios) == NOMES == sorted(legacy)


def test_um_leitor_e_um_cliente_novos_por_execucao_e_close_no_fim(
    golden: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    """Sem agendador há um ciclo só: um leitor, um cliente P5 e o close() como última chamada ao P5."""
    scenarios, legacy = golden
    for name in ("sucesso_varios_itens/desligado", "falha_de_conexao/ignorado", "monitor_levanta/desligado"):
        run = compare(legacy, name, scenarios[name])
        assert [entry[1:3] for entry in run.of("new")] == [["reader", 1], ["writer", 1]]
        assert run.of("writer")[-1][2] == "close"
        assert [entry[2] for entry in run.of("writer")].count("close") == 1


def test_contagens_e_status_dos_itens(golden: tuple[dict[str, Any], dict[str, Any]]) -> None:
    """Os cenários exercitam o que o nome diz: status de cada ITEM_COMPLETE e contagens do FINISHED."""
    scenarios, legacy = golden
    esperado = {
        "status_alterado_ao_vivo/desligado": (["Concluido", " Pausa ", "Concluido"], 1, 0),
        "caminhos_vazios_e_com_aspas/desligado": (["erro"] * 7 + ["Concluido"] * 2, 2, 7),
        "falha_local/desligado": (["Concluido", "Erro", "Concluido"], 2, 1),
        "falha_de_espaco/desligado": (["Erro", "Concluido", "Concluido"], 2, 1),
        "falha_de_submissao/desligado": (["Concluido", "Erro", "Concluido"], 2, 1),
        "monitor_falho/desligado": (["Erro", "Concluido", "Concluido"], 2, 1),
        "concluido_com_alerta/desligado": (["Concluido", "Concluido com Alerta", "Concluido"], 3, 0),
        # None e "" seguem; status só com espaços NÃO é vazio para o legado: o item é pulado (preservado).
        "status_vivo_none_e_vazio/desligado": (["Concluido", "Concluido", "   "], 2, 0),
        "status_vivo_logado_sem_processar_logado/desligado": (["Logado"], 0, 0),
        "status_vivo_logado_com_processar_logado/desligado": (["Concluido"], 1, 0),
        "disco_pasta_ausente_em_producao/desligado": (["Erro"], 0, 1),
        "disco_pasta_ausente_em_simulacao/desligado": (["Concluido"], 1, 0),
    }
    for name, (statuses, success, error) in esperado.items():
        run = compare(legacy, name, scenarios[name])
        assert [payload["status"] for _type, payload in run.events("ITEM_COMPLETE")] == statuses, name
        finished = run.events("FINISHED")[0][1]
        assert (finished["success_count"], finished["error_count"]) == (success, error), name


def test_escritas_na_planilha_por_modo(golden: tuple[dict[str, Any], dict[str, Any]]) -> None:
    """Simulação sem escrita não toca a planilha; com escrita (ou em produção) grava status e Job ID."""
    scenarios, legacy = golden
    writes = ("update_status", "update_job_id")
    seco = compare(legacy, "simulacao_sem_escrita/desligado", scenarios["simulacao_sem_escrita/desligado"])
    assert [entry for entry in seco.of("reader") if entry[2] in writes] == []
    simulados = [entry[2] for entry in seco.of("log") if entry[2].startswith("[SIMULAÇÃO PLANILHA]")]
    assert len(simulados) == 9  # por item: Processando, Job ID e status final
    molhado = compare(legacy, "simulacao_com_escrita/desligado", scenarios["simulacao_com_escrita/desligado"])
    gravadas = [entry[2:4] for entry in molhado.of("reader") if entry[2] in writes]
    assert gravadas[:3] == [
        ["update_status", [ALFA, "Processando", 2]],
        ["update_job_id", ["50001", 2]],
        ["update_status", [ALFA, "Concluido", 2]],
    ]
    assert len(gravadas) == 9


def test_plano_e_cliente_padrao_iguais_aos_fixos_do_legado(
    golden: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    """Com os padrões de settings, o P5 recebe "10002" e "localhost", os valores fixos do main.py."""
    scenarios, legacy = golden
    run = compare(legacy, "sucesso_um_item/desligado", scenarios["sucesso_um_item/desligado"])
    calls = {entry[2]: entry[3] for entry in run.of("writer")}
    assert calls["check_tape_space"][0] == "10002"
    assert calls["archive_folder"][:2] == ["10002", "localhost"]

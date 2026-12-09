"""Golden do fluxo de gravação: bordas que a revisão achou sem cenário (mutantes que passavam).

Cada cenário daqui existe porque uma alteração pequena no app novo passava por todos os outros goldens:

- a velocidade e o overhead da fita (`LTO_WRITE_SPEED_MB`/`LTO_FILE_OVERHEAD`) com valor diferente do
  padrão: sem isso, um `write_speed_mb=120.0` fixo no código era indistinguível do valor da configuração;
- as chaves que NÃO são do agendador (P5, SSH, planilha, fita) trocadas no meio do ciclo: o legado relê
  `config.*` em cada uso (main.py:136-142, 163-178, 183, 206 e 362), então o app novo precisa ler a
  configuração nos mesmos instantes também para elas (o que importa quando alguém recarrega o config.ini
  com o fluxo andando);
- uma `BaseException` no `close()` do cliente P5: o `finally` do legado só engole `Exception`
  (main.py:404-408), então ela sobe, mesmo depois do FINISHED;
- o cliente P5 de verdade com o roteiro acabando antes de qualquer cliente ser criado (o relato do
  rastreador não pode acusar diferença onde não há nada para comparar).
"""

from __future__ import annotations

from typing import Any

import pytest

from .archive_support import END_OF_SCRIPT, RETURNED, at, compare, run_legacy, scenario
from .harness import create_sandbox

ALFA = "Y:\\PROJETOS\\260101_ALFA"
BETA = "Y:\\PROJETOS\\260102 BETA com espaço"
CONFIG_INI = "[P5]\nip = 203.0.113.9\n"
NOITE = {"scheduler_enabled": True, "scheduler_start": "21:00", "scheduler_end": "06:00"}
UM_ITEM = [[ALFA, "Processar", ""]]
DOIS_ITENS = [[ALFA, "Processar", ""], [BETA, "AutoLogagem", ""]]
OUTRA_PLANILHA = {
    "spreadsheet_id": "OUTRO-ID-FALSO-PLANILHA-9876543210",
    "spreadsheet_page": "Outra aba",
    "google_creds_path": "C:\\Storio\\dados\\outra-chave-sintetica.json",
}
OUTRO_P5 = {"p5_ip": "198.51.100.7", "p5_user": "fulano", "use_ssh": True, "ssh_host": "198.51.100.8"}
FECHAMENTO_INTERROMPIDO = {"raise": "GeneratorExit: fechamento interrompido"}

CASOS: dict[str, dict[str, Any]] = {
    "fita_com_velocidade_e_overhead_configurados": scenario(
        grid=UM_ITEM, config={"lto_write_speed_mb": 87.5, "lto_file_overhead": 0.25}
    ),
    "fita_trocada_depois_do_job_id_na_planilha": scenario(
        grid=DOIS_ITENS,
        triggers=[at("reader.update_job_id", 1, set={"lto_write_speed_mb": 64.0, "lto_file_overhead": 1.5})],
    ),
    # LOG 1 = início do fluxo; LOG 2 = "Carregando configurações"; LOG 3 = "Conectando à planilha".
    "planilha_trocada_entre_os_dois_logs_de_carga": scenario(
        grid=UM_ITEM, triggers=[at("event.LOG", 2, set=OUTRA_PLANILHA)]
    ),
    "planilha_trocada_entre_o_log_e_a_criacao_do_leitor": scenario(
        grid=UM_ITEM, triggers=[at("event.LOG", 3, set=OUTRA_PLANILHA)]
    ),
    "p5_trocado_na_criacao_do_leitor": scenario(grid=UM_ITEM, triggers=[at("new.reader", 1, set=OUTRO_P5)]),
    "p5_trocado_na_criacao_do_cliente": scenario(
        grid=UM_ITEM,
        script={"writer.check_connection": {"1": False}},
        triggers=[at("new.writer", 1, set=OUTRO_P5)],
    ),
    "planilha_trocada_na_checagem_de_conexao": scenario(
        grid=UM_ITEM, triggers=[at("writer.check_connection", 1, set=OUTRA_PLANILHA)]
    ),
    "tudo_trocado_entre_ciclos": scenario(
        config=NOITE,
        start="22:00:00",
        grid=UM_ITEM,
        end_at_sleep=2,
        triggers=[at("sleep", 1, set={**OUTRA_PLANILHA, **OUTRO_P5, "lto_write_speed_mb": 64.0})],
    ),
    "fechamento_do_cliente_levanta_base_exception": scenario(
        grid=UM_ITEM, script={"writer.close": {"1": FECHAMENTO_INTERROMPIDO}}
    ),
    "fechamento_levanta_base_exception_depois_da_espera": scenario(
        config=NOITE,
        start="22:00:00",
        grid=[[ALFA, "Concluido", "9"]],
        end_at_sleep=3,
        script={"writer.close": {"1": FECHAMENTO_INTERROMPIDO}},
    ),
    "cliente_p5_real_fora_da_janela": scenario(
        config=NOITE, start="12:00:00", grid=UM_ITEM, dry_run=True, writer="real", end_at_sleep=2
    ),
}
NOMES = sorted(CASOS)


@pytest.fixture(scope="module")
def legacy(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """Roda todos os cenários no legado, em UM subprocesso isolado."""
    sandbox = create_sandbox(tmp_path_factory.mktemp("archive_bordas"), config_ini=CONFIG_INI)
    return run_legacy(sandbox, "legacy_flow_batch", CASOS)


def calls_of(run: Any, kind: str, method: str) -> list[list[Any]]:
    """Devolve [argumentos posicionais, argumentos nomeados] de cada chamada do método no leitor ou no P5."""
    return [entry[3:5] for entry in run.of(kind) if entry[2] == method]


def created(run: Any, kind: str) -> list[Any]:
    """Devolve os argumentos de criação de cada leitor ("reader") ou cliente P5 ("writer") do cenário."""
    return [entry[3] for entry in run.of("new") if entry[1] == kind]


def devs_of(run: Any, message: str) -> list[str]:
    """Devolve o detalhe técnico das linhas de log herdadas cuja mensagem começa com `message`."""
    return [entry[3] for entry in run.of("log") if entry[2].startswith(message)]


@pytest.mark.parametrize("name", NOMES)
def test_bordas_iguais_ao_legado(legacy: dict[str, Any], name: str) -> None:
    """Legado e novo produzem a mesma lista de eventos, chamadas, esperas e logs em cada borda."""
    run = compare(legacy, name, CASOS[name])
    assert len(run.of("gatilho")) == len(CASOS[name]["triggers"]), "o gatilho do cenário não disparou"


def test_velocidade_e_overhead_da_fita_vem_da_configuracao(legacy: dict[str, Any]) -> None:
    """O monitor recebe a velocidade e o overhead configurados, lidos na hora da chamada (main.py:362)."""
    name = "fita_com_velocidade_e_overhead_configurados"
    run = compare(legacy, name, CASOS[name])
    kwargs = calls_of(run, "writer", "monitor_job")[0][1]
    assert (kwargs["write_speed_mb"], kwargs["overhead_per_file"]) == (87.5, 0.25)
    name = "fita_trocada_depois_do_job_id_na_planilha"
    run = compare(legacy, name, CASOS[name])
    seen = [
        (kw["write_speed_mb"], kw["overhead_per_file"])
        for _args, kw in calls_of(run, "writer", "monitor_job")
    ]
    # A troca acontece DEPOIS de gravar o Job ID do item 1 e ANTES do monitor dele: já vale para o item 1.
    assert seen == [(64.0, 1.5), (64.0, 1.5)]


def test_planilha_e_lida_da_configuracao_em_cada_uso(legacy: dict[str, Any]) -> None:
    """ID, aba e credenciais são relidos no segundo log de carga, na criação do leitor e no log de leitura."""
    novo_id, nova_aba, nova_chave = OUTRA_PLANILHA.values()
    name = "planilha_trocada_entre_os_dois_logs_de_carga"
    run = compare(legacy, name, CASOS[name])
    assert devs_of(run, "Conectando à planilha") == [
        f"spreadsheet_id='{novo_id}', page='{nova_aba}', creds_path='{nova_chave}'"
    ]
    assert created(run, "reader") == [[novo_id, nova_aba, nova_chave]]
    name = "planilha_trocada_entre_o_log_e_a_criacao_do_leitor"
    run = compare(legacy, name, CASOS[name])
    assert "ID-FALSO-PLANILHA" in devs_of(run, "Conectando à planilha")[0]  # o log saiu antes da troca
    assert created(run, "reader") == [[novo_id, nova_aba, nova_chave]]  # o leitor nasce com o valor novo
    name = "planilha_trocada_na_checagem_de_conexao"
    run = compare(legacy, name, CASOS[name])
    assert devs_of(run, "Lendo dados da planilha") == [f"spreadsheet_id='{novo_id}'"]


def test_p5_config_e_montado_depois_do_leitor_e_o_log_de_conexao_rele(legacy: dict[str, Any]) -> None:
    """O p5_config nasce DEPOIS do leitor (main.py:163) e o log de conexão relê IP e SSH (main.py:183)."""
    name = "p5_trocado_na_criacao_do_leitor"
    run = compare(legacy, name, CASOS[name])
    p5_config = created(run, "writer")[0]
    assert (p5_config["ip"], p5_config["user"], p5_config["use_ssh"]) == ("198.51.100.7", "fulano", True)
    assert p5_config["ssh_host"] == "198.51.100.8"
    name = "p5_trocado_na_criacao_do_cliente"
    run = compare(legacy, name, CASOS[name])
    p5_config = created(run, "writer")[0]
    assert (p5_config["ip"], p5_config["use_ssh"]) == ("203.0.113.9", False)  # montado antes da troca
    assert devs_of(run, "Validando conectividade") == ["p5_ip='198.51.100.7', use_ssh=True"]  # relido
    falha = devs_of(run, "Falha ao conectar ao servidor Archiware P5. Encerrando programa.")[0]
    assert "'ip': '203.0.113.9'" in falha and "'use_ssh': False" in falha  # o p5_config do ciclo


def test_ciclo_seguinte_usa_a_configuracao_nova_em_tudo(legacy: dict[str, Any]) -> None:
    """Trocar P5, planilha e fita durante a espera de 300 s vale por inteiro no ciclo seguinte."""
    name = "tudo_trocado_entre_ciclos"
    run = compare(legacy, name, CASOS[name])
    assert run.report["outcome"] == END_OF_SCRIPT
    readers, writers = created(run, "reader"), created(run, "writer")
    assert [args[1] for args in readers] == ["Aba de teste", "Outra aba"]
    assert [config["ip"] for config in writers] == ["203.0.113.9", "198.51.100.7"]


@pytest.mark.parametrize(
    ("name", "finished"),
    [
        ("fechamento_do_cliente_levanta_base_exception", ["success"]),
        ("fechamento_levanta_base_exception_depois_da_espera", []),
    ],
)
def test_base_exception_no_fechamento_do_cliente_sobe(
    legacy: dict[str, Any], name: str, finished: list[str]
) -> None:
    """O finally só engole `Exception`: uma BaseException no close() sobe, como no legado."""
    run = compare(legacy, name, CASOS[name])
    assert run.report["outcome"] == "exceção GeneratorExit: fechamento interrompido"
    assert [payload["status"] for _type, payload in run.events("FINISHED")] == finished
    assert [entry[2] for entry in run.of("writer")].count("close") == 1
    assert created(run, "writer") != [] and len(created(run, "writer")) == 1  # nenhum ciclo novo começou


def test_cliente_real_sem_ciclo_nao_acusa_diferenca_no_rastreador(legacy: dict[str, Any]) -> None:
    """Com o roteiro acabando na espera da janela nenhum cliente P5 nasce, e não há rastreador a comparar."""
    name = "cliente_p5_real_fora_da_janela"
    run = compare(legacy, name, CASOS[name])
    assert run.report["outcome"] == END_OF_SCRIPT and run.of("new") == []
    assert legacy[name]["tracker"] is None and run.report["tracker"] is None
    assert run.report["outcome"] != RETURNED

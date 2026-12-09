"""Diferenças DECLARADAS do fluxo de gravação em relação ao legado, cada uma com o seu teste.

1. Parada cooperativa: `deps.stop` consultado na espera do agendador, nas quatro esperas de 300 s e antes
   de cada item; termina com FINISHED de status "stopped". Nunca entre "Processando" e o status final.
2. A leitura local não escreve no terminal (o legado escrevia em sys.stdout).
3. Senhas fora do log e do evento LOG: o p5_config sai mascarado (o legado gravava as senhas).
4. plan_id e client vêm de settings.p5_plan_id/p5_client (padrões iguais aos valores fixos do legado).
5. Falha ao criar o leitor ou o cliente P5: a exceção sobe como no legado e nada fica aberto.
6. JOB_SUBMITTED ganha "job_id_inferred" quando o P5 deduziu o Job ID (pedido do integrador; pendência 2).
7. Fora do Windows, a leitura local aplica o mapa de unidades (`path_map`, do contrato) ao caminho da
   planilha; sem mapa, e sempre no Windows, o resultado é o do legado.

Até o ponto da diferença, a lista de registros é comparada com a do legado (mesmo prefixo).
"""

from __future__ import annotations

import os
from typing import Any

import pytest

from storio_archiver.core.stop import StopToken

from .archive_support import (
    END_OF_SCRIPT,
    P5_PASSWORD,
    RETURNED,
    SSH_PASSWORD,
    at,
    first_difference,
    normalize_legacy,
    run_legacy,
    run_new,
    run_new_local,
    scenario,
    secrets_in,
)
from .harness import create_sandbox

ALFA = "Y:\\PROJETOS\\260101_ALFA"
BETA = "Y:\\PROJETOS\\260102 BETA com espaço"
GAMA = "Y:\\PROJETOS\\260103_GAMA_ação"
CONFIG_INI = "[P5]\nip = 203.0.113.9\n"
NOITE = {"scheduler_enabled": True, "scheduler_start": "21:00", "scheduler_end": "06:00"}
UM_ITEM = [[ALFA, "Processar", ""]]
TRES_ITENS = [[ALFA, "Processar", ""], [BETA, "AutoLogagem", ""], [GAMA, "Processar", ""]]
PARAR = {"stop": True, "reason": "botão Parar"}
FINAIS = ("Concluido", "Concluido com Alerta", "Erro", "erro", "Estado não identificado")

# Parada em cada uma das quatro esperas de 300 s: (cenário, contagens esperadas no FINISHED).
ESPERAS_300: dict[str, tuple[dict[str, Any], tuple[int, int]]] = {
    "connection_error": (
        scenario(
            config=NOITE, start="22:00:00", grid=UM_ITEM, script={"writer.check_connection": {"*": False}}
        ),
        (0, 0),
    ),
    "sheet_error": (
        scenario(config=NOITE, start="22:00:00", grid=UM_ITEM, script={"reader.read_data": {"*": "none"}}),
        (0, 0),
    ),
    "idle_waiting": (scenario(config=NOITE, start="22:00:00", grid=[[ALFA, "Concluido", "1"]]), (0, 0)),
    "cycle_complete": (
        scenario(
            config=NOITE,
            start="22:00:00",
            grid=TRES_ITENS,
            script={"writer.archive_folder": {"2": [False, "falhou"]}},
        ),
        (2, 1),
    ),
}
LEGADO: dict[str, dict[str, Any]] = {
    "espera_do_agendador": scenario(
        config=NOITE, start="12:00:00", grid=UM_ITEM, end_at_sleep=2, triggers=[at("sleep", 2, **PARAR)]
    ),
    "durante_o_item": scenario(grid=TRES_ITENS, triggers=[at("event.JOB_PROGRESS", 1, **PARAR)]),
    "senhas": scenario(grid=UM_ITEM, script={"writer.check_connection": {"1": False}}),
    "senhas_com_agendador": scenario(
        config=NOITE,
        start="22:00:00",
        grid=UM_ITEM,
        end_at_sleep=1,
        script={"writer.check_connection": {"1": False}},
    ),
    "senhas_curtas": scenario(
        grid=UM_ITEM,
        config={"p5_password": "q7!", "ssh_password": "z9"},
        script={"writer.check_connection": {"1": False}},
    ),
    "job_deduzido": scenario(grid=TRES_ITENS[:2], inferred_jobs=[1]),
    **{
        f"espera_300_{flag}": scenario(**{**data, "end_at_sleep": 1, "triggers": [at("sleep", 1, **PARAR)]})
        for flag, (data, _counts) in ESPERAS_300.items()
    },
}


@pytest.fixture(scope="module")
def legacy(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """Roda no legado, em UM subprocesso, os cenários usados para comparar o trecho antes da diferença."""
    sandbox = create_sandbox(tmp_path_factory.mktemp("archive_diferencas"), config_ini=CONFIG_INI)
    return run_legacy(sandbox, "legacy_flow_batch", LEGADO)


def sem_sentinela(data: dict[str, Any]) -> dict[str, Any]:
    """Devolve o cenário sem a sentinela: no app novo quem encerra o fluxo é o pedido de parada."""
    return scenario(**{**data, "end_at_sleep": None})


def until_trigger(entries: list[list[Any]]) -> list[list[Any]]:
    """Devolve os registros até o gatilho (inclusive): o trecho em que os dois lados precisam ser iguais."""
    index = next(i for i, entry in enumerate(entries) if entry[0] == "gatilho")
    return entries[: index + 1]


def assert_same_prefix(legacy: dict[str, Any], name: str, run: Any) -> None:
    """Confere que, até o pedido de parada, o app novo fez exatamente o que o legado fez."""
    old = normalize_legacy(legacy[name], LEGADO[name])
    difference = first_difference(until_trigger(old["entries"]), until_trigger(run.entries))
    assert not difference, f"{name}: antes da parada, legado e novo divergem em {difference}"


def finished_of(run: Any) -> dict[str, Any]:
    """Devolve o payload do único FINISHED do cenário."""
    finished = run.events("FINISHED")
    assert len(finished) == 1
    return finished[0][1]


def assert_stopped(run: Any, success: int, error: int) -> None:
    """Confere o fim por parada: log claro, FINISHED "stopped" como último evento e retorno normal."""
    assert run.report["outcome"] == RETURNED
    assert finished_of(run) == {"success_count": success, "error_count": error, "status": "stopped"}
    assert run.of("event")[-1][1] == "FINISHED"
    avisos = [data for kind, data in run.events("LOG") if data["msg"].startswith("Parada solicitada: fluxo")]
    assert len(avisos) == 1 and avisos[0]["level"] == "warning"
    assert f"Sucesso: {success} | Erro: {error}" in avisos[0]["msg"]
    assert "botão Parar" in avisos[0]["complex"]
    record = run.by_code("FLOW-STOPPED")[0]
    assert (record["level"], record["msg"]) == ("WARNING", avisos[0]["msg"])
    assert "legacy" not in record["fields"]  # mensagem nova: não entra na comparação com o legado
    assert len(run.by_code("FLOW-STOPPED")) == 1


def test_diferenca_parada_na_espera_do_agendador(legacy: dict[str, Any]) -> None:
    """Parar durante a espera da janela encerra na hora, sem criar leitor nem cliente P5."""
    run = run_new(sem_sentinela(LEGADO["espera_do_agendador"]))
    assert_same_prefix(legacy, "espera_do_agendador", run)
    assert legacy["espera_do_agendador"]["outcome"] == END_OF_SCRIPT  # o legado seguiria esperando
    assert_stopped(run, 0, 0)
    assert [entry[1] for entry in run.of("sleep")] == [5, 5]
    assert run.of("sleep.interrompida") and run.of("new") == []


def test_diferenca_parada_pedida_antes_da_espera_do_agendador() -> None:
    """Com a parada já pedida, o laço de espera nem chega a avisar: encerra antes da primeira batida."""
    stop = StopToken()
    stop.request("botão Parar")
    run = run_new(scenario(config=NOITE, start="12:00:00", grid=UM_ITEM), stop=stop)
    assert_stopped(run, 0, 0)
    assert run.of("sleep") == [] and run.events("WAITING_SCHEDULE") == [] and run.of("new") == []


@pytest.mark.parametrize("flag", sorted(ESPERAS_300))
def test_diferenca_parada_em_cada_espera_de_300s(legacy: dict[str, Any], flag: str) -> None:
    """Parar em qualquer das quatro esperas de 5 minutos encerra com as contagens do ciclo e fecha o P5."""
    name = f"espera_300_{flag}"
    success, error = ESPERAS_300[flag][1]
    run = run_new(sem_sentinela(LEGADO[name]))
    assert_same_prefix(legacy, name, run)
    assert legacy[name]["outcome"] == END_OF_SCRIPT  # o legado seguiria esperando os 5 minutos
    assert_stopped(run, success, error)
    waiting = run.events("WAITING_SCHEDULE")
    assert len(waiting) == 1 and waiting[0][1][flag] is True
    assert [entry[1] for entry in run.of("sleep")] == [300]
    # O cliente P5 do ciclo é fechado depois do FINISHED (finally), e nenhum ciclo novo começa.
    assert run.entries[-1][:3] == ["writer", 1, "close"]
    assert [entry[1:3] for entry in run.of("new")] == [["reader", 1], ["writer", 1]]


def test_diferenca_parada_durante_o_item_vale_antes_do_proximo(legacy: dict[str, Any]) -> None:
    """Pedido feito durante a gravação fica pendente: o item termina e o seguinte não começa."""
    run = run_new(LEGADO["durante_o_item"])
    assert_same_prefix(legacy, "durante_o_item", run)
    assert_stopped(run, 1, 0)
    assert [payload["index"] for _type, payload in run.events("START_ITEM")] == [1]
    assert [payload["status"] for _type, payload in run.events("ITEM_COMPLETE")] == ["Concluido"]
    statuses = [entry[3] for entry in run.of("reader") if entry[2] == "update_status"]
    assert statuses == [[ALFA, "Processando", 2], [ALFA, "Concluido", 2]]
    assert run.entries[-1][:3] == ["writer", 1, "close"]


def stop_sweep(base: dict[str, Any]) -> list[Any]:
    """Roda o cenário uma vez por evento, pedindo a parada em cada um deles (sem sentinela)."""
    total = len(run_new(base).of("event"))
    free = sem_sentinela(base)
    return [run_new(scenario(**{**free, "triggers": [at("event", n, **PARAR)]})) for n in range(1, total + 1)]


def assert_items_closed(run: Any) -> None:
    """Toda linha marcada "Processando" recebe um status final; todo START_ITEM tem o seu ITEM_COMPLETE."""
    pending: dict[int, bool] = {}
    for entry in run.of("reader"):
        if entry[2] == "update_status":
            _path, status, row = entry[3]
            pending[row] = status == "Processando"
            assert status == "Processando" or status in FINAIS
    assert not any(pending.values()), f"linha deixada em Processando: {pending}"
    assert len(run.events("START_ITEM")) == len(run.events("ITEM_COMPLETE"))
    assert run.report["outcome"] == RETURNED
    created = [entry[2] for entry in run.of("new") if entry[1] == "writer"]
    closed = [entry[1] for entry in run.of("writer") if entry[2] == "close"]
    assert closed == created and run.entries[-1][:3] == ["writer", created[-1], "close"]


def test_diferenca_parada_nunca_entre_processando_e_o_status_final() -> None:
    """Parar em QUALQUER evento do lote nunca deixa um item pela metade nem pula o fechamento do P5."""
    base = scenario(
        grid=TRES_ITENS,
        script={
            "writer.check_tape_space": {"2": [False, "Pool cheio"]},
            "writer.monitor_job": {"3": {"result": [True, "Concluido com Alerta"]}},
        },
    )
    runs = stop_sweep(base)
    assert len(runs) > 40
    finals = set()
    for run in runs:
        assert_items_closed(run)
        finished = finished_of(run)
        finals.add(finished["status"])
        done = len(run.events("ITEM_COMPLETE"))
        assert finished["success_count"] + finished["error_count"] == done
        if finished["status"] == "stopped":
            assert done < 3
    # Pedido que chega durante o último item não tem ponto seguro depois: o lote termina normalmente.
    assert finals == {"stopped", "success"}


def test_diferenca_parada_com_agendador_em_qualquer_evento() -> None:
    """Com agendador, a parada pedida em qualquer evento vale no próximo ponto seguro, sempre "stopped"."""
    base = scenario(config=NOITE, start="20:59:57", grid=TRES_ITENS, end_at_sleep=3)
    for run in stop_sweep(base):
        finished = finished_of(run)
        assert finished["status"] == "stopped"
        assert run.report["outcome"] == RETURNED
        if run.of("new"):
            assert_items_closed(run)


def test_diferenca_parada_vale_antes_da_pausa_do_agendador() -> None:
    """Parada e fim da janela no mesmo ponto: vale a parada, com as contagens do ciclo e sem a pausa."""
    # O job do item 1 dura 120 s e atravessa o fim da janela (06:00); a parada é pedida durante esse job.
    base = scenario(
        config=NOITE,
        start="05:58:30",
        grid=TRES_ITENS,
        script={"writer.monitor_job": {"1": {"took": 120}}},
    )
    sem_parada = run_new(scenario(**{**base, "end_at_sleep": 1}))
    flags = [
        sorted(set(payload) - {"start", "end", "now", "active"})
        for _t, payload in sem_parada.events("WAITING_SCHEDULE")
    ]
    assert flags[0] == ["paused_in_loop"]  # sem a parada, o item 2 esbarra no fim da janela e o lote pausa
    run = run_new(scenario(**{**base, "triggers": [at("event.JOB_PROGRESS", 1, **PARAR)]}))
    assert_stopped(run, 1, 0)
    assert run.events("WAITING_SCHEDULE") == []
    assert [entry for entry in run.of("log") if entry[2].startswith("Horário limite do agendador")] == []
    assert [payload["index"] for _type, payload in run.events("START_ITEM")] == [1]
    # Nenhuma leitura da hora depois do pedido: a janela nem chega a ser conferida para o item 2.
    stop_at = next(i for i, entry in enumerate(run.entries) if entry[0] == "gatilho")
    assert [entry for entry in run.entries[stop_at:] if entry[0] in ("now", "sleep")] == []
    assert run.entries[-1][:3] == ["writer", 1, "close"]


def test_diferenca_parada_pedida_antes_do_primeiro_item_sem_agendador() -> None:
    """Sem agendador, a parada já pedida vale no topo do laço de itens: nenhum item começa."""
    stop = StopToken()
    stop.request("botão Parar")
    run = run_new(scenario(grid=TRES_ITENS), stop=stop)
    assert_stopped(run, 0, 0)
    assert run.events("START") == [["START", {"total_items": 3}]]
    assert run.events("START_ITEM") == []
    assert [entry for entry in run.of("reader") if entry[2].startswith("update")] == []
    assert run.entries[-1][:3] == ["writer", 1, "close"]


def test_diferenca_leitura_local_nao_escreve_no_terminal(
    tmp_path_factory: pytest.TempPathFactory, capsys: pytest.CaptureFixture[str]
) -> None:
    """O legado escrevia o progresso em sys.stdout; o app novo só usa o callback e o log."""
    root = tmp_path_factory.mktemp("archive_terminal")
    folder = root / "pasta"
    folder.mkdir()
    (folder / "a.bin").write_bytes(b"z" * 2048)
    case = {"path": str(folder), "dry_run": False, "time_step": 2.0}
    sandbox = create_sandbox(root, config_ini=CONFIG_INI)
    old = run_legacy(sandbox, "legacy_local_batch", {"caso": case}, full=True)
    assert "Arquivos escaneados: 1 | Tamanho parcial: 0.00 MB" in old.stdout
    assert "[OK] Varredura de arquivos locais: 1 arquivos" in old.stdout
    capsys.readouterr()
    new = run_new_local(case)
    printed = capsys.readouterr()
    assert printed.out == "" and printed.err == ""
    assert new["result"] == old.value["caso"]["result"] == [True, 2048, 1, ""]
    assert [entry for entry in new["entries"] if entry[0] == "callback"] == [["callback", 1, 2048]] * 2


@pytest.mark.skipif(
    os.name == "nt", reason="no Windows o caminho da planilha é usado como veio, como no legado"
)
def test_diferenca_mapa_de_unidades_leva_o_caminho_da_planilha_ao_disco_fora_do_windows(
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    """Fora do Windows o legado nunca acha "Y:\\..."; o app novo acha quando a unidade está no mapa."""
    root = tmp_path_factory.mktemp("archive_mapa")
    folder = root / "volume" / "PROJETOS" / "260101_ALFA"
    folder.mkdir(parents=True)
    (folder / "a.bin").write_bytes(b"z" * 2048)
    case = {"path": ALFA, "dry_run": False}
    sandbox = create_sandbox(root, config_ini=CONFIG_INI)
    old = run_legacy(sandbox, "legacy_local_batch", {"caso": case})["caso"]
    assert old["result"] == [False, 0, 0, f"Caminho local '{ALFA}' não existe ou não é um diretório."]
    sem_mapa = run_new_local(case)
    sem_mapa.pop("records")
    difference = first_difference(old, sem_mapa)
    assert not difference, f"sem mapa de unidades, legado e novo divergem em {difference}"
    outra_unidade = run_new_local(case, path_map={"Z:": str(root / "volume")})
    assert outra_unidade["result"] == old["result"]  # unidade fora do mapa: continua como no legado
    com_mapa = run_new_local(case, path_map={"Y:": str(root / "volume")})
    assert com_mapa["result"] == [True, 2048, 1, ""]
    # As mensagens herdadas continuam com o caminho da planilha; o caminho do disco vai num registro novo.
    assert [entry[2:] for entry in com_mapa["entries"] if entry[0] == "log"][-1] == [
        "Varredura local concluída. Total: 1 arquivos (0.00 GB).",
        f"path='{ALFA}', total_bytes=2048",
    ]
    mapped = [record["dev"] for record in com_mapa["records"] if record["code"] == "FLOW-SCAN-MAPPED"]
    assert mapped == [f"original='{ALFA}', local='{folder}'"]


@pytest.mark.parametrize("name", ["senhas", "senhas_com_agendador"])
def test_diferenca_senhas_fora_do_log_e_do_evento(legacy: dict[str, Any], name: str) -> None:
    """O legado gravava o p5_config com as senhas (main.py:187 e 198); o app novo grava com "***"."""
    old = legacy[name]
    assert secrets_in(old["entries"]) == [P5_PASSWORD, SSH_PASSWORD]
    old_logs = [entry for entry in old["entries"] if entry[0] == "log" and "p5_config=" in entry[3]]
    assert len(old_logs) == 1 and secrets_in(old_logs) == [P5_PASSWORD, SSH_PASSWORD]
    run = run_new(LEGADO[name])
    difference = first_difference(normalize_legacy(old, LEGADO[name]), run.report)
    assert not difference, f"fora a senha, legado e novo divergem em {difference}"
    logs = [entry for entry in run.of("log") if "p5_config=" in entry[3]]
    assert len(logs) == 1
    assert "'password': '***'" in logs[0][3] and "'ssh_password': '***'" in logs[0][3]
    assert "'ip': '203.0.113.9'" in logs[0][3] and "'ssh_port': 22" in logs[0][3]  # o resto continua lá
    events = [entry for entry in run.of("event") if entry[1] == "LOG" and "p5_config=" in entry[2]["complex"]]
    assert len(events) == 1 and events[0][2]["complex"] == logs[0][3]
    assert secrets_in(run.records) == [] and secrets_in(run.of("log")) == []
    assert secrets_in([entry for entry in run.of("event")]) == []


def test_diferenca_senha_curta_tambem_sai_mascarada_do_p5_config(legacy: dict[str, Any]) -> None:
    """Senha com menos de 4 caracteres (que o mascarador geral ignora) também não vai para o log."""
    data = LEGADO["senhas_curtas"]
    old_logs = [entry[3] for entry in legacy["senhas_curtas"]["entries"] if entry[0] == "log"]
    assert any("'password': 'q7!'" in dev and "'ssh_password': 'z9'" in dev for dev in old_logs)
    run = run_new(data)
    difference = first_difference(normalize_legacy(legacy["senhas_curtas"], data), run.report)
    assert not difference, f"fora a senha, legado e novo divergem em {difference}"
    devs = [record["dev"] for record in run.records] + [
        entry[2]["complex"] for entry in run.of("event") if entry[1] == "LOG"
    ]
    assert not any("q7!" in dev or "'z9'" in dev for dev in devs)
    assert sum("'password': '***'" in dev and "'ssh_password': '***'" in dev for dev in devs) == 2


def test_diferenca_senha_do_awsock_mascarada_em_qualquer_texto_do_fluxo() -> None:
    """Texto devolvido pelo P5 com a URL awsock (senha) sai mascarado do log, do evento e dos registros."""
    erro = f"nsdchat -s awsock://operador:{P5_PASSWORD}@203.0.113.9 falhou; ssh={SSH_PASSWORD}"
    outra = "awsock://alguem:outra-senha-qualquer@203.0.113.77 recusou"
    data = scenario(
        grid=TRES_ITENS[:2],
        script={
            "writer.archive_folder": {"1": [False, erro]},
            "writer.check_tape_space": {"2": [False, outra]},
        },
    )
    run = run_new(data)
    secrets = (P5_PASSWORD, SSH_PASSWORD, "outra-senha-qualquer")
    assert secrets_in(run.records, secrets) == []
    assert secrets_in(run.of("log"), secrets) == [] and secrets_in(run.of("event"), secrets) == []
    falhas = [entry[2] for entry in run.of("log") if entry[1] == "ERROR"]
    assert falhas == [
        "Falha ao submeter arquivamento: nsdchat -s awsock://operador:***@203.0.113.9 falhou; ssh=***",
        "Validação de espaço/fita falhou: awsock://alguem:***@203.0.113.77 recusou",
    ]


def test_diferenca_plano_e_cliente_configuraveis() -> None:
    """p5_plan_id e p5_client da configuração chegam ao P5 e ao log (no legado eram fixos no código)."""
    data = scenario(grid=UM_ITEM, config={"p5_plan_id": "20077", "p5_client": "servidor-b"})
    run = run_new(data)
    calls = {entry[2]: entry[3] for entry in run.of("writer")}
    assert calls["check_tape_space"] == ["20077", 3 * 1024**3]
    assert calls["archive_folder"] == ["20077", "servidor-b", "/Volumes/acervo/PROJETOS/260101_ALFA"]
    devs = [entry[3] for entry in run.of("log")]
    assert "plan_id='20077', req_bytes=3221225472" in devs
    assert "plan_id='20077', client='servidor-b', src='/Volumes/acervo/PROJETOS/260101_ALFA'" in devs
    padrao = run_new(scenario(grid=UM_ITEM))
    calls = {entry[2]: entry[3] for entry in padrao.of("writer")}
    assert calls["archive_folder"][:2] == ["10002", "localhost"]  # os valores de main.py:260-261


class ClosableReader:
    """Leitor falso com close(), para provar que ele é fechado quando o cliente P5 não nasce."""

    def __init__(self) -> None:
        """Começa aberto."""
        self.closed = 0

    def close(self) -> None:
        """Conta o fechamento."""
        self.closed += 1


def raising_factory(*args: Any) -> Any:
    """Fábrica que falha, como um construtor que levanta."""
    raise RuntimeError("nsdchat ausente")


def test_diferenca_falha_ao_criar_o_cliente_p5_sobe_e_nada_fica_aberto() -> None:
    """A exceção do construtor sobe como no legado (sem FINISHED); o leitor já criado é fechado."""
    reader = ClosableReader()
    run = run_new(
        scenario(grid=UM_ITEM), reader_factory=lambda settings: reader, writer_factory=raising_factory
    )
    assert run.report["outcome"] == "exceção RuntimeError: nsdchat ausente"
    assert run.events("FINISHED") == [] and reader.closed == 1
    assert [record["msg"] for record in run.by_code("FLOW-CLOSE")] == ["Recurso do ciclo fechado."]


def test_diferenca_falha_ao_criar_o_leitor_sobe_sem_criar_o_cliente_p5() -> None:
    """A exceção do construtor do leitor sobe como no legado e o cliente P5 nem chega a ser criado."""
    run = run_new(scenario(grid=UM_ITEM), reader_factory=raising_factory)
    assert run.report["outcome"] == "exceção RuntimeError: nsdchat ausente"
    assert run.events("FINISHED") == [] and run.of("new") == [] and run.of("writer") == []


def test_diferenca_job_id_deduzido_vai_no_evento_do_item(legacy: dict[str, Any]) -> None:
    """Quando o P5 deduz o Job ID, JOB_SUBMITTED leva job_id_inferred e o log ganha um aviso próprio."""
    data = LEGADO["job_deduzido"]
    run = run_new(data)
    submitted = [entry[2:4] for entry in run.of("event") if entry[1] == "JOB_SUBMITTED"]
    assert submitted == [
        [{"job_id": "50001", "job_id_inferred": True}, ["job_id", "job_id_inferred"]],
        [{"job_id": "50002"}, ["job_id"]],
    ]
    avisos = run.by_code("FLOW-JOBID-INFERRED")
    assert [(record["level"], record["dev"]) for record in avisos] == [("WARNING", "job_id='50001'")]
    # Fora a chave nova, tudo igual ao legado (que emitia só {"job_id": ...}).
    report = run.report
    for entry in report["entries"]:
        if entry[0] == "event" and entry[1] == "JOB_SUBMITTED":
            entry[2].pop("job_id_inferred", None)
            entry[3] = ["job_id"]
    difference = first_difference(normalize_legacy(legacy["job_deduzido"], data), report)
    assert not difference, f"fora a chave nova, legado e novo divergem em {difference}"

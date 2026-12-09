"""Golden do P5, revisão adversarial: casos de fronteira que o teste de mutação mostrou sem cobertura.

Cada caso aqui existe porque uma mutação do código novo (um limite trocado, um prefixo encurtado, um
índice deslocado) passava no corpus anterior. O legado é a referência: os cenários rodam nele pelo
harness e o relato completo (transporte, relógio, esperas, progresso, rastreador, estados, logs) tem de
ser igual. Também ficam aqui os lotes que não são lista (gerador, None), a senha com símbolos e os
pontos que a revisão pediu para conferir um a um (reuso do cliente SSH, leituras do relógio por ciclo).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from .p5_support import (
    KEY_FILE,
    P5_IP,
    REMOVE,
    NewRun,
    call,
    compare,
    events_of,
    first_difference,
    gen,
    local_config,
    mon,
    normalize_legacy,
    normalize_new,
    run_legacy,
    run_legacy_catalog,
    run_new,
    run_new_catalog,
    scenario,
    sleeps_of,
    ssh_config,
    step_results,
)

JOB = "12345"
GIB = 1024**3
MIB = 1024**2
TIB = 1024**4
TOTAL = 10 * GIB
TOTAL_KB = TOTAL // 1024
PLAN = "10002"
CONN = [call("check_connection")]
ADDR = "% 203.0.113.9\n% \n"
DONE = mon("completed", TOTAL_KB, 100)
EXIT_1 = {"stdout": "", "stderr": "nsdchat: daemon busy\n", "exit": 1}
# Senha com os símbolos que quebram URL e shell (@ : / % espaço); o repr() dela é igual ao texto cru.
SENHA = "p@ss:w/or%d x"
# Senha que, além disso, muda de forma dentro de um repr() (aspas e barra invertida).
SENHA_DIFICIL = "p@ss:w/or%d x'y\"z\\w"
ECO = f"nsdchat: cannot connect to awsock://operador:{SENHA}@{P5_IP}\n"
ECO_SSH = f"nsdchat: cannot connect to awsock://operador:{SENHA}@127.0.0.1\n"
A = "/Volumes/acervo/01_CLIENTE/260922_PROJETO"


def _monitor(responses: list[Any], total: Any = TOTAL, files: Any = 100, **extra: Any) -> dict[str, Any]:
    """Monta um cenário com uma chamada a monitor_job e as respostas de cada ciclo."""
    job = extra.pop("job", JOB)
    step = call("monitor_job", job, total, files, extra.pop("speed", 120.0), 0.05, callback=True)
    return scenario([step], responses, **extra)


def _one(line: Any, **params: Any) -> dict[str, Any]:
    """Monta um cenário com um ciclo (a linha dada) e depois o fim normal do job."""
    return _monitor([line, DONE, "success\n"], **params)


def _slow(line: str, took: float) -> dict[str, Any]:
    """Monta a resposta de um ciclo que demorou `took` segundos (define o tempo decorrido)."""
    return {"stdout": line, "took": took}


def _tape(response: Any, required: Any = 10 * GIB) -> dict[str, Any]:
    """Monta um cenário de check_tape_space com a resposta dada."""
    return scenario([call("check_tape_space", PLAN, required)], [response])


def _conn(response: Any, **extra: Any) -> dict[str, Any]:
    """Monta um cenário de check_connection com a resposta dada."""
    return scenario(CONN, [response], **extra)


def _batch(commands: Any, responses: list[Any], config: Any = None, **extra: Any) -> dict[str, Any]:
    """Monta um cenário com dois run_commands seguidos do mesmo lote (prova o que fica no rastreador)."""
    return scenario([call("run_commands", commands)] * 2, responses, config, **extra)


def _paths(*paths: str) -> dict[str, Any]:
    """Monta um cenário que só converte caminhos (nada vai ao transporte)."""
    return scenario([call("convert_path", path) for path in paths])


SUBMIT = call("archive_folder", PLAN, "localhost", A)
FLUXO = [
    call("check_connection"),
    call("check_tape_space", PLAN, GIB),
    call("archive_folder", PLAN, "localhost", A),
    call("monitor_job", JOB, GIB, 10, 120.0, 0.05, callback=True),
    call("close"),
]
RESPOSTAS = [ADDR, "pool1 1 LTO Archive A001 0 0\n", "12345\n", mon("running", 1024, 1), DONE, "success\n"]

CASOS: dict[str, dict[str, Any]] = {
    # --- Log periódico "Gravando": sai com int(decorrido) % 15 em 0..4 e não sai em 5 ---
    "log_periodico_resto_4_e_resto_5": _monitor(
        [
            _slow(mon("running", 1024, 1), 4.2),
            _slow(mon("running", 2048, 2), 0.8),
            _slow(mon("running", 4096, 3), 5.5),
            _slow(mon("running", 8192, 4), 8.6),
            DONE,
            "success\n",
        ]
    ),
    # --- KB do job: 1 KB já conta (guarda para o ciclo seguinte, vira bytes e velocidade média) ---
    "kb_um_conta": _monitor(
        [mon("running", 1, 1), mon("running", 2049, 2), DONE, "success\n"], total=4 * MIB
    ),
    "kb_cresce_um_por_ciclo": _monitor([mon("running", 100, 1), mon("running", 101, 1), DONE, "success\n"]),
    "kb_com_sublinhado_vale_como_numero": _one("P5_MON|running|1_024|1|x\n"),
    "meio_segundo_entre_ciclos": _monitor(
        [mon("running", 1024, 1), _slow(mon("running", 4096, 2), -4.5), DONE, "success\n"]
    ),
    # --- Velocidade escrita pelo P5 de até 1 MB/s vale (não cai na variação de KB nem no percentual) ---
    "velocidade_baixa_em_dois_ciclos": _monitor(
        [mon("running", 1024, 1, "512 KB/sec"), mon("running", 8192, 2, "512 KB/sec"), DONE, "success\n"]
    ),
    "velocidade_de_um_mb_exato": _monitor(
        [mon("running", 1024, 1, "1 MB/s"), mon("running", 8192, 2, "1.0 MB/s 3%"), DONE, "success\n"]
    ),
    "velocidade_minima_e_job_alem_do_total": _one(mon("running", TOTAL_KB * 2, 9, "0,0001 KB/s")),
    # --- Bytes lidos do report: fatores exatos de 1024 (o tempo restante denuncia qualquer outro) ---
    "bytes_do_report_tb_exatos": _one(mon("running", 0, 0, "1 TB 1 KB/sec"), total=2 * TIB),
    "bytes_do_report_gb_exatos": _one(mon("running", 0, 0, "1 GB 1 KB/sec"), total=2 * GIB),
    "bytes_do_report_mb_exatos": _one(mon("running", 0, 0, "1 MB 1 KB/sec"), total=2 * MIB),
    "bytes_do_report_de_um_byte": _one(mon("running", 0, 0, "0.000001 MB"), total=1),
    # --- Total de 1 byte e percentual de 1 % (fronteiras de "> 0") ---
    "total_de_um_byte_sem_dado": _one(mon("running", 0, 0), total=1),
    "total_de_um_byte_com_report_invalido": _one(mon("running", 0, 0, "1.2.3 GB"), total=1),
    "total_de_um_byte_com_velocidade": _one(mon("running", 0, 0, "2 MB/s"), total=1),
    "total_de_um_byte_com_kb": _one(mon("running", 5, 1), total=1),
    "pct_um_por_cento": _one(_slow(mon("running", 0, 0, "1%"), 10.0)),
    "eta_pelo_percentual_com_muito_tempo": _one(_slow(mon("running", 0, 0, "25%"), 100.0)),
    "pct_percent_done_perde_para_o_sinal": _one(mon("running", 0, 0, "percent done: 50 e 20%")),
    "pct_cem_ainda_gravando": _one(mon("running", 0, 0, "100%")),
    # --- Concluído com velocidade conhecida: 100 % mas o tempo restante NÃO zera (preservado) ---
    "concluido_com_bytes_faltando": _monitor([mon("completed", 1024, 1), "success\n"]),
    "finished_com_velocidade_no_report": _monitor([mon("finished", 0, 0, "50 MB/s"), "success\n"]),
    # --- Linha P5_MON: prompt colado, prefixo parecido e 3 ou 4 campos ---
    "p5_mon_com_prompt_colado": _one("%P5_MON|running|1024|1|x\n"),
    "p5_mon_com_prompt_duplo_colado": _one("%%P5_MON|running|1024|1|x\n"),
    "p5_mon_com_prompt_triplo": _one("%%%P5_MON|running|1024|1|x\n"),
    "prefixo_parecido_nao_e_p5_mon": _one("P5_MONITOR|running|1024|1|x\n"),
    "p5_mon_com_tres_campos": _one("P5_MON|running|1024\n"),
    "p5_mon_com_quatro_campos": _one("P5_MON|running|1024|7\n"),
    # --- Palavra de status solta: "waiting" tira o job do estado "unknown"; "stream" é a palavra inteira ---
    "unknown_com_waiting_em_outra_linha": _monitor(
        ["P5_MON|unknown|0|0|\nwaiting\n"] * 37 + [DONE, "success\n"]
    ),
    "status_vazio_com_waiting_em_outra_linha": _one("P5_MON||0|0|\n  Waiting  \n"),
    "streak_nao_e_stream": _monitor([mon("paused", 1, 1, "winning streak")] * 2 + [DONE, "success\n"]),
    "streaming_contem_stream": _one(mon("paused", 1, 1, "Streaming to tape")),
    # --- Mutação do LEGADO que passava: 1ª palavra de status vale; estimativa pela configuração exata ---
    "sem_p5_mon_duas_palavras_vale_a_primeira": _monitor(
        ["running\ncompleted\n", "waiting\nstopped\n", "completed\nrunning\n", "success\n"]
    ),
    "eta_pela_estimativa_exata": _one(mon("running", 0, 0), total=1024 * GIB, files=0, speed=1.0),
    # --- Linha com prompt duplo ("%% x" vira "% x" na limpeza) é ignorada na submissão e na conclusão ---
    "submit_linha_com_prompt_duplo_e_ignorada": scenario([SUBMIT], ["12345\n%% 99999\n"]),
    "submit_so_linha_com_prompt_duplo": scenario([SUBMIT], ["%% 12345\n"]),
    "conclusao_linha_com_prompt_duplo_e_ignorada": _monitor([DONE, "success\n%% failure\n"]),
    "conclusao_so_linha_com_prompt_duplo": _monitor([DONE, "%% success\n"]),
    # --- Parâmetros de outros tipos ---
    "job_id_inteiro": _monitor([mon("running", 1024, 1), DONE, "success\n"], job=12345),
    "total_e_arquivos_decimais": _one(mon("running", 1024, 1), total=1.5 * GIB, files=2.5),
    "total_negativo": _one(mon("running", 1024, 1, "10%"), total=-GIB),
    # --- check_tape_space: lista com exatamente 2, 3 e 6 campos e totalsize de 1 KB ---
    "fita_dois_campos_desabilitado": _tape("pool1 0\n"),
    "fita_dois_campos_habilitado": _tape("pool1 1\n"),
    "fita_tres_campos": _tape("pool1 1 LTO\n"),
    "fita_seis_campos_sem_espaco": _tape("pool1 1 LTO Archive 1048576 1048000\n"),
    "fita_seis_campos_com_espaco": _tape("pool1 1 LTO Archive 104857600 0\n"),
    "fita_totalsize_um_sem_espaco": _tape("pool1 1 LTO Archive A001 1 0\n"),
    "fita_totalsize_um_com_espaco": _tape("pool1 1 LTO Archive A001 1 0\n", required=1024),
    "fita_bytes_pedidos_decimais": _tape("pool1 1 LTO Archive A001 1024 0\n", required=1048575.5),
    "fita_bytes_pedidos_negativos": _tape("pool1 1 LTO Archive A001 1024 2048\n", required=-1),
    # --- check_connection: linha em branco entre o endereço e os ecos; nome que começa como um eco ---
    "conn_linha_em_branco_antes_dos_ecos": _conn("203.0.113.9\n\n   \nset addr\nexit\n"),
    "conn_nome_que_comeca_com_set": _conn("setor-p5.exemplo\n"),
    "conn_nome_que_comeca_com_if": _conn("ifs-p5.exemplo\nset addr\n"),
    "conn_nome_que_comeca_com_catch": _conn("catcher.exemplo\ncatch {puts $addr}\n"),
    "conn_palavra_set_sozinha": _conn("203.0.113.9\nset\n"),
    "conn_canal_stdout_sem_a_ultima_letra": _conn("203.0.113.9\ncan not find channe\n"),
    # --- convert_path: só letra ASCII de A a Z antes dos dois-pontos é unidade ---
    "unidade_so_letra_ascii": _paths(
        "A:\\x",
        "Z:\\x",
        "a:/x",
        "z:\\x",
        "@:\\x",
        "[:\\x",
        "_:\\x",
        "`:\\x",
        "{:\\x",
        "~:\\x",
        "é:\\x",
        "É:/x",
    ),
    # --- SSH: sudo com outro nsdchat, "id -u" com byte inválido e código de saída que não fecha o cliente ---
    "sudo_com_outro_nsdchat": _conn(ADDR, config=ssh_config(ssh_use_sudo=True, ssh_nsdchat_path="/opt/aw/n")),
    "sudo_sem_caminho_do_nsdchat": _conn(ADDR, config=ssh_config(ssh_use_sudo=True, ssh_nsdchat_path=REMOVE)),
    "sudo_valor_em_texto": _conn(ADDR, config=ssh_config(ssh_use_sudo="false")),
    "id_u_com_byte_invalido": _conn(ADDR, config=ssh_config(), ssh={"id_u": ["hex:ff300a"]}),
    "id_u_zero_com_byte_invalido_depois": _conn(ADDR, config=ssh_config(), ssh={"id_u": ["hex:300aff"]}),
    "ssh_saida_nao_zero_reusa_o_cliente": scenario(
        CONN * 4, [EXIT_1, ADDR, {"stdout": "resto\n", "exit": 255}, ADDR], ssh_config()
    ),
    "ssh_chave_e_saida_nao_zero": scenario(
        CONN * 2, [EXIT_1, ADDR], ssh_config(ssh_key_path=KEY_FILE), existing=[KEY_FILE]
    ),
    # --- Cliente novo em SSH e em simulação: a descoberta do nsdchat local roda do mesmo jeito ---
    "nsdchat_detectado_mesmo_em_ssh": scenario(
        [call("close")], [], ssh_config(nsdchat_path="D:\\aw\\nsdchat.exe"), existing=["D:\\aw\\nsdchat.exe"]
    ),
    "nsdchat_detectado_mesmo_em_simulacao": scenario(
        [call("close"), call("check_connection")],
        [],
        ssh_config(),
        env={"NSDCHAT_PATH": "/opt/aw/nsdchat"},
        existing=["/opt/aw/nsdchat"],
        dry_run=True,
    ),
    "close_local_sem_nada_aberto": scenario([call("close"), *CONN, call("close"), call("close")], [ADDR]),
    # --- Lotes que não são lista: gerador (sem len), None e itens que não são texto ---
    "lote_gerador_local": _batch(gen("a", "b"), ["um\n", "dois\n"]),
    "lote_gerador_ssh": _batch(gen("a", "b"), [], ssh_config()),
    "lote_gerador_simulacao": _batch(gen("a", "b"), [], dry_run=True),
    "lote_nulo_local": _batch(None, []),
    "lote_nulo_ssh": _batch(None, [], ssh_config()),
    "lote_nulo_simulacao": _batch(None, [], dry_run=True),
    "lote_com_numero_ssh": _batch(["a", 7], [], ssh_config()),
    "lote_texto_unico_local": _batch("ab", ["um\n", "dois\n"]),
    "lote_texto_unico_ssh": _batch("ab", ["um\n", "dois\n"], ssh_config()),
    # --- Senha do P5 com @ : / % e espaço: vai crua no argv e no comando remoto ---
    "senha_com_simbolos_local": scenario(FLUXO, RESPOSTAS, local_config(password=SENHA)),
    "senha_com_simbolos_ssh": scenario(FLUXO, RESPOSTAS, ssh_config(password=SENHA)),
    "senha_com_simbolos_ecoada_local": scenario(
        [*CONN, call("check_tape_space", PLAN, GIB), call("archive_folder", PLAN, "localhost", A)],
        [{"stderr": ECO, "exit": 1}, {"raise": "OSError: " + ECO.strip()}, ECO],
        local_config(password=SENHA),
    ),
    "senha_com_simbolos_ecoada_ssh": scenario(
        [*CONN, call("check_tape_space", PLAN, GIB), call("monitor_job", JOB, GIB, 1, 120.0, 0.05)],
        [ECO_SSH, {"stderr": ECO_SSH, "exit": 1}, {"raise": "OSError: " + ECO_SSH.strip()}, DONE, ECO_SSH],
        ssh_config(password=SENHA),
    ),
}
CATALOGO: dict[str, dict[str, Any]] = {
    "erro_com_tres_campos": {"paths": [A], "stdout": f"RESULT|{A}|error\n"},
    "erro_com_quatro_campos": {"paths": [A], "stdout": f"RESULT|{A}|error|volume offline\n"},
    "erro_com_seis_campos": {"paths": [A], "stdout": f"RESULT|{A}|ERROR| sem fita |1|2\n"},
    "indexed_com_quatro_campos": {"paths": [A], "stdout": f"RESULT|{A}|indexed|A001 A002\n"},
    "indexed_com_cinco_campos": {"paths": [A], "stdout": f"RESULT|{A}|indexed||1758500000\n"},
    "prompt_colado_e_prefixo_parecido": {"paths": [A], "stdout": f"%RESULT|{A}|indexed|A|1|2\nRESULTADO|x\n"},
    "caminho_com_barra_invertida": {"paths": ["a\\b/c\\d"], "stdout": "RESULT|a\\b/c\\d|indexed|A|1|2\n"},
}
for _case in CATALOGO.values():
    _case.update(path_to_job=None, success=True)


@pytest.fixture(scope="module")
def legado(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """Roda todos os cenários deste arquivo no legado, uma vez, em um subprocesso isolado."""
    base: Path = tmp_path_factory.mktemp("p5_revisao")
    return run_legacy(base, CASOS)


@pytest.fixture(scope="module")
def legado_catalogo(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """Roda os casos do catálogo no scanner do legado, uma vez, em um subprocesso isolado."""
    base: Path = tmp_path_factory.mktemp("p5_revisao_catalogo")
    return run_legacy_catalog(base, CATALOGO)


# O log do lote simulado mostra o repr() do gerador, que traz o endereço de memória (muda a cada execução).
COM_ENDERECO = "lote_gerador_simulacao"


@pytest.mark.parametrize("nome", sorted(set(CASOS) - {COM_ENDERECO}))
def test_fronteira_igual_ao_legado(nome: str, legado: dict[str, Any]) -> None:
    """Transporte, relógio, esperas, progresso, rastreador, estados, retorno e logs herdados iguais."""
    run = compare(legado, nome, CASOS[nome])
    assert run.result["responses_used"] == len(CASOS[nome]["responses"])


def _without_addresses(result: dict[str, Any]) -> dict[str, Any]:
    """Troca os endereços de memória ("0x7f...") das linhas de log por um marcador fixo."""
    for event in events_of(result, "log"):
        event["dev"] = re.sub(r"0x[0-9a-fA-F]+", "0x?", event["dev"])
    return result


def test_lote_gerador_em_simulacao_igual_ao_legado(legado: dict[str, Any]) -> None:
    """Gerador em simulação: tudo igual ao legado, tirando o endereço de memória no repr() do log."""
    case = CASOS[COM_ENDERECO]
    legacy = _without_addresses(normalize_legacy(legado["results"][COM_ENDERECO], case))
    new = _without_addresses(normalize_new(run_new(case).result))
    assert "list_iterator object at 0x?" in events_of(legacy, "log")[-1]["dev"]
    assert not first_difference(legacy, new)


@pytest.mark.parametrize("nome", sorted(CATALOGO))
def test_catalogo_de_fronteira_igual_ao_legado(nome: str, legado_catalogo: dict[str, Any]) -> None:
    """Linhas RESULT| com 3, 4, 5 e 6 campos dão os mesmos registros e os mesmos logs do scanner."""
    legacy, new = legado_catalogo[nome], run_new_catalog(CATALOGO[nome])
    assert new["commands"] == legacy["commands"] and new["commands_hex"] == legacy["commands_hex"]
    assert not first_difference(legacy["results"], new["results"])
    assert not first_difference(legacy["logs"][:-1], new["logs"])


def _first(legado: dict[str, Any], nome: str) -> Any:
    """Devolve o retorno (ou a exceção) do primeiro passo do cenário no LEGADO."""
    return step_results(legado["results"][nome])[0]


def _progress(legado: dict[str, Any], nome: str) -> list[dict[str, Any]]:
    """Devolve os dicionários de progresso que o LEGADO entregou no cenário."""
    return [event["payload"] for event in events_of(legado["results"][nome], "progress")]


def _logs(legado: dict[str, Any], nome: str) -> list[str]:
    """Devolve as mensagens simples de log do LEGADO no cenário."""
    return [event["msg"] for event in events_of(legado["results"][nome], "log")]


def test_log_periodico_sai_ate_o_resto_4(legado: dict[str, Any]) -> None:
    """Com 4 s, 10 s, 20 s (resto 5) e 34 s (resto 4) decorridos, o log "Gravando" sai no 1º e no 4º."""
    logged = [msg for msg in _logs(legado, "log_periodico_resto_4_e_resto_5") if msg.startswith("Gravando")]
    assert [msg.split("Decorrido: ")[1].split("s")[0] for msg in logged] == ["4", "34"]
    elapsed = [payload["elapsed"] for payload in _progress(legado, "log_periodico_resto_4_e_resto_5")]
    assert elapsed[:4] == [4, 10, 20, 34]


def test_concluido_nao_zera_o_tempo_restante(legado: dict[str, Any]) -> None:
    """Preservado: job concluído com bytes faltando e velocidade conhecida entrega 100 % com eta > 0."""
    (last,) = _progress(legado, "concluido_com_bytes_faltando")
    assert last["status"] == "completed" and last["pct"] == 100
    assert last["speed"] == 4.0 and last["eta"] == (TOTAL - 1024 * 1024) // (4 * MIB) and last["eta"] > 0
    (other,) = _progress(legado, "finished_com_velocidade_no_report")
    assert other["pct"] == 100 and other["speed"] == 50.0 and other["eta"] == TOTAL // (50 * MIB)
    assert _first(legado, "concluido_com_bytes_faltando") == [True, "Concluido"]


def test_uma_leitura_de_time_por_ciclo_com_telemetria(legado: dict[str, Any]) -> None:
    """Cada ciclo com resposta lê time.time() uma vez e datetime.now() duas; ciclo com falha, só uma."""
    result = legado["results"]["senha_com_simbolos_ecoada_ssh"]
    start = [index for index, event in enumerate(result["events"]) if event["kind"] == "step"][2]
    kinds = [event["kind"] for event in result["events"][start:] if event["kind"].startswith("clock.")]
    # início; ciclo com exceção (now do rastreador + espera); ciclo bom (now, time, now); conclusão (now).
    assert kinds == ["clock.time", "clock.now", "clock.sleep", "clock.now", "clock.time", "clock.now"] + [
        "clock.now"
    ]
    assert sleeps_of(result) == [5]


def test_fronteiras_do_parse_no_legado(legado: dict[str, Any]) -> None:
    """Os resultados que estas fronteiras dão no legado (para o caso ficar legível sem rodar)."""
    assert _first(legado, "fita_dois_campos_desabilitado") == [
        False,
        "O pool 'pool1' está desabilitado no P5.",
    ]
    assert _first(legado, "fita_seis_campos_sem_espaco")[0] is False
    assert _first(legado, "fita_totalsize_um_sem_espaco")[0] is False
    assert _first(legado, "fita_totalsize_um_com_espaco") == [
        True,
        "Espaço verificado com sucesso no pool 'pool1'. Livre: 0.00 GB",
    ]
    assert "Conectado ao servidor P5 no endereço: 203.0.113.9" in _logs(
        legado, "conn_linha_em_branco_antes_dos_ecos"
    )
    assert "Conectado ao servidor P5 no endereço: ifs-p5.exemplo" in _logs(
        legado, "conn_nome_que_comeca_com_if"
    )
    assert _progress(legado, "p5_mon_com_prompt_colado")[0]["status"] == "running"
    assert _progress(legado, "prefixo_parecido_nao_e_p5_mon")[0]["status"] == "waiting"
    assert _progress(legado, "streak_nao_e_stream")[0]["status"] == "paused"
    assert not any("na fila" in msg for msg in _logs(legado, "streak_nao_e_stream"))
    assert any("na fila" in msg for msg in _logs(legado, "streaming_contem_stream"))
    assert _first(legado, "unknown_com_waiting_em_outra_linha") == [True, "Concluido"]
    converted = step_results(legado["results"]["unidade_so_letra_ascii"])
    assert converted[:4] == ["/Volumes/acervo/x"] * 4
    assert converted[4:] == ["@:/x", "[:/x", "_:/x", "`:/x", "{:/x", "~:/x", "é:/x", "É:/x"]


def test_fronteiras_achadas_mutando_o_legado(legado: dict[str, Any]) -> None:
    """O que o legado faz nos casos que só a mutação do próprio legado mostrou sem cobertura."""
    statuses = [
        payload["status"] for payload in _progress(legado, "sem_p5_mon_duas_palavras_vale_a_primeira")
    ]
    assert statuses == ["running", "waiting", "completed"]
    assert _progress(legado, "eta_pela_estimativa_exata")[0]["eta"] == 1024 * 1024 - 1
    assert _first(legado, "submit_linha_com_prompt_duplo_e_ignorada") == [True, "12345"]
    assert _first(legado, "submit_so_linha_com_prompt_duplo")[0] is False
    assert _first(legado, "conclusao_linha_com_prompt_duplo_e_ignorada") == [True, "Concluido"]
    assert _first(legado, "conclusao_so_linha_com_prompt_duplo") == [False, "Estado não identificado"]


def test_ssh_codigo_de_saida_nao_fecha_o_cliente(legado: dict[str, Any]) -> None:
    """Saída ≠ 0 devolve erro mas mantém o cliente: uma conexão, um "id -u", nenhum close, reuso conferido."""
    result = legado["results"]["ssh_saida_nao_zero_reusa_o_cliente"]
    assert step_results(result) == [False, True, False, True]
    assert [event["client"] for event in events_of(result, "ssh.connect")] == [1]
    assert events_of(result, "ssh.close") == [] and len(events_of(result, "ssh.is_active")) == 3
    commands = [event["command"] for event in events_of(result, "ssh.exec")]
    assert commands.count("id -u") == 1 and len(commands) == 5
    assert {step["ssh_state"] for step in result["steps"]} == {"Conectado (Usuário Comum)"}


def test_nsdchat_local_e_detectado_em_todo_cliente(legado: dict[str, Any]) -> None:
    """Preservado: a descoberta do nsdchat local roda ao criar o cliente, mesmo em SSH e em simulação."""
    for nome, found in (
        ("nsdchat_detectado_mesmo_em_ssh", "D:\\aw\\nsdchat.exe"),
        ("nsdchat_detectado_mesmo_em_simulacao", "/opt/aw/nsdchat"),
    ):
        result = legado["results"][nome]
        before = result["events"][: [event["kind"] for event in result["events"]].index("step")]
        assert [event["kind"] for event in before][-2:] == ["exists", "log"], nome
        assert (
            before[-1]["msg"].startswith("Executável nsdchat local encontrado")
            and result["nsdchat_path"] == found
        )
    assert events_of(legado["results"]["nsdchat_detectado_mesmo_em_ssh"], "ssh.") == []


def test_lote_que_nao_e_lista_no_legado(legado: dict[str, Any]) -> None:
    """Preservado: gerador funciona no modo local (e some do rastreador); por SSH dá erro; None levanta."""
    local = legado["results"]["lote_gerador_local"]
    assert step_results(local) == [[True, "um"], [True, "dois"]]
    assert [event["stdin"] for event in events_of(local, "local.run")] == ["a\nb\nexit\n"] * 2
    assert local["steps"][0]["snapshot"]["last_commands"] == []
    assert step_results(legado["results"]["lote_gerador_ssh"])[0] == [
        False,
        "Erro SSH: object of type 'list_iterator' has no len()",
    ]
    simulated = legado["results"]["lote_gerador_simulacao"]["steps"][0]
    assert simulated["result"] == [True, "Mock output for dry run"]
    assert simulated["snapshot"]["last_commands"] == ["a", "b"]
    assert simulated["snapshot"]["history"][0]["commands"] == []
    for nome in ("lote_nulo_local", "lote_nulo_ssh", "lote_nulo_simulacao"):
        assert step_results(legado["results"][nome])[0] == "TypeError: 'NoneType' object is not iterable", (
            nome
        )
    assert [
        event["stdin"] for event in events_of(legado["results"]["lote_texto_unico_local"], "local.run")
    ] == ["a\nb\nexit\n"] * 2


def test_registro_do_lote_nunca_muda_o_resultado() -> None:
    """Correção da revisão: o log novo e a transcrição falham em silêncio (com código) e o lote segue."""
    run = run_new(CASOS["lote_gerador_local"])
    assert step_results(run.result) == [[True, "um"], [True, "dois"]]
    failed = run.by_code("P5-BATCH-NOTE-FAIL")
    assert [record["level"] for record in failed] == ["DEBUG", "DEBUG"]
    assert "TypeError" in failed[0]["dev"] and failed[0]["fields"]["batch"] == 1
    simulated = run_new(CASOS["lote_gerador_simulacao"])
    assert step_results(simulated.result)[0] == [True, "Mock output for dry run"]
    assert len(simulated.by_code("P5-BATCH-NOTE-FAIL")) == 2
    assert run_new(CASOS["senha_com_simbolos_local"]).by_code("P5-BATCH-NOTE-FAIL") == []


def _all_text(run: NewRun) -> str:
    """Junta tudo o que o app novo registrou: mensagem, detalhe e campos de cada log e transcrição."""
    parts = []
    for record in run.records:
        parts += [
            record["msg"],
            str(record["dev"]),
            json.dumps(record["fields"], ensure_ascii=False, default=str),
        ]
    return "\n".join(parts)


def _hard(nome: str) -> dict[str, Any]:
    """Devolve o cenário com a senha difícil (aspas e barra invertida) no lugar da senha com símbolos."""
    text = json.dumps(CASOS[nome], ensure_ascii=False)
    return json.loads(text.replace(json.dumps(SENHA)[1:-1], json.dumps(SENHA_DIFICIL)[1:-1]))


@pytest.mark.parametrize("senha", [SENHA, SENHA_DIFICIL])
@pytest.mark.parametrize("nome", sorted(name for name in CASOS if name.startswith("senha_")))
def test_senha_com_simbolos_nunca_aparece_em_log_nem_transcricao(nome: str, senha: str) -> None:
    """Senha com @ : / % espaço (e com aspas e barra): nenhuma linha de log ou transcrição a contém."""
    case = CASOS[nome] if senha == SENHA else _hard(nome)
    assert case["config"]["password"] == senha
    run = run_new(case)
    text = _all_text(run)
    transcript = [record for record in run.records if record["logger"].endswith("p5.transcript")]
    assert len(run.records) > 20 and transcript
    for form in (senha, repr(senha)[1:-1], json.dumps(senha)[1:-1], senha.split(" ")[0]):
        assert form not in text, f"a senha apareceu em um registro ({form!r})"
    assert "awsock://operador:***@" in text
    sent = events_of(run.result, "local.run") or events_of(run.result, "ssh.exec")
    wire = json.dumps(sent, ensure_ascii=False)
    assert json.dumps(f"awsock://operador:{senha}@")[1:-1] in wire, "a senha tem de ir crua ao transporte"


def test_senha_no_texto_de_excecao_sai_mascarada_do_bloco_de_duracao() -> None:
    """Correção da revisão: exceção que escapa de uma etapa não leva a senha para a linha "(falhou)"."""
    url = f"awsock://operador:{SENHA_DIFICIL}@{P5_IP}"
    case = scenario(
        [call("monitor_job", JOB, GIB, 1, 120.0, 0.05, callback="raise")],
        [mon("running", 1, 1, url)],
        local_config(password=SENHA_DIFICIL),
    )
    case["steps"][0]["callback_message"] = url
    run = run_new(case)
    assert step_results(run.result)[0] == f"RuntimeError: callback de progresso falhou: {url}"
    failed = [record for record in run.by_code("P5-STEP") if record["fields"].get("phase") == "error"]
    assert len(failed) == 1 and failed[0]["dev"].endswith(f"awsock://operador:***@{P5_IP}")
    assert SENHA_DIFICIL not in _all_text(run)

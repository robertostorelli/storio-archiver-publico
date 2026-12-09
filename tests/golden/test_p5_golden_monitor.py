"""Golden do P5, monitor: laço de 5 s, telemetria, estados finais e conclusão IGUAIS ao legado."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from .p5_support import (
    call,
    compare,
    events_of,
    mon,
    run_legacy,
    scenario,
    sleeps_of,
    ssh_config,
    step_results,
)

JOB = "12345"
GIB = 1024**3
TOTAL = 10 * GIB
TOTAL_KB = TOTAL // 1024
UNKNOWN = mon("unknown")
DONE = mon("completed", TOTAL_KB, 100)
EXIT_1 = {"stdout": "", "stderr": "nsdchat: daemon busy\n", "exit": 1}


def _monitor(
    responses: list[Any],
    total: Any = TOTAL,
    files: Any = 100,
    speed: Any = 120.0,
    overhead: Any = 0.05,
    job: Any = JOB,
    callback: Any = True,
    **extra: Any,
) -> dict[str, Any]:
    """Monta um cenário com uma chamada a monitor_job e as respostas de cada ciclo."""
    step = call("monitor_job", job, total, files, speed, overhead, callback=callback)
    return scenario([step], responses, **extra)


def _ends(status_line: str, completion: Any) -> dict[str, Any]:
    """Monta um cenário de um ciclo com estado final seguido da consulta de conclusão."""
    return _monitor([status_line, completion])


def _one(line: str, **params: Any) -> dict[str, Any]:
    """Monta um cenário com um ciclo "running" (a linha dada) e depois o fim normal do job."""
    return _monitor([line, DONE, "success\n"], **params)


CASOS: dict[str, dict[str, Any]] = {
    # --- Sequência completa: fila, gravação com KB crescente e conclusão ---
    "fila_gravando_concluido": _monitor(
        [
            mon("waiting"),
            mon("waiting", 0, 0, "waiting for stream"),
            mon("running", 1048576, 10, "writing to tape"),
            mon("running", 3145728, 30),
            {"stdout": mon("running", 6291456, 60), "took": 9.0},
            mon("running", 9437184, 90, "198.38 MB/sec 91%"),
            DONE,
            "success\n",
        ]
    ),
    "fila_gravando_concluido_por_ssh": _monitor(
        [mon("pending"), mon("started", 2048, 1), mon("running", 4096, 2), DONE, "% success\r\n% \r\n"],
        config=ssh_config(),
    ),
    "sem_callback": _monitor([mon("running", 1024, 1), DONE, "success\n"], callback=None),
    "callback_que_levanta": _monitor([mon("running", 1024, 1)], callback="raise"),
    # --- Estados finais (inclusive "stopped" e "finished") e o código de conclusão ---
    "final_completed_success": _ends(DONE, "success\n"),
    "final_finished_success": _ends(mon("finished", 100, 1), "success\n"),
    "final_canceled": _ends(mon("canceled", 100, 1), "failure\n"),
    "final_terminated": _ends(mon("terminated", 100, 1), "exception\n"),
    "final_stopped_tratado_como_final": _ends(mon("stopped", 100, 1), "success\n"),
    "final_stopped_com_warning": _ends(mon("stopped", 100, 1), "warning\n"),
    "conclusao_warning": _ends(DONE, "warning\n"),
    "conclusao_exception": _ends(DONE, "exception\n"),
    "conclusao_failure": _ends(DONE, "failure\n"),
    "conclusao_vazia_vira_unknown": _ends(DONE, ""),
    "conclusao_so_prompt_vira_unknown": _ends(DONE, "%\n% \n"),
    "conclusao_desconhecida": _ends(DONE, "partial\n"),
    "conclusao_em_maiusculas": _ends(DONE, "% SUCCESS\n"),
    "conclusao_warning_com_crlf": _ends(DONE, "% Warning \r\n% \r\n"),
    "conclusao_vale_a_ultima_linha": _ends(DONE, "success\nfailure\n"),
    "conclusao_erro_tcl": _ends(DONE, 'invalid command name "Job"\n'),
    "conclusao_canal_stdout": _ends(DONE, 'success\ncan not find channel named "stdout"\n'),
    "conclusao_consulta_falha": _ends(DONE, EXIT_1),
    "conclusao_excecao": _ends(DONE, {"raise": "OSError: nsdchat travou"}),
    # --- Leitura da linha P5_MON (split("|", 4)) e fallback de status ---
    "status_em_maiusculas": _monitor([mon("RUNNING", 1024, 1), mon(" Completed ", 2048, 2), "success\n"]),
    "varias_linhas_p5_mon_vale_a_primeira": _one(
        mon("running", 1024, 1, "um") + mon("completed", 9, 9, "dois")
    ),
    "report_com_barras_verticais": _one(mon("running", 1024, 1, "a|b|c 50% | 10 MB/s | fim")),
    "report_com_quebras_de_linha": _one("P5_MON|running|1024|1|linha um\nlinha dois 80%\n250 MB/sec\n"),
    "linha_com_prompt_duplo": _one("%% " + mon("running", 1024, 1, "x")),
    "linha_com_espacos_e_crlf": _one("   P5_MON| running | 1024 | 1 | texto  \r\n% \r\n"),
    "p5_mon_so_com_status": _one("P5_MON|running\n"),
    "p5_mon_sem_campos": _monitor(["P5_MON|\n", "P5_MON|\n"]),
    "p5_mon_kb_e_arquivos_nao_numericos": _one("P5_MON|running|muitos|varios|texto\n"),
    "p5_mon_kb_decimal_vale_zero": _one("P5_MON|running|1024.5|1.0|texto\n"),
    "p5_mon_kb_negativo_com_bytes_no_report": _one("P5_MON|running|-5|1|copiados 2 GB\n"),
    "p5_mon_kb_negativo": _one("P5_MON|running|-5|1|texto 10%\n"),
    "sem_p5_mon_com_palavra_de_status": _monitor(["running\n", "completed\n", "success\n"]),
    "sem_p5_mon_palavra_em_maiusculas": _monitor(["  STARTED  \n", "FINISHED\n", "success\n"]),
    "sem_p5_mon_palavra_stopped": _monitor(["stopped\n", "success\n"]),
    "sem_p5_mon_palavra_canceled": _monitor(["canceled\n", "failure\n"]),
    "sem_p5_mon_palavra_terminated": _monitor(["Terminated\n", "exception\n"]),
    "sem_p5_mon_palavras_de_fila": _monitor(
        ["scheduled\n", "pending\n", "waiting\n", "finished\n", "success\n"]
    ),
    "sem_p5_mon_palavras_fora_da_lista": _monitor(
        ["queued\n", "hold\n", "unknown\n", "completed\n", "success\n"]
    ),
    "sem_p5_mon_e_sem_status_fica_na_fila": _monitor(["nada reconhecivel\n", DONE, "success\n"]),
    "waiting_com_palavra_de_status_em_outra_linha": _one("P5_MON|waiting|0|0|\nrunning\n"),
    "resposta_vazia_fica_na_fila": _monitor(["", "%", DONE, "success\n"]),
    "canal_stdout_no_monitor": _monitor(['can not find channel named "stdout"\n', DONE, "success\n"]),
    "status_queued_e_hold": _monitor([mon("queued"), mon("hold"), mon("scheduled"), DONE, "success\n"]),
    "status_vazio_nao_entra_em_nenhum_caso": _monitor([mon("")] * 4),
    "status_vazio_com_palavra_em_outra_linha": _one("P5_MON||1024|1|texto\nrunning\n"),
    "status_vazio_usa_a_saida_inteira_como_report": _monitor(
        ["P5_MON||0|0|\nwaiting for stream 30%\n", DONE, "success\n"]
    ),
    "report_maior_que_120_caracteres": _monitor(
        [
            mon("running", 1024, 1, "r" * 130 + " fim"),
            mon("waiting", 0, 0, "w" * 119 + "XYZ"),
            DONE,
            "success\n",
        ]
    ),
    "status_desconhecido_do_app": _monitor([mon("paused", 10, 1)] * 3),
    "status_desconhecido_com_stream_no_report": _monitor(
        [mon("paused", 10, 1, "Waiting for STREAM")] * 2 + [DONE, "success\n"]
    ),
    # --- Contador de "unknown": 36 ciclos tolerados, erro no 37º ---
    "unknown_36_ciclos_e_segue": _monitor([UNKNOWN] * 36 + [mon("running", 1024, 1), DONE, "success\n"]),
    "unknown_37_ciclos_da_erro": _monitor([UNKNOWN] * 37),
    "unknown_zerado_por_running": _monitor(
        [UNKNOWN] * 30 + [mon("running", 1024, 1)] + [UNKNOWN] * 30 + [DONE, "success\n"]
    ),
    "unknown_zerado_por_fila": _monitor(
        [UNKNOWN] * 36 + [mon("waiting")] + [UNKNOWN] * 36 + [DONE, "success\n"]
    ),
    "unknown_nao_zera_com_falha_nem_status_vazio": _monitor(
        [UNKNOWN] * 20 + [EXIT_1, mon(""), mon("paused")] + [UNKNOWN] * 17
    ),
    "unknown_com_stream_conta_como_fila": _monitor(
        [mon("unknown", 0, 0, "waiting for stream")] * 40 + [DONE, "success\n"]
    ),
    "unknown_em_maiusculas": _monitor([mon("UNKNOWN")] * 37),
    # --- Falha de telemetria: tenta de novo em 5 s, sem limite ---
    "telemetria_falha_e_volta": _monitor(
        [EXIT_1, {"raise": "OSError: caiu"}, EXIT_1, mon("running", 1024, 1), EXIT_1, DONE, "success\n"]
    ),
    "telemetria_falha_sem_limite": _monitor([EXIT_1] * 50),
    "ssh_cai_no_meio_e_reconecta": _monitor(
        [
            mon("running", 1024, 1),
            {"raise": "OSError: conexão caiu", "raise_at": "read_stdout"},
            mon("running", 2048, 2),
            {"stdout": "", "stderr": "nsdchat: daemon busy\n", "exit": 1},
            mon("completed", 4096, 3),
            "success\n",
        ],
        config=ssh_config(),
    ),
    "ssh_cai_na_consulta_de_conclusao": _monitor(
        [DONE, {"raise": "OSError: conexão caiu", "raise_at": "exec"}], config=ssh_config()
    ),
    "ssh_transporte_inativo_no_meio": _monitor(
        [mon("running", 1024, 1), mon("running", 2048, 2), DONE, "success\n"],
        config=ssh_config(),
        ssh={"transports": ["active", "inactive", "active"]},
    ),
    # --- Velocidade: texto do P5, depois variação de KB, depois média ---
    "velocidade_do_report_mb_sec": _one(mon("running", 1048576, 10, "198.38 MB/sec")),
    "velocidade_do_report_gb_com_virgula": _one(mon("running", 1048576, 10, "1,5 GB/s")),
    "velocidade_do_report_kb": _one(mon("running", 1048576, 10, "512 KB/sec")),
    "velocidade_do_report_minusculas": _one(mon("running", 1048576, 10, "rate: 80.5mb/s")),
    "velocidade_do_report_invalida_cai_na_media": _one(mon("running", 1048576, 10, "1.2.3 MB/s")),
    "velocidade_zero_no_report_cai_na_media": _one(mon("running", 1048576, 10, "0 MB/sec")),
    "velocidade_fora_da_linha_p5_mon": _one("throughput 77 MB/s\n" + mon("running", 1048576, 10)),
    "velocidade_por_variacao_de_kb": _monitor(
        [
            mon("running", 1048576, 1),
            mon("running", 2097152, 2),
            mon("running", 2097152, 2),
            DONE,
            "success\n",
        ]
    ),
    "velocidade_com_kb_diminuindo": _monitor(
        [mon("running", 2097152, 2), mon("running", 1048576, 1), DONE, "success\n"]
    ),
    "decorrido_zero_no_primeiro_ciclo": _one({"stdout": mon("running", 1048576, 10, "40%"), "took": 0.0}),
    "decorrido_zero_sem_kb": _one({"stdout": mon("running", 0, 0, "40%"), "took": 0.0}, total=0),
    "ciclos_sem_tempo_entre_eles": _monitor(
        [{"stdout": mon("running", 1024 * n, n), "took": -5.0} for n in range(1, 4)] + [DONE, "success\n"]
    ),
    "velocidade_sem_kb_fica_zero": _one(mon("running", 0, 0)),
    # --- Bytes e percentual: KB do job, texto do report, teto de 99 e "%" explícito ---
    "bytes_do_report_gb": _one(mon("running", 0, 0, "151.34 GB written"), total=200 * GIB),
    "bytes_do_report_tb": _one(mon("running", 0, 0, "2 TB"), total=4096 * GIB),
    "bytes_do_report_mb_com_virgula": _one(mon("running", 0, 0, "512,5 MB copied"), total=GIB),
    "bytes_do_report_ignora_velocidade": _one(mon("running", 0, 0, "120 MB/sec e 3 GB"), total=6 * GIB),
    "bytes_do_report_so_velocidade": _one(mon("running", 0, 0, "120 MB/sec"), total=6 * GIB),
    "bytes_do_report_invalidos": _one(mon("running", 0, 0, "1.2.3 GB"), total=6 * GIB),
    "pct_teto_99": _one(mon("running", TOTAL_KB * 2, 100)),
    "pct_do_report_maior_que_o_calculado": _one(mon("running", 1048576, 10, "progress 45%")),
    "pct_do_report_menor_que_o_calculado": _one(mon("running", TOTAL_KB // 2, 10, "progress 5%")),
    "pct_percent_done": _one(mon("running", 0, 0, "Percent Done: 77")),
    "pct_do_report_acima_de_100": _one(mon("running", 1048576, 10, "150% of estimate")),
    "pct_total_zero": _one(mon("running", 1048576, 10), total=0),
    "pct_total_zero_com_report": _one(mon("running", 0, 0, "30% 2 GB"), total=0),
    # --- Tempo restante: bytes/velocidade, proporção do percentual, estimativa da configuração ---
    "eta_pela_estimativa_da_configuracao": _one(mon("running", 0, 0)),
    "eta_pela_estimativa_ja_estourada": _one(
        {"stdout": mon("running", 0, 0), "took": 500.0}, total=1024, files=1, overhead=0.5
    ),
    "eta_pelo_percentual": _one(mon("running", 0, 0, "25%")),
    "eta_sem_arquivos_e_sem_total": _one(mon("running", 0, 0), total=0, files=0),
    "eta_com_overhead_alto": _one(mon("running", 0, 0), files=100000, overhead=2.5),
    # --- Log periódico de "Gravando": só quando int(decorrido) % 15 < 5 ---
    "log_periodico_de_gravacao": _monitor(
        [mon("running", 1024 * n, n) for n in range(1, 13)] + [DONE, "success\n"]
    ),
    "log_periodico_com_ciclos_lentos": _monitor(
        [{"stdout": mon("running", 4096 * n, n), "took": 2.5 * n} for n in range(1, 9)] + [DONE, "success\n"]
    ),
    # --- Parâmetros estranhos ---
    "velocidade_configurada_zero_divide_por_zero": _monitor([mon("running", 1024, 1)], speed=0),
    "velocidade_configurada_zero_ponto_zero": _monitor([mon("running", 1024, 1)], speed=0.0),
    "velocidade_configurada_zero_com_telemetria_falhando": _monitor([EXIT_1, EXIT_1], speed=0),
    "velocidade_configurada_negativa": _one(mon("running", 0, 0), speed=-120.0),
    "job_id_vazio": _monitor([DONE, "success\n"], job=""),
    "job_id_com_espaco_e_chaves": _monitor([DONE, "success\n"], job="12 {34}"),
    "job_id_inferido_do_ano": _monitor([mon("unknown")] * 37, job="2024"),
    # --- Rastreador depois do monitor ---
    "rastreador_depois_do_job": scenario(
        [
            call("monitor_job", JOB, TOTAL, 100, 120.0, 0.05, callback=True),
            call("tracker.clear_job"),
            call("tracker.set_action", "Ocioso de novo"),
        ],
        [mon("running", 1048576, 10, "55 MB/s"), DONE, "success\n"],
    ),
    "dois_jobs_no_mesmo_cliente": scenario(
        [
            call("monitor_job", "111", GIB, 1, 120.0, 0.05, callback=True),
            call("monitor_job", "222", GIB, 1, 120.0, 0.05, callback=True),
        ],
        [mon("running", 1024, 1), DONE, "success\n", mon("running", 10, 1), DONE, "warning\n"],
    ),
}


@pytest.fixture(scope="module")
def legado(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """Roda todos os cenários deste arquivo no legado, uma vez, em um subprocesso isolado."""
    base: Path = tmp_path_factory.mktemp("p5_monitor")
    return run_legacy(base, CASOS)


@pytest.mark.parametrize("nome", sorted(CASOS))
def test_monitor_igual_ao_legado(nome: str, legado: dict[str, Any]) -> None:
    """Lotes, relógio, esperas, progresso, rastreador, estados, retorno e logs herdados iguais."""
    run = compare(legado, nome, CASOS[nome])
    assert run.result["responses_used"] == len(CASOS[nome]["responses"])


def _result(legado: dict[str, Any], nome: str) -> Any:
    """Devolve o retorno (ou a exceção) do primeiro passo do cenário no LEGADO."""
    return step_results(legado["results"][nome])[0]


def _state(legado: dict[str, Any], nome: str) -> str:
    """Devolve o estado do job depois do primeiro passo do cenário no LEGADO."""
    return legado["results"][nome]["steps"][0]["job_state"]


def test_mapa_de_conclusao(legado: dict[str, Any]) -> None:
    """success/warning/exception/failure/outro viram os quatro textos que vão para a planilha."""
    assert _result(legado, "final_completed_success") == [True, "Concluido"]
    assert _result(legado, "final_finished_success") == [True, "Concluido"]
    assert _result(legado, "conclusao_warning") == [True, "Concluido com Alerta"]
    assert _result(legado, "conclusao_exception") == [False, "Erro"]
    assert _result(legado, "conclusao_failure") == [False, "Erro"]
    assert _result(legado, "conclusao_em_maiusculas") == [True, "Concluido"]
    assert _result(legado, "conclusao_warning_com_crlf") == [True, "Concluido com Alerta"]
    assert _result(legado, "conclusao_vale_a_ultima_linha") == [False, "Erro"]
    for nome in (
        "conclusao_vazia_vira_unknown",
        "conclusao_so_prompt_vira_unknown",
        "conclusao_desconhecida",
        "conclusao_erro_tcl",
        "conclusao_canal_stdout",
        "conclusao_consulta_falha",
        "conclusao_excecao",
    ):
        assert _result(legado, nome) == [False, "Estado não identificado"], nome
        assert _state(legado, nome) == "Erro", nome
    assert _state(legado, "conclusao_warning") == "Concluído"


def test_stopped_e_cancelado_ainda_consultam_a_conclusao(legado: dict[str, Any]) -> None:
    """Preservado: "stopped", "canceled" e "terminated" encerram o laço e o resultado vem da conclusão."""
    assert _result(legado, "final_stopped_tratado_como_final") == [True, "Concluido"]
    assert _result(legado, "final_stopped_com_warning") == [True, "Concluido com Alerta"]
    assert _result(legado, "final_canceled") == [False, "Erro"]
    assert _result(legado, "final_terminated") == [False, "Erro"]


def test_limite_de_ciclos_unknown(legado: dict[str, Any]) -> None:
    """36 ciclos "unknown" seguidos são tolerados; o 37º devolve erro sem dormir de novo."""
    assert _result(legado, "unknown_36_ciclos_e_segue") == [True, "Concluido"]
    assert sleeps_of(legado["results"]["unknown_36_ciclos_e_segue"]) == [5] * 37
    assert _result(legado, "unknown_37_ciclos_da_erro") == [False, "Estado não identificado"]
    assert sleeps_of(legado["results"]["unknown_37_ciclos_da_erro"]) == [5] * 36
    assert _state(legado, "unknown_37_ciclos_da_erro") == "Erro"
    assert _result(legado, "unknown_em_maiusculas") == [False, "Estado não identificado"]
    assert _result(legado, "unknown_zerado_por_running") == [True, "Concluido"]
    assert _result(legado, "unknown_zerado_por_fila") == [True, "Concluido"]
    assert _result(legado, "unknown_com_stream_conta_como_fila") == [True, "Concluido"]
    assert _result(legado, "unknown_nao_zera_com_falha_nem_status_vazio") == [
        False,
        "Estado não identificado",
    ]


def test_lacos_sem_limite_do_legado(legado: dict[str, Any]) -> None:
    """Preservado: status vazio ou desconhecido e falha de telemetria repetem para sempre, a cada 5 s."""
    for nome in ("telemetria_falha_sem_limite", "status_vazio_nao_entra_em_nenhum_caso"):
        assert _result(legado, nome) == "ScriptExhausted: roteiro de respostas esgotado", nome
        assert sleeps_of(legado["results"][nome]) == [5] * len(CASOS[nome]["responses"]), nome
        assert _state(legado, nome) == "Monitorando Gravação", nome


def test_velocidade_configurada_zero(legado: dict[str, Any]) -> None:
    """Preservado: write_speed_mb=0 levanta ZeroDivisionError no primeiro ciclo com telemetria."""
    assert (
        _result(legado, "velocidade_configurada_zero_divide_por_zero")
        == "ZeroDivisionError: division by zero"
    )
    assert (
        _result(legado, "velocidade_configurada_zero_ponto_zero")
        == "ZeroDivisionError: float division by zero"
    )
    assert _state(legado, "velocidade_configurada_zero_divide_por_zero") == "Monitorando Gravação"
    waiting = legado["results"]["velocidade_configurada_zero_com_telemetria_falhando"]
    assert step_results(waiting)[0].startswith("ScriptExhausted") and sleeps_of(waiting) == [5, 5]


def test_comandos_e_cadencia_do_monitor(legado: dict[str, Any]) -> None:
    """Cada ciclo envia o mesmo lote de 5 comandos, espera 5 s e termina com "Job <id> completion"."""
    result = legado["results"]["fila_gravando_concluido"]
    sent = [event["stdin"] for event in events_of(result, "local.run")]
    cycle = (
        'set st "waiting"; catch {set st [Job 12345 status]}\n'
        "set kb 0; catch {set kb [Job 12345 totalkbytes]}\n"
        "set fl 0; catch {set fl [Job 12345 totalfiles]}\n"
        'set rep ""; catch {set rep [Job 12345 report]}\n'
        'format "P5_MON|%s|%s|%s|%s" $st $kb $fl [string map {"\\n" " "} $rep]\n'
        "exit\n"
    )
    assert sent == [cycle] * 7 + ["Job 12345 completion\nexit\n"]
    assert sleeps_of(result) == [5] * 6


def test_progresso_entregue_a_tela(legado: dict[str, Any]) -> None:
    """O progress_callback recebe as seis chaves, na ordem do legado, e 100 % só no estado final."""
    result = legado["results"]["fila_gravando_concluido"]
    payloads = events_of(result, "progress")
    assert all(event["keys"] == ["job_id", "status", "pct", "elapsed", "eta", "speed"] for event in payloads)
    assert [event["payload"]["status"] for event in payloads] == ["waiting"] * 2 + ["running"] * 4 + [
        "completed"
    ]
    assert payloads[-1]["payload"]["pct"] == 100 and payloads[-2]["payload"]["pct"] == 91
    assert payloads[-2]["payload"]["speed"] == 198.38
    assert _result(legado, "pct_do_report_acima_de_100") == [True, "Concluido"]
    over = events_of(legado["results"]["pct_do_report_acima_de_100"], "progress")[0]["payload"]
    assert over["pct"] == 150


def test_ssh_reconecta_no_meio_do_monitor(legado: dict[str, Any]) -> None:
    """Exceção do transporte no meio do monitor: fecha, espera 5 s e o ciclo seguinte reconecta."""
    result = legado["results"]["ssh_cai_no_meio_e_reconecta"]
    assert step_results(result)[0] == [True, "Concluido"]
    assert [event["client"] for event in events_of(result, "ssh.connect")] == [1, 2]
    assert [event["client"] for event in events_of(result, "ssh.close")] == [1]
    id_u = [event["client"] for event in events_of(result, "ssh.exec") if event["command"] == "id -u"]
    assert id_u == [1, 2]
    assert sleeps_of(result) == [5] * 4

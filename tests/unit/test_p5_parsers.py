"""Unidade: leitura das respostas do nsdchat (p5/tcl/parsers.py e p5/tcl/catalog.py), com casos de borda."""

from __future__ import annotations

import pytest

from storio_archiver.p5.tcl import parsers
from storio_archiver.p5.tcl.parsers import (
    clean_tcl_output,
    parse_catalog_lines,
    parse_catalog_results,
    parse_completion,
    parse_job_id,
    parse_monitor_output,
    parse_pool_list,
    parse_server_address,
    useful_lines,
)

NO_CHANNEL = 'can not find channel named "stdout"'


@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ("", ""),
        ("%", ""),
        ("% \n%\n  %  \n", ""),
        ("% 203.0.113.9\n% \n", "203.0.113.9"),
        ("%203.0.113.9", "203.0.113.9"),
        ("%% dois", "% dois"),
        ("% % tres", "% tres"),
        ("  texto % meio  ", "texto % meio"),
        ("a\r\n% b\r\n%\r\n", "a\nb"),
        ("a\n\n\nb\n\n", "a\n\n\nb"),
        ("\n\n% a\n", "a"),
        ("linha\x0cquebrada", "linha\nquebrada"),
        ("% \n% a\n% \n% b\n", "a\nb"),
    ],
)
def test_clean_tcl_output(raw: str, clean: str) -> None:
    """Linhas só com "%" somem; "%" no começo sai; o resto fica, sem espaços nas pontas."""
    assert clean_tcl_output(raw) == clean


def test_clean_tcl_output_nao_e_idempotente_com_prompt_duplo() -> None:
    """Preservado: cada passada tira só um "%", então limpar duas vezes muda "%% x"."""
    once = clean_tcl_output("%% x")
    assert once == "% x" and clean_tcl_output(once) == "x"


def test_useful_lines_descarta_vazias_e_prompts() -> None:
    """As linhas úteis não são vazias, não começam com "%" e vêm sem espaços nas pontas."""
    assert useful_lines("") == []
    assert useful_lines(" a \n\n% b\n  %c\n d % \n") == ["a", "d %"]


@pytest.mark.parametrize(
    ("stdout", "address"),
    [
        ("203.0.113.9", "203.0.113.9"),
        ("203.0.113.9\n203.0.113.9\n", "203.0.113.9"),
        ("primeira\nsegunda\n", "segunda"),
        (f"{NO_CHANNEL}\n203.0.113.9", "203.0.113.9"),
        (f"203.0.113.9\n{NO_CHANNEL}", "203.0.113.9"),
        ("203.0.113.9\nset addr\ncatch {puts $addr}\nif {1} {}\nexit", "203.0.113.9"),
        ("203.0.113.9\n\n   \n", "203.0.113.9"),
        ("  203.0.113.9  ", "203.0.113.9"),
        ("setting ok", "setting ok"),
        ("catch22", "catch22"),
        ("EXIT", "EXIT"),
    ],
)
def test_parse_server_address_ultima_linha_util(stdout: str, address: str) -> None:
    """O endereço é a última linha que não é eco de comando, "exit" nem erro de canal."""
    parsed = parse_server_address(stdout)
    assert parsed.address == address and parsed.reason == "última linha que não é eco de comando"


@pytest.mark.parametrize(
    ("stdout", "address"),
    [
        ("set addr\nexit", "exit"),
        (NO_CHANNEL, NO_CHANNEL),
        ("catch {puts $addr}\nset addr", "set addr"),
        (f"if {{1}} {{}}\n  {NO_CHANNEL}  \n", NO_CHANNEL),
    ],
)
def test_parse_server_address_sem_linha_util_usa_a_ultima(stdout: str, address: str) -> None:
    """Sem nenhuma linha útil, vale a última linha da resposta, seja ela qual for."""
    parsed = parse_server_address(stdout)
    assert parsed.address == address and parsed.reason == "nenhuma linha útil; usada a última linha"


def test_parse_server_address_com_resposta_vazia_levanta_como_o_legado() -> None:
    """A função só é chamada com resposta não vazia; vazia, o legado também levantaria IndexError."""
    with pytest.raises(IndexError):
        parse_server_address("")


@pytest.mark.parametrize(
    ("stdout", "expected"),
    [
        ("pool1 1 LTO Archive {A B} 1000 10", ("pool1", "1", "LTO", "Archive", 1000, 10, 8)),
        ("pool1 1 LTO Archive A001 1000 10", ("pool1", "1", "LTO", "Archive", 1000, 10, 7)),
        ("pool1 0 LTO Archive {} 0 0", ("pool1", "0", "LTO", "Archive", 0, 0, 7)),
        ("{Meu Pool} 1 LTO Archive A001 1000 10", ("{Meu", "Pool}", "1", "LTO", 1000, 10, 8)),
        ("<empty> 1 {} {} {} 0 0", ("", "1", "{}", "{}", 0, 0, 7)),
        ('"" 1 "" "" "" 5 2', ("", "1", '""', '""', 5, 2, 7)),
        ("{} 1 {} {} {} 0 0", ("{}", "1", "{}", "{}", 0, 0, 7)),
        ("pool1", ("pool1", "1", "", "", 0, 0, 1)),
        ("pool1 0", ("pool1", "0", "", "", 0, 0, 2)),
        ("pool1 1 LTO", ("pool1", "1", "LTO", "", 0, 0, 3)),
        ("pool1 1 LTO 5 6", ("pool1", "1", "LTO", "5", 0, 0, 5)),
        ("a b c d 5 6", ("a", "b", "c", "d", 5, 6, 6)),
        ("pool1 1 LTO Archive A001 muitos 10", ("pool1", "1", "LTO", "Archive", 0, 0, 7)),
        ("pool1 1 LTO Archive A001 1000 poucos", ("pool1", "1", "LTO", "Archive", 1000, 0, 7)),
        ("pool1 1 LTO Archive A001 1000.0 10", ("pool1", "1", "LTO", "Archive", 0, 0, 7)),
        ("pool1 1 LTO Archive A001 -5 +7", ("pool1", "1", "LTO", "Archive", -5, 7, 7)),
        ("pool1 1 LTO Archive A001 1_000 10", ("pool1", "1", "LTO", "Archive", 1000, 10, 7)),
        ("", ("", "1", "", "", 0, 0, 0)),
        ("%\n% \n", ("", "1", "", "", 0, 0, 0)),
        ("primeira 0 x y z 9 9\nultima 1 LTO Archive A 2 1\n", ("ultima", "1", "LTO", "Archive", 2, 1, 7)),
        ("pool1 1 LTO Archive A 2 1\n% ignorada 0 0\n", ("pool1", "1", "LTO", "Archive", 2, 1, 7)),
    ],
)
def test_parse_pool_list(stdout: str, expected: tuple) -> None:
    """Pool, enabled, mediatype e usage pelos 4 primeiros campos; tamanhos pelos 2 últimos (6+ campos)."""
    pool = parse_pool_list(stdout)
    got = (
        pool.pool_name,
        pool.enabled,
        pool.mediatype,
        pool.usage,
        pool.totalsize,
        pool.usedsize,
        pool.parts,
    )
    assert got == expected


def test_parse_pool_list_guarda_a_linha_usada() -> None:
    """A linha escolhida fica no resultado, para o log de decisão."""
    assert parse_pool_list("a\n  pool1 1  \n").last_line == "pool1 1"
    assert parse_pool_list("").last_line == ""


@pytest.mark.parametrize(
    ("stdout", "job_id", "inferred"),
    [
        ("12345", "12345", False),
        ("% 12345\n% \n", "", False),
        (" 12345 \n\n", "12345", False),
        ("sel1\n12345\n", "12345", False),
        ("1", "1", False),
        ("123456789012", "123456789012", False),
        ("٣٤٥٦", "٣٤٥٦", False),
        ("Job 11267 submitted", "11267", True),
        ("(Manual) 11267", "11267", True),
        ("11267.0", "11267", True),
        ("job 22222\nselection 33333 ok\nfim", "33333", True),
        ("12345\ntexto sem numero", "12345", True),
        ("erro 2024-10-11 em 10002", "2024", True),
        ("abc 1234", "1234", True),
        ("abc 12345678", "12345678", True),
        ("abc 123 def", "", False),
        ("abc 123456789 def", "", False),
        ("JOB12345x", "", False),
        ("12345_x", "", False),
        ("", "", False),
        ("%\n% \n", "", False),
        ("% 12345 %", "", False),
        ("12345 %", "12345", True),
        ("12 34", "", False),
        ("-12345", "12345", True),
    ],
)
def test_parse_job_id(stdout: str, job_id: str, inferred: bool) -> None:
    """Última linha só com dígitos é o Job ID; senão, 4 a 8 dígitos isolados, de trás para frente.

    A função recebe a saída já limpa pelo cliente: linha que ainda começa com "%" é descartada.
    """
    parsed = parse_job_id(stdout)
    assert (parsed.job_id, parsed.inferred) == (job_id, inferred)
    assert parsed.reason


def test_parse_job_id_diz_de_qual_linha_saiu() -> None:
    """A linha usada acompanha o resultado (vira o log P5-SUBMIT-PARSE e o aviso do fallback)."""
    assert parse_job_id("a 11111\nb 22222 c\nsem numero").line == "b 22222 c"
    assert parse_job_id("12345").line == "12345"
    assert parse_job_id("nada aqui").line == "nada aqui"


@pytest.mark.parametrize(
    ("out_mon", "expected"),
    [
        ("P5_MON|running|100|2|texto", ("running", 100, 2, "texto")),
        ("P5_MON| RUNNING | 100 | 2 | texto ", ("running", 100, 2, "texto")),
        ("% P5_MON|running|100|2|a|b|c", ("running", 100, 2, "a|b|c")),
        ("P5_MON|running|100|2|", ("running", 100, 2, "")),
        ("P5_MON|running|100|2", ("running", 100, 2, "")),
        ("P5_MON|running|100", ("running", 100, 0, "")),
        ("P5_MON|running", ("running", 0, 0, "")),
        ("P5_MON|running|abc|def|x", ("running", 0, 0, "x")),
        ("P5_MON|running|10.5|1e3|x", ("running", 0, 0, "x")),
        ("P5_MON|running|-5|+7|x", ("running", -5, 7, "x")),
        ("P5_MON|completed|1|1|um\nP5_MON|running|2|2|dois", ("completed", 1, 1, "um")),
        ("lixo\nP5_MON|stopped|1|1|x\n", ("stopped", 1, 1, "x")),
        ("P5_MON|paused|1|1|x", ("paused", 1, 1, "x")),
    ],
)
def test_parse_monitor_output_com_linha_p5_mon(out_mon: str, expected: tuple) -> None:
    """Status em minúsculas, KB e arquivos inteiros (ou 0) e o report como o 5º campo em diante."""
    reading = parse_monitor_output(out_mon)
    assert (reading.status, reading.current_kb, reading.current_files, reading.report_text) == expected
    assert reading.source == "linha P5_MON"


@pytest.mark.parametrize(
    ("out_mon", "status", "kb"),
    [
        ("", "waiting", 0),
        ("nada", "waiting", 0),
        ("running", "running", 0),
        ("  COMPLETED  \nrunning", "completed", 0),
        ("texto running texto", "waiting", 0),
        ("P5_MON|waiting|5|1|x\nrunning", "running", 5),
        ("P5_MON|unknown|0|0|", "unknown", 0),
        ("P5_MON|unknown|0|0|\nstopped", "stopped", 0),
        ("P5_MON||7|0|", "", 7),
        ("P5_MON|", "", 0),
        ("P5_MON||0|0|\nfinished", "finished", 0),
        ("queued", "waiting", 0),
        ("hold", "waiting", 0),
    ],
)
def test_parse_monitor_output_fallback(out_mon: str, status: str, kb: int) -> None:
    """Status "unknown", "waiting" ou vazio: procura uma palavra de status e o report vira a saída toda."""
    reading = parse_monitor_output(out_mon)
    assert (reading.status, reading.current_kb) == (status, kb)
    assert reading.report_text == out_mon
    assert reading.source.endswith("(report = saída inteira)")


def test_parse_monitor_output_palavras_de_status() -> None:
    """A lista de palavras aceitas no fallback é a do legado (sem "queued", "hold" nem "unknown")."""
    assert parsers.STATUS_WORDS == (
        "running",
        "completed",
        "finished",
        "started",
        "stopped",
        "canceled",
        "terminated",
        "waiting",
        "scheduled",
        "pending",
    )
    assert parsers.FALLBACK_STATUSES == ("unknown", "waiting", "")


@pytest.mark.parametrize(
    ("out_comp", "code", "found"),
    [
        ("success", "success", True),
        ("% SUCCESS \n% \n", "unknown", False),
        (" SUCCESS \n\n", "success", True),
        ("Warning\r\n", "warning", True),
        ("success\nfailure\n", "failure", True),
        ("exception", "exception", True),
        ("", "unknown", False),
        ("%\n % \n", "unknown", False),
        ("unknown", "unknown", True),
        ("texto qualquer", "texto qualquer", True),
        ("success\n%% resto", "success", True),
    ],
)
def test_parse_completion(out_comp: str, code: str, found: bool) -> None:
    """O código é a última linha útil em minúsculas; sem linha útil, "unknown"."""
    assert parse_completion(out_comp) == (code, found)


def test_parse_catalog_results_registros() -> None:
    """Cada linha RESULT| com 3+ campos vira um registro; volumes só quando o status é "indexed"."""
    stdout = (
        "RESULT|/a/b|indexed|A001 A002|1758500000|140660178944\n"
        "% RESULT|/c d|unknown|X|1|0\n"
        "RESULT| /e | INDEXED \n"
        "RESULT|/f|error|handle not found\n"
        "RESULT|/g|error\n"
    )
    assert parse_catalog_results(stdout) == {
        "/a/b": {
            "indexed": True,
            "status": "indexed",
            "volumes": ["A001", "A002"],
            "btime": "1758500000",
            "size": "140660178944",
            "error": "",
        },
        "/c d": {
            "indexed": False,
            "status": "unknown",
            "volumes": [],
            "btime": "1",
            "size": "0",
            "error": "",
        },
        "/e": {"indexed": True, "status": "indexed", "volumes": [], "btime": "", "size": "", "error": ""},
        "/f": {
            "indexed": False,
            "status": "error",
            "volumes": [],
            "btime": "",
            "size": "",
            "error": "handle not found",
        },
        "/g": {
            "indexed": False,
            "status": "error",
            "volumes": [],
            "btime": "",
            "size": "",
            "error": "Erro no P5",
        },
    }


def test_parse_catalog_results_ignora_o_que_nao_e_result() -> None:
    """Sem RESULT|, com menos de 3 campos ou com "%%" na frente, a linha não gera registro."""
    assert parse_catalog_results("") == {}
    assert parse_catalog_results("invalid command name\n%\n\n") == {}
    assert parse_catalog_results("RESULT\nRESULT|\nRESULT|/a\n") == {}
    assert parse_catalog_results("%% RESULT|/a|indexed|A|1|2\nresult|/a|indexed\n") == {}


def test_parse_catalog_results_caminho_repetido_vale_a_ultima_linha() -> None:
    """A proc devolve cada resultado duas vezes (puts e return); a última linha de um caminho vence."""
    stdout = "RESULT|/a|indexed|A|1|2\nRESULT|/a|unknown|||0\n"
    assert parse_catalog_results(stdout)["/a"]["status"] == "unknown"
    assert [item.kind for item in parse_catalog_lines(stdout)] == ["indexed", "not_found"]


def test_parse_catalog_lines_mensagens_do_legado() -> None:
    """Cada linha carrega o nível, a mensagem e o detalhe que o scanner do legado registrava."""
    stdout = (
        "RESULT|/Volumes/v/PASTA A|indexed|A001|1|2\n"
        "RESULT|/Volumes/v/PASTA B/|unknown|||0\n"
        "RESULT|/Volumes/v/PASTA C|error|falhou\n"
        "linha solta\n"
        "RESULT|curta\n"
        "\n"
    )
    lines = parse_catalog_lines(stdout)
    assert [(item.kind, item.log_level) for item in lines] == [
        ("indexed", "info"),
        ("not_found", "info"),
        ("error", "error"),
        ("output", "debug"),
        ("short", ""),
    ]
    assert lines[0].log_msg == "P5 Consulta: 'PASTA A' -> INDEXED, Bytes=2, Fitas='A001'"
    assert lines[0].log_dev == "path='/Volumes/v/PASTA A'"
    assert lines[1].log_msg == "P5 Consulta: '' -> NÃO ENCONTRADO NO CATÁLOGO (status=unknown)"
    assert lines[2].log_msg == "P5 Consulta: 'PASTA C' -> ERRO: falhou"
    assert lines[3].log_msg == "P5 saída nsdchat: linha solta" and lines[3].record is None
    assert lines[4].record is None and lines[4].log_msg == ""


def test_parse_catalog_lines_nome_da_pasta_com_regra_do_windows() -> None:
    """O nome da pasta no log usa a regra do Windows em qualquer sistema (barra invertida também separa)."""
    (line,) = parse_catalog_lines("RESULT|/Volumes/v/a\\b|indexed|A|1|2")
    assert line.log_msg.startswith("P5 Consulta: 'b' ->") and line.path == "/Volumes/v/a\\b"

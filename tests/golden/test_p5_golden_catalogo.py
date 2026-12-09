"""Golden do P5, catálogo: a proc check_entry e o parse de RESULT| iguais aos do scanner do legado."""

from __future__ import annotations

import unicodedata
from pathlib import Path
from typing import Any

import pytest

from storio_archiver.p5.tcl.parsers import parse_catalog_results
from storio_archiver.p5.tcl.scripts import CHECK_ENTRY_PROC, catalog_commands

from .p5_support import first_difference, run_legacy_catalog, run_new_catalog

A = "/Volumes/acervo/01_CLIENTE/260922_PROJETO"
B = "/Volumes/acervo/02 CLIENTE/PASTA COM ESPAÇO"
C = "/Volumes/acervo/03_CLIENTE/SEM_RESPOSTA"
NFD = unicodedata.normalize("NFD", "/Volumes/acervo/Produção/Ação")
BRACES = "/Volumes/acervo/a{b}c/{aberta/fechada}"
SYMBOLS = '/Volumes/acervo/[x] $y;z|w\\v"u'


def _case(paths: list[str], stdout: str = "", jobs: Any = None, success: bool = True) -> dict[str, Any]:
    """Monta um caso: caminhos consultados, mapa caminho -> Job ID e a resposta do nsdchat."""
    return {"paths": paths, "path_to_job": jobs, "stdout": stdout, "success": success}


CASOS: dict[str, dict[str, Any]] = {
    # --- Montagem dos comandos: a proc e um check_entry por caminho ---
    "sem_caminhos": _case([]),
    "um_caminho_sem_job": _case([A], f"RESULT|{A}|indexed|A001|1758500000|140660178944\n"),
    "varios_caminhos_com_jobs": _case(
        [A, B, C], f"RESULT|{A}|indexed|A001 A002|1758500000|100\n", {A: "11267", B: "(Manual) 11268", C: ""}
    ),
    "job_decimal_perde_o_ponto": _case([A, B], "", {A: "11267.0", B: 11268.0}),
    "job_numerico_e_nulo": _case([A, B, C], "", {A: 11267, B: None, C: " 12 34 "}),
    "job_de_caminho_fora_do_mapa": _case([A, B], "", {C: "999"}),
    "mapa_vazio": _case([A], "", {}),
    "caminho_com_chaves": _case([BRACES], f"RESULT|{BRACES}|indexed|A001|1|2\n", {BRACES: "5"}),
    "caminho_com_simbolos": _case([SYMBOLS], f"RESULT|{SYMBOLS}|unknown|||0\n"),
    "caminho_nfd": _case([NFD], f"RESULT|{NFD}|indexed|A001|1|2\n"),
    "caminho_com_barra_final_e_vazio": _case([A + "/", "", " ", "pasta relativa"], ""),
    "caminho_repetido": _case([A, A], f"RESULT|{A}|unknown|||0\nRESULT|{A}|indexed|A001|1|2\n"),
    # --- Parse das linhas RESULT| ---
    "duas_linhas_por_caminho_puts_e_return": _case(
        [A, B],
        f"RESULT|{A}|indexed|A001|1758500000|100\n% RESULT|{A}|indexed|A001|1758500000|100\n"
        f"RESULT|{B}|unknown|||0\n% RESULT|{B}|unknown|||0\n",
    ),
    "duplicada_com_valores_diferentes_vale_a_ultima": _case(
        [A], f"RESULT|{A}|indexed|A001|1|100\nRESULT|{A}|indexed|B002 B003|2|200\n"
    ),
    "duplicada_indexed_depois_unknown": _case(
        [A], f"RESULT|{A}|indexed|A001|1|100\nRESULT|{A}|unknown|||0\n"
    ),
    "sem_nenhuma_linha_result": _case([A, B], 'invalid command name "ArchiveEntry"\n    while executing\n'),
    "resposta_vazia": _case([A], ""),
    "so_prompts": _case([A], "%\n% \n   \n"),
    "linha_com_prompt_e_crlf": _case([A], f"% RESULT|{A}|indexed|A001|1|2\r\n% \r\n"),
    "prompt_duplo_nao_e_result": _case([A], f"%% RESULT|{A}|indexed|A001|1|2\n"),
    "menos_de_tres_campos": _case([A], f"RESULT|{A}\nRESULT|\nRESULT\n"),
    "tres_campos": _case([A], f"RESULT|{A}|indexed\n"),
    "quatro_campos": _case([A], f"RESULT|{A}|indexed|A001\n"),
    "campos_a_mais": _case([A], f"RESULT|{A}|indexed|A001|1|2|sobra|mais\n"),
    "volumes_com_espaco": _case([A], f"RESULT|{A}|indexed|A001 A002  A003|1|2\n"),
    "volumes_em_lista_tcl": _case([A], f"RESULT|{A}|indexed|{{A B}} C001|1|2\n"),
    "volumes_ignorados_quando_nao_indexado": _case([A], f"RESULT|{A}|unknown|A001|1|2\n"),
    "status_em_maiusculas_e_com_espacos": _case(
        [A, B], f"RESULT| {A} | INDEXED | A001 | 1 | 2 \nRESULT|{B}|Unknown|||0\n"
    ),
    "status_vazio": _case([A], f"RESULT|{A}||A001|1|2\n"),
    "status_outro": _case([A], f"RESULT|{A}|archived|A001|1|2\n"),
    "status_error_com_mensagem": _case([A], f"RESULT|{A}|error|handle not found|x|y\n"),
    "status_error_com_mensagem_vazia": _case([A], f"RESULT|{A}|error|  |x|y\n"),
    "status_error_sem_mensagem": _case([A], f"RESULT|{A}|error\n"),
    "caminho_que_nao_foi_pedido": _case([A], f"RESULT|{C}|indexed|A001|1|2\n"),
    "caminho_com_barra_vertical_quebra_os_campos": _case(
        ["/Volumes/acervo/a|b"], "RESULT|/Volumes/acervo/a|b|indexed|A001|1|2\n"
    ),
    "caminho_devolvido_com_barra_final": _case([A], f"RESULT|{A}/|indexed|A001|1|2\n"),
    "caminho_com_barra_invertida_no_nome": _case([A], "RESULT|/Volumes/acervo/a\\b|indexed|A001|1|2\n"),
    "tamanho_zero_e_btime_vazio": _case([A], f"RESULT|{A}|indexed|||0\n"),
    "saida_misturada_com_outras_linhas": _case(
        [A, B],
        f'can not find channel named "stdout"\n% RESULT|{A}|indexed|A001|1|2\nlinha solta\n'
        f"  RESULT|{B}|unknown|||0  \nRESULTADO|x|indexed\n",
    ),
    # --- Falha da consulta: os comandos são os mesmos (o tratamento do erro é da varredura) ---
    "consulta_falha": _case([A, B], "Erro SSH: conexão caiu", {A: "1"}, success=False),
}


@pytest.fixture(scope="module")
def legado(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """Roda query_p5_indexing do scanner do legado para todos os casos, em um subprocesso isolado."""
    base: Path = tmp_path_factory.mktemp("p5_catalogo")
    return run_legacy_catalog(base, CASOS)


@pytest.mark.parametrize("nome", sorted(CASOS))
def test_comandos_do_catalogo_iguais_ao_legado(nome: str, legado: dict[str, Any]) -> None:
    """catalog_commands devolve, byte a byte, a lista tcl_commands que o scanner do legado monta."""
    legacy, new = legado[nome], run_new_catalog(CASOS[nome])
    assert legacy["calls"] == 1
    assert new["commands"] == legacy["commands"]
    assert new["commands_hex"] == legacy["commands_hex"]
    assert len(new["commands"]) == 1 + len(CASOS[nome]["paths"])


@pytest.mark.parametrize("nome", sorted(name for name, case in CASOS.items() if case["success"]))
def test_parse_do_catalogo_igual_ao_legado(nome: str, legado: dict[str, Any]) -> None:
    """parse_catalog_results sobre os padrões dá o mesmo dicionário, e as linhas geram os mesmos logs."""
    legacy, new = legado[nome], run_new_catalog(CASOS[nome])
    assert not first_difference(legacy["results"], new["results"])
    final = legacy["logs"][-1]
    assert final[0] == "SUCCESS" and final[1].startswith("Consulta de índices no P5 concluída com sucesso")
    assert not first_difference(legacy["logs"][:-1], new["logs"])


def test_proc_check_entry_e_o_primeiro_comando(legado: dict[str, Any]) -> None:
    """A proc enviada é a do legado, em uma linha só, e cada caminho vira um check_entry entre chaves."""
    commands = legado["varios_caminhos_com_jobs"]["commands"]
    assert commands[0] == CHECK_ENTRY_PROC and "\n" not in CHECK_ENTRY_PROC
    assert commands[0].startswith('proc check_entry {orig_p job_id} { set h "";')
    assert commands[1:] == [
        f"check_entry {{{A}}} {{11267}}",
        f"check_entry {{{B}}} {{11268}}",
        f"check_entry {{{C}}} {{}}",
    ]
    assert legado["caminho_com_chaves"]["commands"][1] == (
        "check_entry {/Volumes/acervo/a\\{b\\}c/\\{aberta/fechada\\}} {5}"
    )


def test_job_decimal_vira_outro_numero(legado: dict[str, Any]) -> None:
    """Preservado: o Job ID perde tudo o que não é dígito ("11267.0" vira "112670")."""
    commands = legado["job_decimal_perde_o_ponto"]["commands"]
    assert commands[1].endswith("{112670}") and commands[2].endswith("{112680}")
    assert catalog_commands([A], {A: "11267.0"})[1].endswith("{112670}")
    assert legado["job_numerico_e_nulo"]["commands"][1:] == [
        f"check_entry {{{A}}} {{11267}}",
        f"check_entry {{{B}}} {{}}",
        f"check_entry {{{C}}} {{1234}}",
    ]


def test_parse_devolve_so_o_que_veio_na_resposta(legado: dict[str, Any]) -> None:
    """Linha sem RESULT| ou com menos de 3 campos não gera registro; caminho repetido fica com a última."""
    assert parse_catalog_results("") == {}
    assert parse_catalog_results(CASOS["menos_de_tres_campos"]["stdout"]) == {}
    assert parse_catalog_results(CASOS["sem_nenhuma_linha_result"]["stdout"]) == {}
    last = parse_catalog_results(CASOS["duplicada_com_valores_diferentes_vale_a_ultima"]["stdout"])
    assert last == {
        A: {
            "indexed": True,
            "status": "indexed",
            "volumes": ["B002", "B003"],
            "btime": "2",
            "size": "200",
            "error": "",
        }
    }
    assert legado["duplicada_com_valores_diferentes_vale_a_ultima"]["results"] == last
    assert legado["caminho_que_nao_foi_pedido"]["results"][C]["indexed"] is True
    assert legado["volumes_em_lista_tcl"]["results"][A]["volumes"] == ["{A", "B}", "C001"]
    assert legado["consulta_falha"]["results"][A]["error"] == "Erro SSH: conexão caiu"

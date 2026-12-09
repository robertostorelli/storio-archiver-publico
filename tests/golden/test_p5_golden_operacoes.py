"""Golden do P5, operações: conexão, fita e submissão interpretam cada resposta como o legado."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from .p5_support import call, compare, events_of, run_legacy, scenario, ssh_config, step_results

PLAN = "10002"
CLIENT = "localhost"
SRC = "/Volumes/acervo/01_CLIENTE/260922_PROJETO"
GIB = 1024**3
NO_CHANNEL = 'can not find channel named "stdout"'
TCL_ERROR = (
    'invalid command name "ArchiveSelection"\n'
    '    while executing\n"ArchiveSelection create localhost 10002"\n'
    "    (file line 20241122 de /Volumes/acervo/2024-10-11 PROJETO 987654321)\n"
)
EXIT_2 = {"stdout": "", "stderr": "nsdchat: connection refused " + "x" * 90 + "\n", "exit": 2}


def _conn(*responses: Any, **extra: Any) -> dict[str, Any]:
    """Monta um cenário de check_connection com a resposta dada."""
    return scenario([call("check_connection")], responses, **extra)


def _tape(response: Any, required: int = 10 * GIB, plan: Any = PLAN, **extra: Any) -> dict[str, Any]:
    """Monta um cenário de check_tape_space com a resposta dada."""
    return scenario([call("check_tape_space", plan, required)], [response], **extra)


def _submit(response: Any, path: str = SRC, plan: Any = PLAN, client: Any = CLIENT) -> dict[str, Any]:
    """Monta um cenário de archive_folder com a resposta dada."""
    return scenario([call("archive_folder", plan, client, path)], [response])


CASOS: dict[str, dict[str, Any]] = {
    # --- check_connection: endereço pela última linha útil ---
    "conn_endereco_simples": _conn("203.0.113.9\n"),
    "conn_com_prompts": _conn("% 203.0.113.9\n% 203.0.113.9\n% \n"),
    "conn_crlf": _conn("% 203.0.113.9\r\n% \r\n"),
    "conn_vazia": _conn(""),
    "conn_so_prompt": _conn("%"),
    "conn_so_prompts_e_brancos": _conn("% \n%\n   \n"),
    "conn_canal_stdout_antes_do_endereco": _conn(f"{NO_CHANNEL}\n203.0.113.9\n"),
    "conn_canal_stdout_depois_do_endereco": _conn(f"% 203.0.113.9\n% {NO_CHANNEL}\n"),
    "conn_so_canal_stdout": _conn(f"% {NO_CHANNEL}\n"),
    "conn_so_ecos_de_comando": _conn("set addr\ncatch {puts $addr}\nif {1} {}\nexit\n"),
    "conn_eco_depois_do_endereco": _conn("203.0.113.9\nset addr\nexit\n"),
    "conn_erro_tcl_vale_como_conectado": _conn('invalid command name "srvinfo"\n'),
    "conn_falha_com_stderr_em_branco": _conn({"stderr": "  \n", "exit": 1}),
    "conn_falha_sem_texto_nenhum": _conn({"stdout": None, "stderr": None, "exit": 1}),
    "conn_saida_diferente_de_zero": _conn(EXIT_2),
    "conn_excecao_do_processo": _conn({"raise": "FileNotFoundError: nsdchat não encontrado"}),
    "conn_por_ssh": _conn("% 203.0.113.9\r\n% \r\n", config=ssh_config()),
    "conn_por_ssh_sem_resposta": _conn("", config=ssh_config()),
    # --- check_tape_space: lista Tcl lida por split() da última linha ---
    "fita_com_espaco_de_sobra": _tape("pool1 1 LTO Archive {A001 A002} 2147483648 1024\n"),
    "fita_com_prompts": _tape("% pool1 1 LTO Archive {A001 A002} 2147483648 1024\n% \n"),
    "fita_crlf": _tape("% pool1 1 LTO Archive {A001 A002} 2147483648 1024\r\n% \r\n"),
    "fita_linha_com_prompt_duplo_e_ignorada": _tape("pool1 1 LTO Archive A001 2147483648 0\n%% resto 1 2\n"),
    "fita_espaco_insuficiente": _tape("pool1 1 LTO Archive {A001 A002} 1048576 1048000\n"),
    "fita_espaco_exato": _tape("pool1 1 LTO Archive A001 1024 0\n", required=1024 * 1024),
    "fita_espaco_falta_um_byte": _tape("pool1 1 LTO Archive A001 1024 0\n", required=1024 * 1024 + 1),
    "fita_totalsize_zero_sob_demanda": _tape("pool1 1 LTO Archive {} 0 0\n"),
    "fita_usado_maior_que_total": _tape("pool1 1 LTO Archive A001 100 500\n"),
    "fita_pool_desabilitado": _tape("pool1 0 LTO Archive {A001} 2147483648 0\n"),
    "fita_pool_vazio_empty": _tape("<empty> 1 {} {} {} 0 0\n"),
    "fita_pool_aspas_vazias": _tape('"" 1 "" "" "" 0 0\n'),
    "fita_pool_chaves_vazias_vira_nome": _tape("{} 1 {} {} {} 0 0\n"),
    "fita_pool_com_espaco_no_nome": _tape("{Pool LTO 8} 1 LTO Archive {A001 A002} 2147483648 1024\n"),
    "fita_pool_com_espaco_desloca_enabled": _tape("{Meu Pool} 0 LTO Archive A001 2147483648 0\n"),
    "fita_tabs_e_espacos_repetidos": _tape("  pool1 \t 1   LTO\tArchive   A001  2147483648\t 1024  \n"),
    "fita_volumes_em_lista": _tape("pool1 1 LTO Archive {A001 A002 A003} 2147483648 1024\n"),
    "fita_totalsize_nao_numerico": _tape("pool1 1 LTO Archive A001 muitos 1024\n"),
    "fita_usedsize_nao_numerico": _tape("pool1 1 LTO Archive A001 1048576 poucos\n"),
    "fita_tamanhos_decimais": _tape("pool1 1 LTO Archive A001 2147483648.0 0\n"),
    "fita_so_o_nome_do_pool": _tape("pool1\n"),
    "fita_cinco_campos_nao_le_tamanhos": _tape("pool1 1 LTO 5 6\n"),
    "fita_resposta_vazia": _tape(""),
    "fita_so_prompt": _tape("%"),
    "fita_erro_tcl_vira_nome_de_pool": _tape('can\'t read "plan": no such variable\n'),
    "fita_canal_stdout_na_ultima_linha": _tape(f"pool1 1 LTO Archive A001 0 0\n{NO_CHANNEL}\n"),
    "fita_consulta_falha_aprova": _tape(EXIT_2),
    "fita_consulta_falha_sem_texto_nenhum": _tape({"stdout": None, "stderr": None, "exit": 1}),
    "fita_consulta_falha_sem_detalhes": _tape({"exit": 1}),
    "fita_excecao_aprova": _tape({"raise": "OSError: nsdchat travou"}),
    "fita_por_ssh_falha_aprova": _tape({"stderr": "permission denied\n", "exit": 126}, config=ssh_config()),
    "fita_zero_bytes_pedidos": _tape("pool1 1 LTO Archive A001 1024 1024\n", required=0),
    "fita_plano_com_outro_id": _tape("pool1 1 LTO Archive A001 0 0\n", plan="10005"),
    "fita_plano_vazio": _tape("pool1 1 LTO Archive A001 0 0\n", plan=""),
    "fita_plano_numerico": _tape("pool1 1 LTO Archive A001 0 0\n", plan=10002),
    # --- archive_folder: Job ID pela última linha útil e fallback por regex ---
    "submit_id_limpo": _submit("12345\n"),
    "submit_id_com_prompts": _submit("% sel1\n% \n% 12345\n% 12345\n% \n"),
    "submit_id_crlf": _submit("% 12345\r\n% \r\n"),
    "submit_id_de_tres_digitos": _submit("123\n"),
    "submit_id_de_nove_digitos": _submit("123456789\n"),
    "submit_id_com_digitos_arabicos": _submit("١٢٣٤٥\n"),
    "submit_id_com_digitos_sobrescritos": _submit("²³\n"),
    "submit_falha_sem_texto_nenhum": _submit({"stdout": None, "stderr": None, "exit": 1}),
    "submit_id_com_texto_usa_regex": _submit("Job 11267 submitted\n"),
    "submit_id_manual_entre_parenteses": _submit("(Manual) 11267\n"),
    "submit_id_decimal_usa_regex": _submit("11267.0\n"),
    "submit_regex_pega_a_ultima_linha_com_numero": _submit("job 22222\nselection 33333 ok\nfim\n"),
    "submit_erro_tcl_com_numeros_vira_job_falso": _submit(TCL_ERROR),
    "submit_erro_com_ano_no_caminho_vira_job_falso": _submit(
        'couldn\'t open "/Volumes/acervo/2024-10 PROJETO": no such file or directory\n'
    ),
    "submit_canal_stdout_com_id_antes": _submit(f"12345\n{NO_CHANNEL}\n"),
    "submit_numero_colado_em_letras_nao_vale": _submit("erro em JOB12345x e 123 e 123456789\n"),
    "submit_resposta_vazia": _submit(""),
    "submit_so_prompt": _submit("%"),
    "submit_sem_numero": _submit("selection rejected\n"),
    "submit_saida_diferente_de_zero": _submit(EXIT_2),
    "submit_excecao": _submit({"raise": "OSError: nsdchat travou"}),
    # --- archive_folder: plano e cliente (padrões "10002" e "localhost") e nome da pasta na descrição ---
    "submit_plano_e_cliente_padrao": _submit("12345\n"),
    "submit_outro_plano_e_cliente": _submit("12345\n", plan="10005", client="p5-cliente.exemplo"),
    "submit_cliente_com_espaco": _submit("12345\n", client="cliente de teste"),
    "submit_plano_e_cliente_vazios": _submit("12345\n", plan="", client=""),
    "submit_caminho_com_barra_final": _submit("12345\n", path=SRC + "/"),
    "submit_caminho_com_varias_barras_finais": _submit("12345\n", path=SRC + "///"),
    "submit_caminho_raiz": _submit("12345\n", path="/"),
    "submit_caminho_vazio": _submit("12345\n", path=""),
    "submit_caminho_com_barra_invertida": _submit("12345\n", path="/Volumes/acervo/a\\b\\PASTA FINAL"),
    "submit_caminho_com_dois_pontos": _submit("12345\n", path="Y:PASTA"),
    # --- Sequência do fluxo: conexão, fita e submissão no mesmo cliente ---
    "fluxo_ate_a_submissao": scenario(
        [
            call("check_connection"),
            call("convert_path", "Y:\\01_CLIENTE\\260922_PROJETO"),
            call("check_tape_space", PLAN, 5 * GIB),
            call("archive_folder", PLAN, CLIENT, {"ref": 1}),
            call("close"),
        ],
        ["% 203.0.113.9\n", "% pool1 1 LTO Archive {A001} 0 0\n", "% 12345\n"],
    ),
    "fluxo_ate_a_submissao_por_ssh": scenario(
        [
            call("check_connection"),
            call("convert_path", "Y:\\01_CLIENTE\\260922_PROJETO"),
            call("check_tape_space", PLAN, 5 * GIB),
            call("archive_folder", PLAN, CLIENT, {"ref": 1}),
            call("close"),
        ],
        ["% 203.0.113.9\n", "% pool1 1 LTO Archive {A001} 0 0\n", "% 12345\n"],
        ssh_config(),
    ),
}


@pytest.fixture(scope="module")
def legado(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """Roda todos os cenários deste arquivo no legado, uma vez, em um subprocesso isolado."""
    base: Path = tmp_path_factory.mktemp("p5_operacoes")
    return run_legacy(base, CASOS)


@pytest.mark.parametrize("nome", sorted(CASOS))
def test_operacao_igual_ao_legado(nome: str, legado: dict[str, Any]) -> None:
    """Lote enviado, retorno, estados, rastreador e logs herdados iguais ao legado."""
    run = compare(legado, nome, CASOS[nome])
    assert run.result["responses_used"] == len(CASOS[nome]["responses"])


def _result(legado: dict[str, Any], nome: str) -> Any:
    """Devolve o retorno do primeiro passo do cenário no LEGADO."""
    return step_results(legado["results"][nome])[0]


def test_conexao_aceita_qualquer_resposta_nao_vazia(legado: dict[str, Any]) -> None:
    """Preservado: basta a resposta não ser vazia; até erro Tcl e "can not find channel" valem."""
    assert _result(legado, "conn_endereco_simples") is True
    assert _result(legado, "conn_erro_tcl_vale_como_conectado") is True
    assert _result(legado, "conn_so_canal_stdout") is True
    assert _result(legado, "conn_so_ecos_de_comando") is True
    for nome in ("conn_vazia", "conn_so_prompt", "conn_so_prompts_e_brancos", "conn_saida_diferente_de_zero"):
        assert _result(legado, nome) is False, nome


def test_fita_aprova_quando_nao_consegue_consultar(legado: dict[str, Any]) -> None:
    """Preservado (fail-open): falha de consulta e pool não identificado aprovam, com os textos do legado."""
    ok, message = _result(legado, "fita_consulta_falha_aprova")
    detail = ("nsdchat: connection refused " + "x" * 90)[:80]
    assert ok is True and message == f"Pool delegado ao gerenciador do P5 (Aviso de consulta: {detail})."
    ok, message = _result(legado, "fita_consulta_falha_sem_detalhes")
    assert ok is True and message == "Pool delegado ao gerenciador do P5 (Aviso de consulta: sem detalhes)."
    dynamic = "Plano 10002 ativo com alocação dinâmica de mídia/fita pelo P5."
    for nome in ("fita_pool_vazio_empty", "fita_pool_aspas_vazias", "fita_resposta_vazia", "fita_so_prompt"):
        assert _result(legado, nome) == [True, dynamic], nome


def test_fita_parse_por_split_e_fragil(legado: dict[str, Any]) -> None:
    """Preservado: pool com espaço no nome vira "{Pool" e os campos seguintes ficam deslocados."""
    ok, message = _result(legado, "fita_pool_com_espaco_no_nome")
    assert ok is True and message.startswith("Espaço verificado com sucesso no pool '{Pool'.")
    assert _result(legado, "fita_pool_com_espaco_desloca_enabled")[0] is True
    assert _result(legado, "fita_pool_desabilitado") == [False, "O pool 'pool1' está desabilitado no P5."]
    ok, message = _result(legado, "fita_erro_tcl_vira_nome_de_pool")
    assert ok is True and "no pool 'can't'" in message
    assert _result(legado, "fita_totalsize_nao_numerico")[1].endswith("Mídia LTO sob demanda.")
    assert _result(legado, "fita_espaco_insuficiente")[0] is False
    assert _result(legado, "fita_espaco_exato")[0] is True
    assert _result(legado, "fita_espaco_falta_um_byte")[0] is False


def test_job_id_pela_ultima_linha_ou_por_regex(legado: dict[str, Any]) -> None:
    """Preservado: sem número limpo na última linha, vale um grupo de 4 a 8 dígitos (pode ser falso)."""
    assert _result(legado, "submit_id_limpo") == [True, "12345"]
    assert _result(legado, "submit_id_com_prompts") == [True, "12345"]
    assert _result(legado, "submit_id_de_tres_digitos") == [True, "123"]
    assert _result(legado, "submit_id_de_nove_digitos") == [True, "123456789"]
    assert _result(legado, "submit_id_com_texto_usa_regex") == [True, "11267"]
    assert _result(legado, "submit_id_manual_entre_parenteses") == [True, "11267"]
    assert _result(legado, "submit_id_decimal_usa_regex") == [True, "11267"]
    assert _result(legado, "submit_regex_pega_a_ultima_linha_com_numero") == [True, "33333"]
    assert _result(legado, "submit_erro_tcl_com_numeros_vira_job_falso") == [True, "20241122"]
    assert _result(legado, "submit_erro_com_ano_no_caminho_vira_job_falso") == [True, "2024"]
    assert _result(legado, "submit_canal_stdout_com_id_antes") == [True, "12345"]
    assert _result(legado, "submit_numero_colado_em_letras_nao_vale")[0] is False
    assert _result(legado, "submit_resposta_vazia") == [False, "O Job não pôde ser iniciado. Detalhes: "]


def test_ordem_dos_comandos_da_submissao(legado: dict[str, Any]) -> None:
    """O lote da submissão segue create -> level -> addentry -> entries -> describe -> submit 1."""
    (event,) = events_of(legado["results"]["submit_plano_e_cliente_padrao"], "local.run")
    assert event["stdin"].split("\n") == [
        "set client localhost",
        "set plan 10002",
        "set src {/Volumes/acervo/01_CLIENTE/260922_PROJETO}",
        "set sel [ArchiveSelection create $client $plan]",
        "catch {ArchiveSelection $sel level full}",
        "ArchiveSelection $sel addentry $src",
        "catch {ArchiveSelection $sel entries}",
        "catch {ArchiveSelection $sel describe {CLI - 260922_PROJETO}}",
        "set job [ArchiveSelection $sel submit 1]",
        "catch {puts $job}",
        "set job",
        "exit",
        "",
    ]

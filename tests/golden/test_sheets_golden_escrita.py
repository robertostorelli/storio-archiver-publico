"""Golden da planilha, escritas célula a célula: status (por linha e por busca), Job ID e consulta."""

from __future__ import annotations

from typing import Any

import pytest

from .harness import create_sandbox
from .sheets_support import (
    HEADER,
    assert_same,
    messages,
    methods,
    normal_grid,
    resolve_paths,
    results,
    run_legacy,
    run_new,
    scenario,
)

ALFA = "Y:\\PROJETOS\\260101_ALFA"
BETA = "Y:\\PROJETOS\\260102_BETA"
GAMA = "Y:\\PROJETOS\\260103 GAMA com espaço"
TROCADA = [
    ["Job ID", "Data", "Caminho", "Status", "Tamanho"],
    ["", "", ALFA, "Processar", ""],
    ["10231", "01/02/2026", BETA, "Concluido", "1024"],
]
SEM_CABECALHOS = [["Pasta", "Situação", "Job", "Dia"], [ALFA, "Processar", "", ""], [BETA, "Logado", "7", ""]]
MINUSCULAS = [["caminho", "status", "job id"], [ALFA, "Processar", ""]]
QUASE_IGUAIS = [["job id", "Job ID ", "Caminho", "STATUS", " Status"], ["", "", ALFA, "Processar", ""]]
STATUS_REPETIDO = [["Caminho", "Status", "Job ID", "Status", "Job ID"], [ALFA, "Processar", "", "x", "y"]]
DUPLICADO = [
    list(HEADER[:3]),
    [ALFA, "Processar", ""],
    [BETA, "Processar", ""],
    ["  " + ALFA + "  ", "Logado", ""],
    [ALFA, "Concluido", "9"],
]
COM_LINHA_VAZIA = [list(HEADER[:3]), [ALFA, "Processar", ""], ["", "", ""], [BETA, "Processar", ""]]
COM_LINHA_SEM_CELULAS = [list(HEADER[:3]), [ALFA, "Processar", ""], [], [BETA, "Processar", ""]]
CABECALHO_IGUAL_AO_CAMINHO = [[ALFA, "Status"], [BETA, "Processar"], [ALFA, "Processar"]]
ASPAS = [
    list(HEADER[:3]),
    ['"Y:\\PROJETOS\\260105 "EPSILON""', "Processar", ""],
    [" 'Y:\\P Q' ", "Processar", ""],
]
TEXTOS_GRAVADOS = [
    "Processando",
    "Concluido",
    "Concluido com Alerta",
    "Erro",
    "erro",
    "Estado não identificado",
]
CICLO_DO_FLUXO = [
    ["read_data"],
    ["get_status_of_row", 2],
    ["update_status", ALFA, "Processando", 2],
    ["update_job_id", "11267", 2],
    ["update_status", ALFA, "Concluido", 2],
    ["get_status_of_row", 4],
    ["update_status", GAMA, "Processando", 4],
    ["update_status", GAMA, "Erro", 4],
    ["get_status_of_row", 2],
]

CASOS: dict[str, dict[str, Any]] = {
    # update_status com número de linha.
    "status_por_linha": scenario([["update_status", ALFA, "Processando", 2]]),
    "status_cada_texto_do_legado": scenario([["update_status", ALFA, texto, 2] for texto in TEXTOS_GRAVADOS]),
    "status_em_outra_coluna": scenario([["update_status", ALFA, "Erro", 2]], grid=TROCADA),
    "status_sem_cabecalho_usa_coluna_b": scenario([["update_status", ALFA, "Erro", 2]], grid=SEM_CABECALHOS),
    "status_cabecalho_minusculo_usa_coluna_b": scenario(
        [["update_status", ALFA, "Erro", 2]], grid=MINUSCULAS
    ),
    "cabecalhos_quase_iguais_em_outras_colunas_usam_b_e_c": scenario(
        [["update_status", ALFA, "Erro", 2], ["update_job_id", "5", 2], ["get_status_of_row", 2]],
        grid=QUASE_IGUAIS,
    ),
    "status_cabecalho_repetido_usa_o_primeiro": scenario(
        [["update_status", ALFA, "Erro", 2], ["update_job_id", "5", 2]], grid=STATUS_REPETIDO
    ),
    "status_cabecalho_falha_usa_coluna_b_para_sempre": scenario(
        [
            ["update_status", ALFA, "Erro", 2],
            ["update_status", ALFA, "Concluido", 2],
            ["get_status_of_row", 2],
        ],
        grid=TROCADA,
        fail={"row_values": [1]},
    ),
    "status_cabecalho_devolve_none": scenario(
        [["update_status", ALFA, "Erro", 2]], grid=TROCADA, returns={"row_values": {"1": None}}
    ),
    "status_planilha_vazia": scenario([["update_status", ALFA, "Erro", 2]], grid=[]),
    "status_gravacao_falha": scenario(
        [["update_status", ALFA, "Erro", 2], ["update_status", ALFA, "Erro", 2]], fail={"update_cell": [1]}
    ),
    "status_linha_zero_e_linha_texto": scenario(
        [["update_status", ALFA, "Erro", 0], ["update_status", ALFA, "Erro", "3"]]
    ),
    "status_coluna_movida_depois_do_cache": scenario(
        [
            ["update_status", ALFA, "Processando", 2],
            ["@grid", TROCADA],
            ["update_status", ALFA, "Concluido", 2],
        ]
    ),
    "status_autentica_sozinho_e_guarda_a_aba": scenario(
        [["update_status", ALFA, "Processando", 2], ["update_status", ALFA, "Concluido", 2]]
    ),
    # update_status sem número de linha: procura o caminho na coluna A.
    "busca_acha": scenario([["update_status", BETA, "Erro"]]),
    "busca_acha_com_espacos_dos_dois_lados": scenario([["update_status", "  " + GAMA + " \t", "Erro"]]),
    "busca_nao_acha": scenario([["update_status", "Y:\\NAO\\EXISTE", "Erro"]]),
    "busca_diferencia_maiusculas": scenario([["update_status", ALFA.lower(), "Erro"]]),
    "busca_duplicado_grava_so_o_primeiro": scenario([["update_status", ALFA, "Erro"]], grid=DUPLICADO),
    "busca_pula_o_cabecalho": scenario([["update_status", ALFA, "Erro"]], grid=CABECALHO_IGUAL_AO_CAMINHO),
    "busca_caminho_com_aspas": scenario(
        [
            ["update_status", '"Y:\\PROJETOS\\260105 "EPSILON""', "Erro"],
            ["update_status", "'Y:\\P Q'", "Erro"],
        ],
        grid=ASPAS,
    ),
    "busca_caminho_vazio_casa_com_linha_vazia": scenario(
        [["update_status", "", "erro"]], grid=COM_LINHA_VAZIA
    ),
    "busca_linha_sem_celulas_derruba": scenario(
        [["update_status", BETA, "Erro"]], grid=COM_LINHA_SEM_CELULAS
    ),
    "busca_caminho_none": scenario([["update_status", None, "Erro"]]),
    "busca_so_cabecalho": scenario([["update_status", ALFA, "Erro"]], grid=[list(HEADER)]),
    "busca_planilha_vazia": scenario([["update_status", ALFA, "Erro"]], grid=[]),
    "busca_leitura_falha": scenario([["update_status", ALFA, "Erro"]], fail={"get_all_values": [1]}),
    "busca_gravacao_falha": scenario([["update_status", ALFA, "Erro"]], fail={"update_cell": [1]}),
    "busca_em_outra_coluna_continua_olhando_a_coluna_a": scenario(
        [["update_status", ALFA, "Erro"]], grid=TROCADA
    ),
    # get_status_of_row.
    "consulta_normal": scenario([["get_status_of_row", 2], ["get_status_of_row", 5]]),
    "consulta_celula_vazia": scenario([["get_status_of_row", 2]], grid=[list(HEADER), [ALFA, "", ""]]),
    "consulta_valor_none": scenario([["get_status_of_row", 2]], returns={"cell": {"1": None}}),
    "consulta_com_espacos": scenario([["get_status_of_row", 2]], returns={"cell": {"1": "  Processar \n"}}),
    "consulta_so_espacos": scenario([["get_status_of_row", 2]], returns={"cell": {"1": "   "}}),
    "consulta_numero_e_zero": scenario(
        [["get_status_of_row", 2], ["get_status_of_row", 3]], returns={"cell": {"1": 0, "2": 12.5}}
    ),
    "consulta_fora_da_grade": scenario([["get_status_of_row", 99]]),
    "consulta_falha": scenario([["get_status_of_row", 2], ["get_status_of_row", 2]], fail={"cell": [1]}),
    "consulta_em_outra_coluna": scenario([["get_status_of_row", 3]], grid=TROCADA),
    "consulta_e_gravacao_dividem_o_cache": scenario(
        [["get_status_of_row", 2], ["update_status", ALFA, "Processando", 2], ["get_status_of_row", 2]]
    ),
    # update_job_id.
    "job_id_normal": scenario([["update_job_id", "11267", 2]]),
    "job_id_em_outra_coluna": scenario([["update_job_id", "11267", 3]], grid=TROCADA),
    "job_id_sem_cabecalho_usa_coluna_c": scenario([["update_job_id", "11267", 2]], grid=SEM_CABECALHOS),
    "job_id_cabecalho_minusculo_usa_coluna_c": scenario([["update_job_id", "11267", 2]], grid=MINUSCULAS),
    "job_id_cabecalho_falha_usa_coluna_c_para_sempre": scenario(
        [["update_job_id", "1", 2], ["update_job_id", "2", 3]], grid=TROCADA, fail={"row_values": [1]}
    ),
    "job_id_numero_vira_texto": scenario([["update_job_id", 11267, 2], ["update_job_id", 11267.0, 3]]),
    "job_id_textos_do_fluxo": scenario(
        [["update_job_id", "(Manual) 11267", 2], ["update_job_id", "", 3], ["update_job_id", None, 4]]
    ),
    "job_id_gravacao_falha": scenario([["update_job_id", "11267", 2]], fail={"update_cell": [1]}),
    "job_id_e_status_tem_caches_separados": scenario(
        [["update_job_id", "1", 2], ["update_status", ALFA, "Erro", 2], ["update_job_id", "2", 2]]
    ),
    # A ordem das escritas de um item do fluxo (main.py do legado).
    "ciclo_do_fluxo": scenario(CICLO_DO_FLUXO),
}


@pytest.fixture(scope="module")
def golden(tmp_path_factory: pytest.TempPathFactory) -> tuple[dict[str, Any], dict[str, Any]]:
    """Roda todos os cenários no legado (um subprocesso) e devolve (cenários resolvidos, resultados)."""
    sandbox = create_sandbox(tmp_path_factory.mktemp("planilha-escrita"))
    casos = {nome: resolve_paths(caso, sandbox.root / "_dados") for nome, caso in CASOS.items()}
    return casos, run_legacy(sandbox, casos)


@pytest.mark.parametrize("nome", sorted(CASOS))
def test_escrita_igual_ao_legado(nome: str, golden: tuple[dict[str, Any], dict[str, Any]]) -> None:
    """Mesmas chamadas ao gspread (com os mesmos argumentos), mesmos retornos, mesma planilha no fim."""
    casos, legado = golden
    assert_same(legado[nome], run_new(casos[nome]), casos[nome])


def test_colunas_resolvidas_pelo_legado(golden: tuple[dict[str, Any], dict[str, Any]]) -> None:
    """Confere no LEGADO o índice usado em cada cenário: cabeçalho exato ou reserva B/C."""
    _, legado = golden
    alvo = {nome: [c[2] for c in legado[nome]["calls"] if c[1] == "update_cell"] for nome in legado}
    assert alvo["status_por_linha"] == ["(2, 2, 'Processando')"]
    assert alvo["status_em_outra_coluna"] == ["(2, 4, 'Erro')"]
    assert alvo["status_sem_cabecalho_usa_coluna_b"] == ["(2, 2, 'Erro')"]
    assert alvo["status_cabecalho_minusculo_usa_coluna_b"] == ["(2, 2, 'Erro')"]
    assert alvo["cabecalhos_quase_iguais_em_outras_colunas_usam_b_e_c"] == ["(2, 2, 'Erro')", "(2, 3, '5')"]
    assert alvo["status_cabecalho_repetido_usa_o_primeiro"] == ["(2, 2, 'Erro')", "(2, 3, '5')"]
    assert alvo["status_cabecalho_devolve_none"] == ["(2, 2, 'Erro')"]
    assert alvo["job_id_em_outra_coluna"] == ["(3, 1, '11267')"]
    assert alvo["job_id_sem_cabecalho_usa_coluna_c"] == ["(2, 3, '11267')"]
    assert alvo["job_id_cabecalho_minusculo_usa_coluna_c"] == ["(2, 3, '11267')"]
    assert alvo["job_id_numero_vira_texto"] == ["(2, 3, '11267')", "(3, 3, '11267.0')"]
    assert alvo["job_id_textos_do_fluxo"] == ["(2, 3, '(Manual) 11267')", "(3, 3, '')", "(4, 3, 'None')"]
    assert legado["consulta_em_outra_coluna"]["calls"][-1][2] == "(3, 4)"


def test_cache_de_coluna_do_legado(golden: tuple[dict[str, Any], dict[str, Any]]) -> None:
    """O cabeçalho é lido uma vez por coluna e por cliente; uma falha fixa a reserva para sempre."""
    _, legado = golden
    assert methods(legado["consulta_e_gravacao_dividem_o_cache"])[4:] == [
        "row_values",
        "cell",
        "update_cell",
        "cell",
    ]
    separados = methods(legado["job_id_e_status_tem_caches_separados"])[4:]
    assert separados == ["row_values", "update_cell", "row_values", "update_cell", "update_cell"]
    fixo = legado["status_cabecalho_falha_usa_coluna_b_para_sempre"]
    assert methods(fixo)[4:] == ["row_values", "update_cell", "update_cell", "cell"]
    assert [c[2] for c in fixo["calls"][5:]] == ["(2, 2, 'Erro')", "(2, 2, 'Concluido')", "(2, 2)"]
    # Coluna movida com o cliente aberto: a 2ª gravação vai para o índice antigo (B), que agora é "Data".
    movida = legado["status_coluna_movida_depois_do_cache"]
    assert movida["grid"][1] == ["", "Concluido", "Y:\\PROJETOS\\260101_ALFA", "Processar", ""]


def test_busca_pelo_caminho_no_legado(golden: tuple[dict[str, Any], dict[str, Any]]) -> None:
    """Confere no LEGADO: acha, não acha, duplicado (só o primeiro), cabeçalho pulado e os casos estranhos."""
    _, legado = golden
    assert results(legado["busca_acha"]) == ["True"]
    assert legado["busca_acha"]["calls"][-1][2] == "(3, 2, 'Erro')"
    assert legado["busca_acha_com_espacos_dos_dois_lados"]["calls"][-1][2] == "(4, 2, 'Erro')"
    assert results(legado["busca_nao_acha"]) == ["False"]
    assert legado["busca_nao_acha"]["logs"][-1] == [
        "WARNING",
        "Caminho 'Y:\\NAO\\EXISTE' não foi localizado na planilha.",
        "searched_rows=5",
    ]
    assert results(legado["busca_diferencia_maiusculas"]) == ["False"]
    duplicado = legado["busca_duplicado_grava_so_o_primeiro"]
    assert [c[2] for c in duplicado["calls"] if c[1] == "update_cell"] == ["(2, 2, 'Erro')"]
    assert [linha[1] for linha in duplicado["grid"][1:]] == ["Erro", "Processar", "Logado", "Concluido"]
    assert legado["busca_pula_o_cabecalho"]["calls"][-1][2] == "(3, 2, 'Erro')"
    assert legado["busca_em_outra_coluna_continua_olhando_a_coluna_a"]["logs"][-1][0] == "WARNING"
    # Estranhos: caminho "" grava na primeira linha vazia; linha sem células e caminho None viram erro.
    assert legado["busca_caminho_vazio_casa_com_linha_vazia"]["calls"][-1][2] == "(3, 2, 'erro')"
    assert legado["busca_linha_sem_celulas_derruba"]["logs"][-1][2].endswith(
        "exception=list index out of range"
    )
    assert results(legado["busca_caminho_none"]) == ["False"]
    assert messages(legado["busca_caminho_none"], "ERROR") == ["Falha ao atualizar status na planilha."]


def test_consulta_de_status_no_legado(golden: tuple[dict[str, Any], dict[str, Any]]) -> None:
    """Célula vazia ou None vale ""; erro vale None (com aviso); o valor volta sem espaços nas pontas."""
    _, legado = golden
    assert results(legado["consulta_normal"]) == ["'Processar'", "'Logado'"]
    assert results(legado["consulta_celula_vazia"]) == ["''"]
    assert results(legado["consulta_valor_none"]) == ["''"]
    assert results(legado["consulta_com_espacos"]) == ["'Processar'"]
    assert results(legado["consulta_so_espacos"]) == ["''"]
    assert results(legado["consulta_numero_e_zero"]) == ["'0'", "'12.5'"]
    assert results(legado["consulta_fora_da_grade"]) == ["''"]
    assert results(legado["consulta_falha"]) == ["None", "'Processar'"]
    aviso = messages(legado["consulta_falha"], "WARNING")[0]
    assert aviso.startswith("Não foi possível consultar o status em tempo real da linha 2: falha roteirizada")


def test_ciclo_do_fluxo_no_legado(golden: tuple[dict[str, Any], dict[str, Any]]) -> None:
    """A sequência de um item (consulta, Processando, Job ID, status final) grava as células esperadas."""
    _, legado = golden
    ciclo = legado["ciclo_do_fluxo"]
    assert results(ciclo)[1:] == [
        "'Processar'",
        "True",
        "True",
        "True",
        "'AutoLogagem'",
        "True",
        "True",
        "'Concluido'",
    ]
    esperado = normal_grid()
    esperado[1][1:3] = ["Concluido", "11267"]
    esperado[3][1] = "Erro"
    assert ciclo["grid"] == esperado
    gravacoes = [c[2] for c in ciclo["calls"] if c[1] == "update_cell"]
    assert gravacoes == ["(2, 2, 'Processando')", "(2, 3, '11267')", "(2, 2, 'Concluido')"] + [
        "(4, 2, 'Processando')",
        "(4, 2, 'Erro')",
    ]

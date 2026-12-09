"""Golden da planilha no nível HTTP: o gspread REAL, nos dois lados, sobre uma sessão HTTP falsa.

Os outros goldens trocam o gspread inteiro por um falso e comparam as chamadas de método. Aqui o gspread
instalado roda de verdade (Client, Spreadsheet, Worksheet, ValueRange, APIError) e só a sessão HTTP é falsa:
o que se compara é cada requisição à API do Sheets (verbo, endereço, parâmetros e corpo), além dos
retornos, do DataFrame, da grade final e das linhas de log. Nenhuma rede é usada: a sessão falsa responde
da memória, e o harness derruba o teste se o legado tentar abrir uma conexão.
"""

from __future__ import annotations

from typing import Any

import pandas as pd
import pytest

from .harness import create_sandbox
from .sheets_support import (
    HEADER,
    HTTP,
    LAST_DF,
    OTHER_TITLE,
    SPREADSHEET_ID,
    TODAY,
    assert_same_http,
    decode_frame,
    messages,
    normal_grid,
    resolve_paths,
    results,
    run_legacy_http,
    run_new_http,
    scenario,
)

ALFA = "Y:\\PROJETOS\\260101_ALFA"
BETA = "Y:\\PROJETOS\\260102_BETA"
CSV = 'Caminho,Status,Job ID\n"Y:\\PROJETOS\\260101_ALFA",Processar,\n'
VAZIAS = [""] * 6
GRADE = [
    list(HEADER),
    [ALFA, "Processar", *VAZIAS],
    [BETA, "", *VAZIAS],
    ["", "", *VAZIAS],
    ["Y:\\PROJETOS\\260103 GAMA com espaço", "Logado", "9", "", "", "", "", "x"],
]
TROCADA = [
    ["Job ID", "Data", "Caminho", "Status", "Tamanho"],
    ["", "", ALFA, "Processar", ""],
    ["10231", "01/02/2026", BETA, "Concluido", "1024"],
]
ITENS = [
    {"local_path": "Y:\\NOVA\\260201_UM", "size_bytes": 4096},
    {"local_path": "=SOMA(1;2)", "size_bytes": None, "size_gb": 2.5},
    {"local_path": "Y:\\NOVA\\260203 TRÊS", "size_bytes": 0},
]
CICLO = [
    ["read_data"],
    ["validate_data", LAST_DF],
    ["get_status_of_row", 2],
    ["get_status_of_row", 3],
    ["update_status", ALFA, "Processando", 2],
    ["update_job_id", "11267", 2],
    ["update_status", BETA, "Erro"],
    ["get_status_of_row", 2],
    ["update_status", "Y:\\NAO\\EXISTE", "Erro"],
    ["find_next_available_row"],
    ["append_autologagem_rows", ITENS[:2]],
    ["find_next_available_row"],
    ["read_data"],
]
VAZIA = [
    ["read_data"],
    ["validate_data", LAST_DF],
    ["find_next_available_row"],
    ["update_status", ALFA, "Erro"],
    ["get_status_of_row", 2],
    ["append_autologagem_rows", ITENS[:1]],
    ["read_data"],
]

CASOS: dict[str, dict[str, Any]] = {
    "ciclo_completo": scenario(CICLO, grid=GRADE, row_count=6),
    "inclusao_aumenta_o_grid": scenario([["append_autologagem_rows", ITENS]], row_count=6),
    "inclusao_cabe_exato_no_grid": scenario([["append_autologagem_rows", ITENS]], row_count=8),
    "colunas_em_outra_ordem": scenario(
        [["update_status", ALFA, "Erro", 2], ["update_job_id", "5", 2], ["get_status_of_row", 3]],
        grid=TROCADA,
    ),
    # A API não devolve "values" para a aba vazia e o gspread real entrega [[]]: não é a lista vazia.
    "planilha_realmente_vazia": scenario(VAZIA, grid=[], csv=CSV),
    "so_cabecalho": scenario(VAZIA, grid=[list(HEADER)], csv=CSV),
    "aba_inexistente_cai_no_csv": scenario([["authenticate"], *CICLO[:5]], worksheet_missing=True, csv=CSV),
    "sem_permissao_na_planilha": scenario([["authenticate"], ["read_data"]], returns={HTTP: {"1": 403}}),
    "planilha_nao_encontrada": scenario([["authenticate"], ["read_data"]], returns={HTTP: {"1": 404}}),
    "erro_ao_abrir_a_planilha": scenario([["authenticate"], ["read_data"]], fail={HTTP: [1]}, csv=CSV),
    "erro_ao_procurar_a_aba": scenario(
        [["authenticate"], ["update_status", ALFA, "Erro", 2]], fail={HTTP: [2]}
    ),
    # Depois de abrir (requisições 1 e 2), toda requisição falha com 500: cada método cai no seu erro.
    "tudo_falha_depois_de_abrir": scenario(
        [*CICLO, ["append_autologagem_rows", ITENS]],
        grid=GRADE,
        row_count=3,
        csv=CSV,
        fail={HTTP: list(range(3, 60))},
    ),
    "falhas_alternadas": scenario(
        CICLO, grid=GRADE, row_count=4, csv=CSV, fail={HTTP: list(range(3, 60, 2))}
    ),
    "falhas_alternadas_pares": scenario(
        CICLO, grid=GRADE, row_count=4, csv=CSV, fail={HTTP: list(range(4, 60, 2))}
    ),
}

Golden = tuple[dict[str, Any], dict[str, Any]]


@pytest.fixture(scope="module")
def golden(tmp_path_factory: pytest.TempPathFactory) -> Golden:
    """Roda todos os cenários no legado (um subprocesso) e devolve (cenários resolvidos, resultados)."""
    gspread = pytest.importorskip("gspread")
    if not hasattr(gspread, "http_client"):
        pytest.skip("este golden precisa do gspread 6 (Client com sessão HTTP injetável)")
    sandbox = create_sandbox(tmp_path_factory.mktemp("planilha-http"))
    casos = {nome: resolve_paths(caso, sandbox.root / "_dados") for nome, caso in CASOS.items()}
    return casos, run_legacy_http(sandbox, casos)


def requisicoes(resultado: dict[str, Any], verbo: str) -> list[list[Any]]:
    """Devolve as requisições de um verbo (GET, PUT ou POST), na ordem."""
    return [linha for linha in resultado["http"] if linha[0] == verbo]


@pytest.mark.parametrize("nome", sorted(CASOS))
def test_http_igual_ao_legado(nome: str, golden: Golden) -> None:
    """Mesmas requisições à API (verbo, endereço, parâmetros, corpo), mesmos retornos, grade e log."""
    casos, legado = golden
    assert_same_http(legado[nome], run_new_http(casos[nome]), casos[nome])


@pytest.mark.parametrize("nome", ["ciclo_completo", "planilha_realmente_vazia", "so_cabecalho"])
def test_dataframe_do_gspread_real_identico_ao_do_legado(nome: str, golden: Golden) -> None:
    """Com o gspread real (linhas completadas por ele), os DataFrames dos dois lados são idênticos."""
    casos, legado = golden
    novo = run_new_http(casos[nome])
    quadros = [(a, b) for a, b in zip(legado[nome]["frames"], novo["frames"], strict=True) if a or b]
    assert len(quadros) == 2  # as duas leituras do cenário
    for do_legado, do_novo in quadros:
        pd.testing.assert_frame_equal(
            decode_frame(do_novo),
            decode_frame(do_legado),
            check_dtype=True,
            check_index_type=True,
            check_column_type=True,
            check_names=True,
            check_exact=True,
        )
        assert type(decode_frame(do_novo).index) is pd.RangeIndex


def test_o_legado_fala_com_a_api_como_esperado(golden: Golden) -> None:
    """Confere no LEGADO a conversa do ciclo: endereços, USER_ENTERED, intervalo A<n> e a grade final."""
    casos, legado = golden
    ciclo = legado["ciclo_completo"]
    base = f"https://sheets.googleapis.com/v4/spreadsheets/{SPREADSHEET_ID}"
    aba = f"{base}/values/'{casos['ciclo_completo']['page_name']}'"
    assert [linha[1] for linha in ciclo["http"][:3]] == [base, base, aba]  # abre, acha a aba e lê tudo
    gravacoes = requisicoes(ciclo, "PUT")
    assert [linha[1] for linha in gravacoes] == [f"{aba}!B2", f"{aba}!C2", f"{aba}!B3", f"{aba}!A4"]
    assert {linha[2]["valueInputOption"] for linha in gravacoes} == {"USER_ENTERED"}
    assert [linha[3]["values"] for linha in gravacoes[:3]] == [[["Processando"]], [["11267"]], [["Erro"]]]
    assert gravacoes[3][3]["values"] == [
        ["Y:\\NOVA\\260201_UM", "AutoLogagem", "", TODAY, "4096", "", "", ""],
        ["=SOMA(1;2)", "AutoLogagem", "", TODAY, "2.5", "", "", ""],
    ]
    assert results(ciclo)[2:4] == ["'Processar'", "''"]  # célula vazia: a API não devolve valor
    assert results(ciclo)[8:10] == ["False", "4"]  # caminho não localizado; primeira linha livre no meio
    # Pendência conhecida: a linha livre no meio (4) recebe 2 linhas e a segunda cai em cima da linha 5.
    assert [linha[0] for linha in ciclo["grid"]] == [
        "Caminho",
        ALFA,
        BETA,
        "Y:\\NOVA\\260201_UM",
        "=SOMA(1;2)",
    ]
    assert requisicoes(ciclo, "POST") == []  # coube no grid: nada de batchUpdate


def test_o_legado_aumenta_o_grid_pela_api(golden: Golden) -> None:
    """add_rows vira um batchUpdate com rowCount = último número de linha, antes da gravação."""
    _, legado = golden
    cresce = legado["inclusao_aumenta_o_grid"]
    verbos = [linha[0] for linha in cresce["http"]]
    assert verbos[-2:] == ["POST", "PUT"] and cresce["row_count"] == 8
    pedido = requisicoes(cresce, "POST")[0]
    assert pedido[1].endswith(f"/spreadsheets/{SPREADSHEET_ID}:batchUpdate")
    propriedades = pedido[3]["requests"][0]["updateSheetProperties"]["properties"]
    assert propriedades["gridProperties"] == {"rowCount": 8}
    assert requisicoes(cresce, "PUT")[0][1].endswith("!A6")
    assert cresce["grid"][:5] == normal_grid() and [linha[4] for linha in cresce["grid"][5:]] == [
        "4096",
        "2.5",
        "",
    ]
    assert requisicoes(legado["inclusao_cabe_exato_no_grid"], "POST") == []


def test_comportamentos_do_gspread_real_no_legado(golden: Golden) -> None:
    """Esquisitices que só aparecem com o gspread real e que o app novo repete (para o dono decidir)."""
    _, legado = golden
    # Aba vazia: o gspread devolve [[]], que não é "vazio" para o legado. A leitura "dá certo" com um
    # DataFrame sem colunas e NÃO cai no CSV público; quem barra é o validate_data.
    vazia = legado["planilha_realmente_vazia"]
    assert results(vazia)[:3] == ["<DataFrame>", "False", "2"]
    assert vazia["steps"][0]["result"]["shape"] == [0, 0]
    assert "A planilha consultada está vazia." not in messages(vazia)
    assert "Planilha lida com sucesso. Total de linhas: 0." in messages(vazia, "SUCCESS")
    assert requisicoes(vazia, "PUT")[-1][1].endswith("!A2")  # a inclusão grava a partir da linha 2
    # Sem permissão (403): o gspread levanta PermissionError sem texto, e o log fica com "exception=" vazio.
    # (A leitura seguinte autentica de novo, a requisição passa e a planilha é lida normalmente.)
    negado = legado["sem_permissao_na_planilha"]
    assert results(negado) == ["False", "<DataFrame>"]
    assert [linha[1:] for linha in negado["logs"] if linha[0] == "ERROR"] == [
        ["Falha de autenticação ou abertura da planilha Google Sheets.", "exception="]
    ]
    # Planilha não encontrada (404): o texto da exceção é só o repr da resposta.
    sumiu = legado["planilha_nao_encontrada"]
    assert [linha for linha in sumiu["logs"] if linha[0] == "ERROR"][0][2] == "exception=<Response [404]>"
    # Aba inexistente: o texto da exceção é só o nome da aba pedida.
    sem_aba = legado["aba_inexistente_cai_no_csv"]
    assert OTHER_TITLE != sem_aba["steps"][0]["sheet"] == "None"
    assert sem_aba["logs"][3][2] == "exception=Aba de teste"
    assert results(sem_aba)[:2] == ["False", "<DataFrame>"]


def test_falhas_da_api_no_legado(golden: Golden) -> None:
    """Com a API devolvendo 500, cada método cai no erro dele (e o texto do APIError vai para o log)."""
    _, legado = golden
    tudo = legado["tudo_falha_depois_de_abrir"]
    # read_data cai no CSV; consultas dão None; gravações dão False; a linha livre cai na reserva (2).
    assert results(tudo)[:10] == [
        "<DataFrame>",
        "True",
        "None",
        "None",
        "False",
        "False",
        "False",
        "None",
        "False",
        "2",
    ]
    assert tudo["grid"] == GRADE and requisicoes(tudo, "PUT") != []  # tentou gravar, nada foi gravado
    erros = [linha[2] for linha in tudo["logs"] if linha[0] == "ERROR"]
    assert any("APIError: [500]: falha roteirizada na requisição" in texto for texto in erros)
    retorno = tudo["steps"][-1]["result"]["tuple"]
    assert retorno[0]["repr"] == "False" and "APIError: [500]" in retorno[2]["repr"]
    for nome in ("falhas_alternadas", "falhas_alternadas_pares", "erro_ao_abrir_a_planilha"):
        assert any("APIError: [500]" in linha[1] + linha[2] for linha in legado[nome]["logs"]), nome

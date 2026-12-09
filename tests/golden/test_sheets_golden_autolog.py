"""Golden da planilha, inclusão "AutoLogagem": primeira linha livre e gravação das colunas A a H."""

from __future__ import annotations

from typing import Any

import pytest

from .harness import create_sandbox
from .sheets_support import (
    HEADER,
    MISSING,
    TODAY,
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

NEXT = [["find_next_available_row"]]
SEM_AUTH = {"credentials_path": MISSING, "fail": {"oauth": "sempre"}}
LIVRE_NO_MEIO = [
    list(HEADER),
    ["Y:\\A", "Concluido", "1", "", "", "", "", ""],
    ["", "", "", "", "", "", "", ""],
    ["Y:\\B", "Processar", "", "", "", "", "", ""],
    ["Y:\\C", "Logado", "3", "", "", "", "", ""],
]
SO_UMA_VAZIA = [
    list(HEADER[:3]),
    ["", "Processar", ""],  # A vazia e B preenchida: ocupada
    ["Y:\\A", "", ""],  # A preenchida e B vazia: ocupada
    ["  ", " \t", "resto não conta"],  # A e B só com espaços: livre
]
LINHAS_CURTAS = [list(HEADER[:3]), ["Y:\\A"], ["Y:\\B", "x"], []]
VALOR_NAO_TEXTO = [list(HEADER[:3]), ["Y:\\A", "Processar", ""], [10, 20, 30]]
ITEM = {"local_path": "Y:\\NOVA\\260201_UM", "size_bytes": 123456789}
TRES = [
    {"local_path": "Y:\\NOVA\\260201_UM", "size_bytes": 1},
    {"local_path": "Y:\\NOVA\\260202 DOIS com espaço", "size_bytes": 2},
    {"local_path": "\\\\servidor\\NOVA\\260203_TRÊS", "size_bytes": 3},
]
TAMANHOS = [
    {"local_path": "bytes inteiro", "size_bytes": 1024, "size_gb": 9.9},
    {"local_path": "bytes zero", "size_bytes": 0, "size_gb": 9.9},
    {"local_path": "bytes None", "size_bytes": None, "size_gb": 1.5},
    {"local_path": "bytes vazio", "size_bytes": "", "size_gb": 2.25},
    {"local_path": "bytes ausente", "size_gb": 3},
    {"local_path": "bytes None e gb zero", "size_bytes": None, "size_gb": 0.0},
    {"local_path": "bytes None e gb None", "size_bytes": None, "size_gb": None},
    {"local_path": "nada"},
    {"local_path": "bytes texto", "size_bytes": "2048"},
    {"local_path": "bytes decimal", "size_bytes": 10.5},
    {"local_path": "bytes zero texto", "size_bytes": "0"},
    {"local_path": "bytes falso", "size_bytes": False, "size_gb": 7},
    {"size_bytes": 5},
    {"local_path": None, "size_bytes": 6},
    {"local_path": "=SOMA(1;2)", "size_bytes": 7, "extra": "ignorado"},
]


def append(*items: Any) -> list[list[Any]]:
    """Monta o passo que chama append_autologagem_rows com os itens dados."""
    return [["append_autologagem_rows", list(items)]]


CASOS: dict[str, dict[str, Any]] = {
    # find_next_available_row.
    "livre_no_fim": scenario(NEXT),
    "livre_no_meio": scenario(NEXT, grid=LIVRE_NO_MEIO),
    "livre_so_com_a_e_b_vazias": scenario(NEXT, grid=SO_UMA_VAZIA),
    "linhas_curtas": scenario(NEXT, grid=LINHAS_CURTAS),
    "planilha_vazia_vale_2": scenario(NEXT, grid=[]),
    "so_cabecalho_vale_2": scenario(NEXT, grid=[list(HEADER)]),
    "leitura_devolve_none_vale_2": scenario(NEXT, returns={"get_all_values": {"1": None}}),
    "sem_aba_vale_2": scenario(NEXT, **SEM_AUTH),
    "aba_inexistente_vale_2": scenario(NEXT, worksheet_missing=True),
    "leitura_falha_usa_a_coluna_a": scenario(NEXT, fail={"get_all_values": [1]}),
    "leitura_e_coluna_a_falham_vale_2": scenario(NEXT, fail={"get_all_values": [1], "col_values": [1]}),
    "valor_nao_texto_usa_a_coluna_a": scenario(NEXT, grid=VALOR_NAO_TEXTO),
    "coluna_a_devolve_none_vale_2": scenario(
        NEXT, fail={"get_all_values": [1]}, returns={"col_values": {"1": None}}
    ),
    # append_autologagem_rows.
    "lista_vazia_nao_chama_nada": scenario(
        [["append_autologagem_rows", []], ["append_autologagem_rows", None]]
    ),
    "um_item": scenario(append(ITEM)),
    "tres_itens": scenario(append(*TRES)),
    "tamanhos": scenario(append(*TAMANHOS)),
    "na_planilha_vazia": scenario(append(*TRES), grid=[]),
    "so_cabecalho": scenario(append(ITEM), grid=[list(HEADER)]),
    "livre_no_meio_grava_por_cima_das_seguintes": scenario(append(*TRES), grid=LIVRE_NO_MEIO),
    "duas_inclusoes_seguidas": scenario([*append(ITEM), *append(*TRES)]),
    "mesmo_item_duas_vezes_duplica": scenario([*append(ITEM), *append(ITEM)]),
    "cabe_exato_no_grid": scenario(append(*TRES), row_count=8),
    "passa_do_grid_em_uma_linha": scenario(append(*TRES), row_count=7),
    "passa_do_grid_em_varias": scenario(append(*TRES), row_count=5),
    "grid_menor_que_os_dados": scenario(append(ITEM), row_count=1),
    "sem_autenticacao": scenario(append(ITEM), **SEM_AUTH),
    "aba_inexistente": scenario(append(ITEM), worksheet_missing=True),
    "gravacao_falha": scenario(append(*TRES), fail={"update": [1]}),
    "aumentar_o_grid_falha": scenario(append(*TRES), row_count=5, fail={"add_rows": [1]}),
    "tamanho_do_grid_falha": scenario(append(ITEM), fail={"row_count": [1]}),
    "tamanho_do_grid_falha_na_segunda_leitura": scenario(append(*TRES), row_count=5, fail={"row_count": [2]}),
    "leitura_falha_e_usa_a_coluna_a": scenario(append(ITEM), fail={"get_all_values": [1]}),
    "leitura_e_coluna_a_falham_grava_na_linha_2": scenario(
        append(ITEM), fail={"get_all_values": [1], "col_values": [1]}
    ),
    "item_que_nao_e_dicionario_levanta": scenario(append("Y:\\SO\\TEXTO")),
    "segundo_item_invalido_levanta_sem_gravar": scenario(append(ITEM, None)),
    "depois_de_ler_a_planilha": scenario([["read_data"], *append(ITEM), ["read_data"]]),
}


@pytest.fixture(scope="module")
def golden(tmp_path_factory: pytest.TempPathFactory) -> tuple[dict[str, Any], dict[str, Any]]:
    """Roda todos os cenários no legado (um subprocesso) e devolve (cenários resolvidos, resultados)."""
    sandbox = create_sandbox(tmp_path_factory.mktemp("planilha-autolog"))
    casos = {nome: resolve_paths(caso, sandbox.root / "_dados") for nome, caso in CASOS.items()}
    return casos, run_legacy(sandbox, casos)


@pytest.mark.parametrize("nome", sorted(CASOS))
def test_autologagem_igual_ao_legado(nome: str, golden: tuple[dict[str, Any], dict[str, Any]]) -> None:
    """Mesmas chamadas (update com values, range_name e USER_ENTERED), mesmos retornos e mesma planilha."""
    casos, legado = golden
    assert_same(legado[nome], run_new(casos[nome]), casos[nome])


def test_primeira_linha_livre_no_legado(golden: tuple[dict[str, Any], dict[str, Any]]) -> None:
    """Confere no LEGADO cada regra: meio, fim, vazia, sem aba e as duas reservas."""
    _, legado = golden
    esperado = {
        "livre_no_fim": "6",
        "livre_no_meio": "3",
        "livre_so_com_a_e_b_vazias": "4",
        "linhas_curtas": "4",
        "planilha_vazia_vale_2": "2",
        "so_cabecalho_vale_2": "2",
        "leitura_devolve_none_vale_2": "2",
        "sem_aba_vale_2": "2",
        "aba_inexistente_vale_2": "2",
        "leitura_falha_usa_a_coluna_a": "6",
        "leitura_e_coluna_a_falham_vale_2": "2",
        "valor_nao_texto_usa_a_coluna_a": "4",
        "coluna_a_devolve_none_vale_2": "2",
    }
    assert {nome: results(legado[nome])[0] for nome in esperado} == esperado
    assert methods(legado["leitura_falha_usa_a_coluna_a"])[-2:] == ["get_all_values", "col_values"]
    assert legado["leitura_falha_usa_a_coluna_a"]["calls"][-1][2] == "(1,)"
    assert legado["livre_no_meio"]["logs"][-1] == [
        "INFO",
        "Primeira linha disponível identificada na planilha: Linha 3.",
        "total_rows_read=5",
    ]
    assert (
        messages(legado["sem_aba_vale_2"])[-1]
        == "Falha de autenticação ou abertura da planilha Google Sheets."
    )


def test_linhas_gravadas_pelo_legado(golden: tuple[dict[str, Any], dict[str, Any]]) -> None:
    """Colunas A..H, "AutoLogagem", data dd/mm/aaaa, USER_ENTERED, range "A<linha>" e a mensagem devolvida."""
    _, legado = golden
    tres = legado["tres_itens"]
    linhas = [
        [item["local_path"], "AutoLogagem", "", TODAY, str(item["size_bytes"]), "", "", ""] for item in TRES
    ]
    assert tres["calls"][-1] == [
        "worksheet",
        "update",
        "()",
        [["values", repr(linhas)], ["range_name", "'A6'"], ["value_input_option", "'USER_ENTERED'"]],
    ]
    assert tres["grid"] == normal_grid() + linhas
    mensagem = "3 linha(s) adicionada(s) com sucesso à planilha (Linha 6 a 8) com status 'AutoLogagem'."
    assert results(tres) == [f"(True, 3, {mensagem!r})"]
    assert tres["logs"][-1] == [
        "SUCCESS",
        mensagem,
        f"page='Aba de teste', start_row=6, end_row=8, date='{TODAY}'",
    ]
    um = "1 linha(s) adicionada(s) com sucesso à planilha (Linha 6) com status 'AutoLogagem'."
    assert results(legado["um_item"]) == [f"(True, 1, {um!r})"]
    vazia = "(True, 0, 'Nenhum item selecionado para inserção.')"
    assert results(legado["lista_vazia_nao_chama_nada"]) == [vazia, vazia]
    assert legado["lista_vazia_nao_chama_nada"]["calls"] == [] == legado["lista_vazia_nao_chama_nada"]["logs"]


def test_tamanho_gravado_pelo_legado(golden: tuple[dict[str, Any], dict[str, Any]]) -> None:
    """size_bytes vale; "" ou None caem em size_gb; qualquer valor falso (0, 0.0, False) vira vazio."""
    _, legado = golden
    gravado = {linha[0]: linha[4] for linha in legado["tamanhos"]["grid"][5:]}
    assert gravado == {
        "bytes inteiro": "1024",
        "bytes zero": "",
        "bytes None": "1.5",
        "bytes vazio": "2.25",
        "bytes ausente": "3",
        "bytes None e gb zero": "",
        "bytes None e gb None": "",
        "nada": "",
        "bytes texto": "2048",
        "bytes decimal": "10.5",
        "bytes zero texto": "0",
        "bytes falso": "",
        "": "5",
        None: "6",
        "=SOMA(1;2)": "7",
    }


def test_grid_e_falhas_no_legado(golden: tuple[dict[str, Any], dict[str, Any]]) -> None:
    """add_rows só quando passa do grid; falhas devolvem (False, 0, "Falha ao inserir linhas...")."""
    _, legado = golden
    assert "add_rows" not in methods(legado["cabe_exato_no_grid"])
    assert methods(legado["cabe_exato_no_grid"])[-3:] == ["get_all_values", "row_count", "update"]
    cresce = legado["passa_do_grid_em_varias"]
    assert methods(cresce)[-6:] == [
        "get_all_values",
        "row_count",
        "row_count",
        "row_count",
        "add_rows",
        "update",
    ]
    assert (cresce["calls"][-2][2], cresce["row_count"]) == ("(3,)", 8)
    assert "Expandindo grid da planilha em 3 linha(s)..." in messages(cresce, "INFO")
    assert legado["passa_do_grid_em_uma_linha"]["calls"][-2][2] == "(1,)"
    assert legado["grid_menor_que_os_dados"]["calls"][-2][2] == "(5,)"
    for nome in ("gravacao_falha", "aumentar_o_grid_falha", "tamanho_do_grid_falha"):
        retorno = legado[nome]["steps"][0]["result"]["tuple"]
        assert [retorno[0]["repr"], retorno[1]["repr"]] == ["False", "0"], nome
        assert retorno[2]["repr"].startswith("'Falha ao inserir linhas na planilha: falha roteirizada em"), (
            nome
        )
        assert legado[nome]["grid"] == normal_grid(), nome
    assert results(legado["sem_autenticacao"]) == [
        "(False, 0, 'Falha de autenticação no Google Sheets ao tentar adicionar linhas.')"
    ]
    assert results(legado["item_que_nao_e_dicionario_levanta"]) == ["!AttributeError"]
    assert results(legado["segundo_item_invalido_levanta_sem_gravar"]) == ["!AttributeError"]
    assert "update" not in methods(legado["segundo_item_invalido_levanta_sem_gravar"])


def test_comportamentos_estranhos_da_inclusao(golden: tuple[dict[str, Any], dict[str, Any]]) -> None:
    """Pendências conhecidas que continuam iguais: gravar por cima depois de um buraco e duplicar linhas."""
    _, legado = golden
    por_cima = legado["livre_no_meio_grava_por_cima_das_seguintes"]
    assert por_cima["calls"][-1][3][1] == ["range_name", "'A3'"]
    assert [linha[0] for linha in por_cima["grid"][1:]] == ["Y:\\A", *[item["local_path"] for item in TRES]]
    duplica = legado["mesmo_item_duas_vezes_duplica"]
    assert [linha[0] for linha in duplica["grid"][5:]] == [ITEM["local_path"], ITEM["local_path"]]
    # Leitura e coluna A falham: a linha inicial vira 2 e a gravação cai em cima da primeira linha de dados.
    assert legado["leitura_e_coluna_a_falham_grava_na_linha_2"]["calls"][-1][3][1] == ["range_name", "'A2'"]

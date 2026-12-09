"""Golden da planilha, leitura: mesmo DataFrame (colunas, índice, tipos), mesma queda para o CSV público."""

from __future__ import annotations

from typing import Any

import pytest

from .harness import create_sandbox
from .sheets_support import (
    HEADER,
    LAST_DF,
    MISSING,
    SPREADSHEET_ID,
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

READ = [["read_data"], ["validate_data", LAST_DF]]
SEM_AUTH = {"credentials_path": MISSING, "fail": {"oauth": "sempre"}}
CSV_SIMPLES = (
    "Caminho,Status,Job ID\n"
    '"Y:\\PROJETOS\\260101_ALFA",Processar,\n'
    '"Y:\\PROJETOS\\260102_BETA",Logado,11267\n'
)
CSV_COM_VAZIOS = (
    '"Caminho","Status","Job ID","Data","Tamanho",""\n'
    '"Y:\\PROJETOS\\260101 ""ALFA"" com aspas","Processar","","","",""\n'
    '"","","","","",""\n'
    '"Y:\\PROJETOS\\260102_BETA","AutoLogagem","11267","01/02/2026","1024",""\n'
)

LINHAS_VAZIAS = [
    list(HEADER),
    ["Y:\\PROJETOS\\260101_ALFA", "Processar", "", "", "", "", "", ""],
    ["", "", "", "", "", "", "", ""],
    ["   ", "", "", "", "", "", "", ""],
    ["Y:\\PROJETOS\\260102_BETA", "processar ", "", "", "", "", "", ""],
    ["", "", "", "", "", "", "", ""],
    ["Y:\\PROJETOS\\260103_GAMA", " AutoLogagem", "", "", "", "", "", ""],
]
CABECALHOS_REPETIDOS = [
    ["Caminho", "Status", "", "Status", "", "Caminho"],
    ["Y:\\A", "Processar", "x", "Logado", "y", "Y:\\B"],
    ["Y:\\C", "", "", "", "", ""],
]
CAMINHOS_ESTRANHOS = [
    list(HEADER[:3]),
    ['"Y:\\PROJETOS\\260101 ALFA"', "Processar", ""],
    ["'Y:\\PROJETOS\\260102 BETA'  ", "Processar", ""],
    ["  Y:\\PROJETOS\\260103 GAMA\\", "AutoLogagem", ""],
    ["\\\\servidor\\compartilhado\\260104 ação {x} [y] $z;|", "Logado", "(Manual) 11267"],
]

CASOS: dict[str, dict[str, Any]] = {
    # Leitura autenticada.
    "planilha_normal": scenario(READ),
    "le_duas_vezes_sem_reautenticar": scenario([["read_data"], ["read_data"]]),
    "so_cabecalho": scenario(READ, grid=[list(HEADER)]),
    "linhas_vazias_no_meio": scenario(READ, grid=LINHAS_VAZIAS),
    "cabecalhos_repetidos_e_vazios": scenario(READ, grid=CABECALHOS_REPETIDOS),
    "caminhos_com_aspas_e_espacos": scenario(READ, grid=CAMINHOS_ESTRANHOS),
    "uma_coluna_so": scenario(READ, grid=[["Caminho"], ["Y:\\A"], ["Y:\\B"]]),
    "duas_colunas": scenario(READ, grid=[["Caminho", "Status"], ["Y:\\A", "Processar"]]),
    "cabecalho_sem_colunas": scenario(READ, grid=[[], [], []]),
    "linha_mais_curta_que_o_cabecalho": scenario(READ, grid=[["a", "b", "c"], ["1"], ["1", "2", "3"]]),
    "linha_mais_longa_que_o_cabecalho": scenario(READ, grid=[["a", "b"], ["1", "2", "3"]], csv=CSV_SIMPLES),
    # Planilha vazia ou leitura com falha: cai no CSV público.
    "vazia_e_csv_responde": scenario(READ, grid=[], csv=CSV_SIMPLES),
    "vazia_e_csv_falha": scenario(READ, grid=[]),
    "get_all_values_devolve_none": scenario(READ, returns={"get_all_values": {"1": None}}, csv=CSV_SIMPLES),
    "leitura_falha_e_csv_responde": scenario(READ, fail={"get_all_values": [1]}, csv=CSV_COM_VAZIOS),
    "leitura_falha_e_csv_falha": scenario(READ, fail={"get_all_values": [1]}),
    "primeira_leitura_no_csv_segunda_autenticada": scenario(
        [["read_data"], ["read_data"]], fail={"get_all_values": [1]}, csv=CSV_SIMPLES
    ),
    "csv_devolve_none": scenario(READ, grid=[], returns={"read_csv": {"1": None}}),
    "csv_so_com_cabecalho": scenario(READ, grid=[], csv="Caminho,Status\n"),
    "aba_com_espacos_e_simbolos_na_url": scenario(
        READ, grid=[], page_name="Aba de teste & cia/2026 ç", csv=CSV_SIMPLES
    ),
    "worksheet_devolve_none_cai_no_csv": scenario(READ, returns={"worksheet": {"1": None}}, csv=CSV_SIMPLES),
    # Sem autenticação: lê pelo CSV (somente leitura) e cada escrita tenta autenticar de novo e falha.
    "sem_autenticacao_csv_responde": scenario(READ, csv=CSV_COM_VAZIOS, **SEM_AUTH),
    "sem_autenticacao_csv_falha": scenario(READ, **SEM_AUTH),
    "aba_inexistente_csv_responde": scenario(READ, worksheet_missing=True, csv=CSV_SIMPLES),
    "modo_csv_escritas_falham": scenario(
        [
            ["read_data"],
            ["update_status", "Y:\\PROJETOS\\260101_ALFA", "Processando", 2],
            ["update_status", "Y:\\PROJETOS\\260101_ALFA", "Erro"],
            ["get_status_of_row", 2],
            ["update_job_id", "11267", 2],
            ["find_next_available_row"],
            ["append_autologagem_rows", [{"local_path": "Y:\\NOVA", "size_bytes": 10}]],
            ["append_autologagem_rows", []],
        ],
        csv=CSV_SIMPLES,
        **SEM_AUTH,
    ),
    # validate_data sozinho.
    "valida_none": scenario([["validate_data", None]]),
    "valida_tabela_sem_linhas": scenario(
        [["validate_data", {"@frame": {"columns": ["a", "b"], "rows": []}}]]
    ),
    "valida_uma_coluna": scenario([["validate_data", {"@frame": {"columns": ["a"], "rows": [["1"]]}}]]),
    "valida_cinco_colunas": scenario(
        [
            [
                "validate_data",
                {"@frame": {"columns": ["a", "b", "", "b", "e"], "rows": [["1", "2", "3", "4", "5"]]}},
            ]
        ]
    ),
}


@pytest.fixture(scope="module")
def golden(tmp_path_factory: pytest.TempPathFactory) -> tuple[dict[str, Any], dict[str, Any]]:
    """Roda todos os cenários no legado (um subprocesso) e devolve (cenários resolvidos, resultados)."""
    sandbox = create_sandbox(tmp_path_factory.mktemp("planilha-leitura"))
    casos = {nome: resolve_paths(caso, sandbox.root / "_dados") for nome, caso in CASOS.items()}
    return casos, run_legacy(sandbox, casos)


@pytest.mark.parametrize("nome", sorted(CASOS))
def test_leitura_igual_ao_legado(nome: str, golden: tuple[dict[str, Any], dict[str, Any]]) -> None:
    """Mesmas chamadas, mesmo DataFrame (colunas, índice, tipos, valores) e mesmas linhas de log."""
    casos, legado = golden
    assert_same(legado[nome], run_new(casos[nome]), casos[nome])


def test_dataframe_do_legado_nao_filtra_nada(golden: tuple[dict[str, Any], dict[str, Any]]) -> None:
    """Confere no LEGADO: linhas vazias ficam, o índice é 0..n-1 e tudo é texto (linha = índice + 2)."""
    casos, legado = golden
    tabela = legado["linhas_vazias_no_meio"]["steps"][0]["result"]
    assert tabela["shape"] == [6, 8]
    assert (tabela["index_type"], tabela["index"]) == ("RangeIndex", ["0", "1", "2", "3", "4", "5"])
    assert tabela["columns"] == [repr(nome) for nome in HEADER]
    grade = casos["linhas_vazias_no_meio"]["grid"]
    for indice, valores in enumerate(tabela["values"]):
        assert valores == [f"str:{celula!r}" for celula in grade[indice + 1]], (
            f"linha {indice + 2} da planilha"
        )
    repetidos = legado["cabecalhos_repetidos_e_vazios"]["steps"][0]["result"]
    assert repetidos["columns"] == ["'Caminho'", "'Status'", "''", "'Status'", "''", "'Caminho'"]
    estranhos = legado["caminhos_com_aspas_e_espacos"]["steps"][0]["result"]
    assert estranhos["values"][1][0] == "str:\"'Y:\\\\PROJETOS\\\\260102 BETA'  \""


def test_cenarios_de_leitura_exercitam_o_que_dizem(golden: tuple[dict[str, Any], dict[str, Any]]) -> None:
    """Confere no LEGADO os retornos e a ordem das chamadas dos cenários principais."""
    _, legado = golden
    assert results(legado["planilha_normal"]) == ["<DataFrame>", "True"]
    assert results(legado["so_cabecalho"]) == ["<DataFrame>", "False"]
    assert results(legado["uma_coluna_so"]) == ["<DataFrame>", "False"]
    assert results(legado["vazia_e_csv_falha"]) == ["None", "False"]
    assert results(legado["csv_devolve_none"]) == ["None", "False"]
    assert methods(legado["le_duas_vezes_sem_reautenticar"])[-2:] == ["get_all_values", "get_all_values"]
    assert methods(legado["vazia_e_csv_responde"])[-2:] == ["get_all_values", "read_csv"]
    assert methods(legado["sem_autenticacao_csv_responde"]) == ["oauth", "read_csv"]
    assert messages(legado["vazia_e_csv_responde"], "WARNING") == ["A planilha consultada está vazia."]
    assert messages(legado["linha_mais_longa_que_o_cabecalho"], "ERROR") == [
        "Falha ao ler dados da planilha autenticada."
    ]
    assert messages(legado["uma_coluna_so"], "ERROR") == [
        "Estrutura da planilha inválida: requer pelo menos 2 colunas (Caminho e Status)."
    ]


def test_url_do_csv_publico_do_legado(golden: tuple[dict[str, Any], dict[str, Any]]) -> None:
    """A URL é a do gviz, com o ID, e só os espaços do nome da aba viram %20."""
    _, legado = golden
    base = f"https://docs.google.com/spreadsheets/d/{SPREADSHEET_ID}/gviz/tq?tqx=out:csv&sheet="
    assert legado["vazia_e_csv_responde"]["calls"][-1] == [
        "pandas",
        "read_csv",
        repr((base + "Aba%20de%20teste",)),
        [],
    ]
    url = base + "Aba%20de%20teste%20&%20cia/2026%20ç"
    assert legado["aba_com_espacos_e_simbolos_na_url"]["calls"][-1][2] == repr((url,))
    assert legado["vazia_e_csv_responde"]["logs"][-2][2] == f"url={base}Aba%20de%20teste"


def test_modo_csv_do_legado_tenta_autenticar_em_cada_escrita(
    golden: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    """Sem aba autenticada, cada método refaz a autenticação inteira, falha e nada é gravado."""
    casos, legado = golden
    modo = legado["modo_csv_escritas_falham"]
    falha = "Falha de autenticação no Google Sheets ao tentar adicionar linhas."
    assert results(modo) == [
        "<DataFrame>",
        "False",
        "False",
        "None",
        "False",
        "2",
        f"(False, 0, {falha!r})",
        "(True, 0, 'Nenhum item selecionado para inserção.')",
    ]
    assert methods(modo) == ["oauth", "read_csv", "oauth", "oauth", "oauth", "oauth", "oauth", "oauth"]
    assert modo["grid"] == normal_grid() == casos["modo_csv_escritas_falham"]["grid"]
    assert (
        messages(modo, "WARNING").count("Sem credenciais para atualizar status para 'Erro' na planilha.") == 1
    )
    # Job ID no modo CSV: o pandas lê a coluna como número e a célula vazia vira NaN (pendência conhecida).
    tabela = modo["steps"][0]["result"]
    assert tabela["dtypes"][2] == "float64"
    assert [linha[2] for linha in tabela["values"]] == ["float:nan", "float:11267.0"]


def test_novo_marca_somente_leitura_sem_mudar_o_resto(golden: tuple[dict[str, Any], dict[str, Any]]) -> None:
    """read_only acompanha a origem dos dados em cada passo (o golden já provou que os retornos não mudam)."""
    casos, _ = golden
    assert run_new(casos["planilha_normal"])["read_only"] == [False, False]
    assert run_new(casos["sem_autenticacao_csv_responde"])["read_only"] == [True, True]
    assert run_new(casos["sem_autenticacao_csv_falha"])["read_only"] == [False, False]
    assert run_new(casos["primeira_leitura_no_csv_segunda_autenticada"])["read_only"] == [True, False]
    assert run_new(casos["modo_csv_escritas_falham"])["read_only"] == [True] * 8

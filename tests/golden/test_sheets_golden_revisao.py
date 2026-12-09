"""Golden da planilha, revisão adversarial: pontos que a primeira bateria deixava passar com mutação.

Cada cenário aqui nasceu de uma mutação do código novo que os outros goldens não pegavam (o código estava
certo, mas nada impedia uma regressão): nome da aba com espaços nas pontas, métodos chamados pela
instância, aba "falsa" (0, "", []), busca com caminho None sem linhas, ID que não é texto, leitura que
devolve um valor falso e cabeçalho que não é lista. No fim, os DataFrames do novo são comparados com os do
legado por `pandas.testing.assert_frame_equal` (o do legado vem serializado do subprocesso).
"""

from __future__ import annotations

import warnings
from typing import Any

import pandas as pd
import pytest

from .harness import create_sandbox
from .sheets_support import (
    HEADER,
    PAGE,
    SPREADSHEET_ID,
    STUB_STEP,
    assert_same,
    capture_logs,
    decode_frame,
    messages,
    methods,
    new_client,
    resolve_paths,
    results,
    run_legacy,
    run_new,
    scenario,
)

ALFA = "Y:\\PROJETOS\\260101_ALFA"
ITEM = {"local_path": "Y:\\NOVA\\260201_UM", "size_bytes": 4096}
CSV = 'Caminho,Status,Job ID\n"Y:\\PROJETOS\\260101_ALFA",Processar,\n'
CSV_REPETIDO = 'a,a,,\n1,2,3,4\n,,,\n"x y",TRUE,2.5,\n'
ABA_COM_PONTAS = "  Aba de teste  "
ID_NUMERO = 987654321012
LER = [["read_data"]]
NEXT = [["find_next_available_row"]]
ESCRITAS = [
    ["update_status", ALFA, "Processando", 2],
    ["update_status", ALFA, "Erro"],
    ["get_status_of_row", 2],
    ["update_job_id", "11267", 2],
    ["find_next_available_row"],
    ["append_autologagem_rows", [ITEM]],
]
TUDO = [["authenticate"], ["read_data"], ["validate_data", "@df"], *ESCRITAS, ["read_data"]]
LINHAS_VAZIAS = [
    list(HEADER),
    [ALFA, "Processar", "", "", "", "", "", ""],
    ["", "", "", "", "", "", "", ""],
    ["   ", "", "", "", "", "", "", ""],
    ["Y:\\PROJETOS\\260102_BETA", "processar ", "", "", "", "", "", ""],
    ["", "", "", "", "", "", "", ""],
]
REPETIDOS = [
    ["Caminho", "Status", "", "Status", "", "Caminho"],
    ["Y:\\A", "Processar", "x", "Logado", "y", "Y:\\B"],
    ["Y:\\C", "", "", "", "", ""],
]
ESTRANHOS = [
    list(HEADER[:3]),
    ['"Y:\\PROJETOS\\260101 ALFA"', "Processar", ""],
    ["'Y:\\PROJETOS\\260102 BETA'  ", "Processar", ""],
    ["\\\\servidor\\compartilhado\\260104 ação {x} [y] $z;|", "Logado", "(Manual) 11267"],
]
TREZENTAS = [list(HEADER)] + [[f"Y:\\P\\{n:03d}", "Processar", "", "", "", "", "", ""] for n in range(300)]


def sempre(value: Any) -> dict[str, Any]:
    """Monta a troca de retorno que vale para as 12 primeiras chamadas do método."""
    return {str(number): value for number in range(1, 13)}


# Leituras cujo DataFrame é comparado com o do legado por assert_frame_equal (grade autenticada ou CSV).
QUADROS: dict[str, dict[str, Any]] = {
    "quadro_normal": scenario(LER),
    "quadro_so_cabecalho": scenario(LER, grid=[list(HEADER)]),
    "quadro_linhas_vazias_no_meio": scenario(LER, grid=LINHAS_VAZIAS),
    "quadro_cabecalhos_repetidos_e_vazios": scenario(LER, grid=REPETIDOS),
    "quadro_caminhos_com_aspas_e_espacos": scenario(LER, grid=ESTRANHOS),
    "quadro_uma_coluna": scenario(LER, grid=[["Caminho"], ["Y:\\A"], ["Y:\\B"]]),
    "quadro_cabecalho_sem_colunas": scenario(LER, grid=[[], [], []]),
    "quadro_linha_mais_curta": scenario(LER, grid=[["a", "b", "c"], ["1"], ["1", "2", "3"]]),
    "quadro_trezentas_linhas": scenario(LER, grid=TREZENTAS),
    "quadro_csv_simples": scenario(LER, grid=[], csv=CSV),
    "quadro_csv_repetidos_vazios_e_tipos": scenario(LER, grid=[], csv=CSV_REPETIDO),
    "quadro_csv_so_cabecalho": scenario(LER, grid=[], csv="Caminho,Status\n"),
}
# Só estas têm todas as linhas do tamanho do cabeçalho (como o gspread real sempre devolve).
GRADES_REGULARES = (
    "quadro_normal",
    "quadro_so_cabecalho",
    "quadro_linhas_vazias_no_meio",
    "quadro_cabecalhos_repetidos_e_vazios",
    "quadro_caminhos_com_aspas_e_espacos",
    "quadro_uma_coluna",
    "quadro_trezentas_linhas",
)

CASOS: dict[str, dict[str, Any]] = {
    **QUADROS,
    # O nome da aba vai cru para worksheet(); na URL do CSV só os espaços viram %20.
    "aba_com_espacos_nas_pontas": scenario(
        [["authenticate"], ["read_data"]], page_name=ABA_COM_PONTAS, grid=[], csv=CSV
    ),
    # Os métodos se chamam pela instância (self.x()), como no legado: o método trocado é obedecido.
    "inclusao_obedece_a_linha_livre_trocada_na_instancia": scenario(
        [[STUB_STEP, "find_next_available_row", 4], ["append_autologagem_rows", [ITEM]]]
    ),
    "metodos_obedecem_ao_authenticate_trocado_que_diz_true": scenario(
        [[STUB_STEP, "authenticate", True], *TUDO[1:]], csv=CSV
    ),
    "metodos_obedecem_ao_authenticate_trocado_que_diz_false": scenario(
        [[STUB_STEP, "authenticate", False], *TUDO[1:]], csv=CSV
    ),
    # Aba "falsa" (0, "" ou []) conta como sem aba: cada método autentica de novo.
    "aba_zero_conta_como_sem_aba": scenario(TUDO, csv=CSV, returns={"worksheet": sempre(0)}),
    "aba_texto_vazio_conta_como_sem_aba": scenario(TUDO, csv=CSV, returns={"worksheet": sempre("")}),
    "aba_lista_vazia_conta_como_sem_aba": scenario(TUDO, csv=CSV, returns={"worksheet": sempre([])}),
    # Busca com caminho None: sem linha de dados não há comparação, então é "não localizado", não erro.
    "busca_caminho_none_so_com_cabecalho": scenario([["update_status", None, "Erro"]], grid=[list(HEADER)]),
    "busca_caminho_none_na_planilha_vazia": scenario([["update_status", None, "Erro"]], grid=[]),
    # ID da planilha que não é texto: vai como veio para open_by_key e entra na URL pelo f-string.
    "id_none": scenario(TUDO, spreadsheet_id=None, csv=CSV, fail={"get_all_values": [1]}),
    "id_numero": scenario(TUDO, spreadsheet_id=ID_NUMERO, csv=CSV, fail={"get_all_values": [1]}),
    # get_all_values devolve um valor falso que não é None: vale 2 sem cair na reserva da coluna A.
    "linha_livre_leitura_devolve_zero": scenario(NEXT, returns={"get_all_values": {"1": 0}}),
    "linha_livre_leitura_devolve_texto_vazio": scenario(NEXT, returns={"get_all_values": {"1": ""}}),
    "linha_livre_leitura_devolve_dicionario_vazio": scenario(NEXT, returns={"get_all_values": {"1": {}}}),
    # row_values devolve algo que não é lista: vale a mesma conta do legado ("in" e ".index" do objeto).
    "cabecalho_devolvido_como_texto": scenario(
        [["update_status", ALFA, "Erro", 2], ["update_job_id", "5", 2]],
        returns={"row_values": {"1": "xxStatus", "2": "..Job ID"}},
    ),
    "cabecalho_devolvido_como_dicionario": scenario(
        [["update_status", ALFA, "Erro", 2], ["update_job_id", "5", 2]],
        returns={"row_values": {"1": {"Status": 1}, "2": {"Job ID": 1}}},
    ),
}

Golden = tuple[dict[str, Any], dict[str, Any]]


@pytest.fixture(scope="module")
def golden(tmp_path_factory: pytest.TempPathFactory) -> Golden:
    """Roda todos os cenários no legado (um subprocesso) e devolve (cenários resolvidos, resultados)."""
    sandbox = create_sandbox(tmp_path_factory.mktemp("planilha-revisao"))
    casos = {nome: resolve_paths(caso, sandbox.root / "_dados") for nome, caso in CASOS.items()}
    return casos, run_legacy(sandbox, casos)


def novo_quadro(caso: dict[str, Any]) -> Any:
    """Lê a planilha do cenário com o SheetClient novo e devolve o DataFrame de verdade (sem serializar)."""
    with capture_logs(), warnings.catch_warnings():
        warnings.simplefilter("ignore")  # o mesmo aviso do pandas aparece nos dois lados
        cliente, _ = new_client(caso)
        return cliente.read_data()


def chamadas_da_instancia(resultado: dict[str, Any], metodo: str) -> int:
    """Conta quantas vezes o dublê posto na instância do leitor foi chamado."""
    return sum(1 for chamada in resultado["calls"] if chamada[:2] == ["leitor", metodo])


@pytest.mark.parametrize("nome", sorted(CASOS))
def test_revisao_igual_ao_legado(nome: str, golden: Golden) -> None:
    """Mesmas chamadas, mesmos retornos, mesmo estado e mesmas linhas de log em cada cenário da revisão."""
    casos, legado = golden
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # aviso do pandas sobre linhas de tamanhos diferentes
        novo = run_new(casos[nome])
    assert_same(legado[nome], novo, casos[nome])


@pytest.mark.parametrize("nome", sorted(QUADROS))
def test_dataframe_identico_ao_do_legado(nome: str, golden: Golden) -> None:
    """assert_frame_equal estrito: valores, tipos das colunas, tipo do índice e nomes (repetidos e vazios)."""
    casos, legado = golden
    do_legado = decode_frame(legado[nome]["frames"][0])
    do_novo = novo_quadro(casos[nome])
    pd.testing.assert_frame_equal(
        do_novo,
        do_legado,
        check_dtype=True,
        check_index_type=True,
        check_column_type=True,
        check_frame_type=True,
        check_names=True,
        check_exact=True,
        check_like=False,
    )
    assert type(do_novo) is type(do_legado) is pd.DataFrame
    assert [str(tipo) for tipo in do_novo.dtypes] == [str(tipo) for tipo in do_legado.dtypes]
    assert list(do_novo.columns) == list(do_legado.columns)
    assert (do_novo.index.name, do_novo.columns.name) == (None, None)
    # Linha da planilha = índice + 2: o índice é o padrão, de 0 em diante, sem filtro nem reordenação.
    assert type(do_novo.index) is type(do_legado.index) is pd.RangeIndex
    assert (do_novo.index.start, do_novo.index.stop, do_novo.index.step) == (0, len(do_legado), 1)


@pytest.mark.parametrize("nome", GRADES_REGULARES)
def test_dataframe_autenticado_espelha_a_grade(nome: str, golden: Golden) -> None:
    """Cada linha i do DataFrame é a linha i + 2 da planilha, célula a célula, e toda célula é texto."""
    casos, legado = golden
    grade = casos[nome]["grid"]
    for quadro in (novo_quadro(casos[nome]), decode_frame(legado[nome]["frames"][0])):
        assert list(quadro.columns) == grade[0]  # nomes repetidos e vazios preservados, na ordem
        assert len(quadro) == len(grade) - 1  # nenhuma linha some (nem as vazias)
        for indice in range(len(quadro)):
            linha = list(quadro.iloc[indice])
            assert linha == grade[indice + 1], f"linha {indice + 2} da planilha"
            assert all(type(celula) is str for celula in linha), f"linha {indice + 2} da planilha"


def test_quadros_do_legado_sao_os_esperados(golden: Golden) -> None:
    """Confere no LEGADO que os cenários de DataFrame exercitam o que dizem (senão nada estaria provado)."""
    _, legado = golden
    assert all(len(legado[nome]["frames"]) == 1 and legado[nome]["frames"][0] for nome in QUADROS)
    vazias = decode_frame(legado["quadro_linhas_vazias_no_meio"]["frames"][0])
    assert vazias.shape == (5, 8) and list(vazias.iloc[1]) == [""] * 8
    repetidos = decode_frame(legado["quadro_cabecalhos_repetidos_e_vazios"]["frames"][0])
    assert list(repetidos.columns) == ["Caminho", "Status", "", "Status", "", "Caminho"]
    assert decode_frame(legado["quadro_so_cabecalho"]["frames"][0]).shape == (0, 8)
    assert decode_frame(legado["quadro_trezentas_linhas"]["frames"][0]).shape == (300, 8)
    assert methods(legado["quadro_csv_simples"])[-1] == "read_csv"
    do_csv = decode_frame(legado["quadro_csv_repetidos_vazios_e_tipos"]["frames"][0])
    assert do_csv.shape == (3, 4) and methods(legado["quadro_csv_repetidos_vazios_e_tipos"])[-1] == "read_csv"


def test_nome_da_aba_vai_cru_no_legado(golden: Golden) -> None:
    """Espaços nas pontas do nome da aba chegam a worksheet(); na URL do CSV cada um vira %20."""
    _, legado = golden
    chamadas = legado["aba_com_espacos_nas_pontas"]["calls"]
    assert ["book", "worksheet", repr((ABA_COM_PONTAS,)), []] in chamadas
    base = f"https://docs.google.com/spreadsheets/d/{SPREADSHEET_ID}/gviz/tq?tqx=out:csv&sheet="
    assert chamadas[-1] == ["pandas", "read_csv", repr((base + "%20%20Aba%20de%20teste%20%20",)), []]
    assert PAGE == ABA_COM_PONTAS.strip()  # o cenário só difere do normal pelas pontas


def test_metodos_trocados_na_instancia_sao_obedecidos_no_legado(golden: Golden) -> None:
    """Confere no LEGADO: append usa self.find_next_available_row() e todos usam self.authenticate()."""
    _, legado = golden
    trocada = legado["inclusao_obedece_a_linha_livre_trocada_na_instancia"]
    assert chamadas_da_instancia(trocada, "find_next_available_row") == 1
    assert "get_all_values" not in methods(trocada)
    assert trocada["calls"][-1][3][1] == ["range_name", "'A4'"]
    diz_true = legado["metodos_obedecem_ao_authenticate_trocado_que_diz_true"]
    # read_data, 2 x update_status, consulta, Job ID, linha livre, inclusão (2: a dela e a da linha livre)
    # e read_data de novo.
    assert chamadas_da_instancia(diz_true, "authenticate") == 9
    assert set(methods(diz_true)) == {"authenticate", "read_csv"}  # nunca chegou ao gspread
    assert results(diz_true)[2:8] == [
        "False",
        "False",
        "None",
        "False",
        "2",
        "(False, 0, \"Falha ao inserir linhas na planilha: 'NoneType' object has no attribute 'row_count'\")",
    ]
    diz_false = legado["metodos_obedecem_ao_authenticate_trocado_que_diz_false"]
    assert chamadas_da_instancia(diz_false, "authenticate") == 8
    assert set(methods(diz_false)) == {"authenticate", "read_csv"}
    assert "Sem credenciais para atualizar Job ID para '11267' na planilha." in messages(diz_false, "WARNING")


def test_aba_falsa_conta_como_sem_aba_no_legado(golden: Golden) -> None:
    """Confere no LEGADO: com a aba valendo 0, "" ou [], authenticate diz True e tudo autentica de novo."""
    _, legado = golden
    for nome in (
        "aba_zero_conta_como_sem_aba",
        "aba_texto_vazio_conta_como_sem_aba",
        "aba_lista_vazia_conta_como_sem_aba",
    ):
        resultado = legado[nome]
        assert results(resultado)[0] == "True", nome
        # authenticate, read_data, 2 x update_status, consulta, Job ID, linha livre, inclusão (2) e read_data.
        assert methods(resultado).count("worksheet") == 10, nome
        assert results(resultado)[7] == "2", nome  # find_next_available_row sem aba
        assert "get_all_values" not in methods(resultado), nome


def test_casos_estranhos_no_legado(golden: Golden) -> None:
    """Confere no LEGADO os retornos dos demais cenários da revisão."""
    _, legado = golden
    for nome in ("busca_caminho_none_so_com_cabecalho", "busca_caminho_none_na_planilha_vazia"):
        assert results(legado[nome]) == ["False"], nome
        assert messages(legado[nome], "WARNING") == ["Caminho 'None' não foi localizado na planilha."], nome
        assert messages(legado[nome], "ERROR") == [], nome
    assert ["client", "open_by_key", "(None,)", []] in legado["id_none"]["calls"]
    assert ["client", "open_by_key", f"({ID_NUMERO},)", []] in legado["id_numero"]["calls"]
    pedidos = [chamada[2] for chamada in legado["id_numero"]["calls"] if chamada[1] == "read_csv"]
    assert len(pedidos) == 1 and f"/spreadsheets/d/{ID_NUMERO}/gviz/" in pedidos[0]
    for nome in (
        "linha_livre_leitura_devolve_zero",
        "linha_livre_leitura_devolve_texto_vazio",
        "linha_livre_leitura_devolve_dicionario_vazio",
    ):
        assert results(legado[nome]) == ["2"], nome
        assert "col_values" not in methods(legado[nome]), nome
    gravacoes = {
        nome: [c[2] for c in legado[nome]["calls"] if c[1] == "update_cell"]
        for nome in ("cabecalho_devolvido_como_texto", "cabecalho_devolvido_como_dicionario")
    }
    # Texto: "Status" in "xxStatus" e .index dá 2 (coluna 3); "Job ID" em "..Job ID" também dá 2 (coluna 3).
    assert gravacoes["cabecalho_devolvido_como_texto"] == ["(2, 3, 'Erro')", "(2, 3, '5')"]
    # Dicionário: "in" acha a chave, mas dict não tem .index: cai na reserva B e C.
    assert gravacoes["cabecalho_devolvido_como_dicionario"] == ["(2, 2, 'Erro')", "(2, 3, '5')"]

"""Golden da planilha, autenticação: as 3 vias e cada ponto de falha dão o MESMO resultado nos dois."""

from __future__ import annotations

from typing import Any

import pytest

from .harness import create_sandbox
from .sheets_support import (
    EMAIL,
    EXISTING,
    MISSING,
    SPREADSHEET_ID,
    assert_same,
    messages,
    methods,
    resolve_paths,
    results,
    run_legacy,
    run_new,
    scenario,
)

AUTH = [["authenticate"]]
TWICE = [["authenticate"], ["authenticate"]]
SA = ["from_service_account_file", "authorize"]
OPEN = ["open_by_key", "worksheet"]

CASOS: dict[str, dict[str, Any]] = {
    # 1ª via: conta de serviço.
    "conta_de_servico": scenario(AUTH),
    "conta_de_servico_sem_email": scenario(AUTH, email=None),
    "conta_de_servico_com_email_que_nao_e_email": scenario(TWICE, email="None"),
    "conta_de_servico_com_email_curto": scenario(TWICE, email="a@b"),
    "credencial_pelo_ambiente": scenario(AUTH, credentials_path=None, env_credentials=EXISTING),
    "credencial_vazia_usa_o_ambiente": scenario(AUTH, credentials_path="", env_credentials=EXISTING),
    "parametro_vence_o_ambiente": scenario(AUTH, credentials_path=MISSING, env_credentials=EXISTING),
    # 2ª via: a conta de serviço falha (JSON inválido, authorize recusado) e o OAuth usa o mesmo arquivo.
    "json_invalido_cai_no_oauth_com_arquivo": scenario(AUTH, fail={"from_service_account_file": [1]}),
    "authorize_falha_cai_no_oauth_com_arquivo": scenario(AUTH, fail={"authorize": [1]}),
    "conta_de_servico_e_oauth_com_arquivo_falham": scenario(
        AUTH, fail={"from_service_account_file": [1], "oauth": [1]}
    ),
    # 3ª via: sem arquivo (ou arquivo ausente), o OAuth abre o navegador.
    "arquivo_ausente_abre_navegador": scenario(AUTH, credentials_path=MISSING),
    "arquivo_ausente_e_navegador_falha": scenario(AUTH, credentials_path=MISSING, fail={"oauth": [1]}),
    "arquivo_ausente_pelo_ambiente": scenario(AUTH, credentials_path=None, env_credentials=MISSING),
    "sem_arquivo_abre_navegador": scenario(AUTH, credentials_path=None),
    "sem_arquivo_e_navegador_falha": scenario(AUTH, credentials_path=None, fail={"oauth": [1]}),
    "ambiente_vazio_conta_como_sem_arquivo": scenario(AUTH, credentials_path=None, env_credentials=""),
    # Abertura da planilha e da aba.
    "planilha_nao_abre": scenario(AUTH, fail={"open_by_key": [1]}),
    "aba_inexistente": scenario(AUTH, worksheet_missing=True),
    "aba_inexistente_duas_vezes": scenario(TWICE, worksheet_missing=True),
    "aba_com_aspas_e_acentos": scenario(AUTH, page_name="Aba 'ção' \"2026\""),
    "id_vazio": scenario(AUTH, spreadsheet_id=""),
    "id_curto_some_inteiro_do_log": scenario(AUTH, spreadsheet_id="ID-CURTO"),
    # Repetições e retornos estranhos.
    "autentica_duas_vezes": scenario(TWICE),
    "segunda_autenticacao_falha_e_a_aba_antiga_fica": scenario(TWICE, fail={"open_by_key": [2]}),
    "segunda_autenticacao_sem_cliente_novo": scenario(
        TWICE, fail={"from_service_account_file": [2], "oauth": [1]}
    ),
    "authorize_devolve_none": scenario(AUTH, returns={"authorize": {"1": None}}),
    "worksheet_devolve_none": scenario(
        [["authenticate"], ["update_status", "Y:\\X", "Erro", 2]],
        returns={"worksheet": {"1": None, "2": None}},
    ),
}


@pytest.fixture(scope="module")
def golden(tmp_path_factory: pytest.TempPathFactory) -> tuple[dict[str, Any], dict[str, Any]]:
    """Roda todos os cenários no legado (um subprocesso) e devolve (cenários resolvidos, resultados)."""
    sandbox = create_sandbox(tmp_path_factory.mktemp("planilha-auth"))
    casos = {nome: resolve_paths(caso, sandbox.root / "_dados") for nome, caso in CASOS.items()}
    return casos, run_legacy(sandbox, casos)


@pytest.mark.parametrize("nome", sorted(CASOS))
def test_autenticacao_igual_ao_legado(nome: str, golden: tuple[dict[str, Any], dict[str, Any]]) -> None:
    """Mesmas chamadas ao gspread, mesmos retornos, mesmo estado e mesmas linhas de log."""
    casos, legado = golden
    assert_same(legado[nome], run_new(casos[nome]), casos[nome])


def test_as_tres_vias_na_ordem_do_legado(golden: tuple[dict[str, Any], dict[str, Any]]) -> None:
    """Confere no LEGADO que os cenários exercitam o que dizem (senão o golden não provaria nada)."""
    _, legado = golden
    assert methods(legado["conta_de_servico"]) == [*SA, *OPEN]
    assert methods(legado["json_invalido_cai_no_oauth_com_arquivo"]) == [SA[0], "oauth", *OPEN]
    assert methods(legado["authorize_falha_cai_no_oauth_com_arquivo"]) == [*SA, "oauth", *OPEN]
    assert methods(legado["arquivo_ausente_abre_navegador"]) == ["oauth", *OPEN]
    assert methods(legado["sem_arquivo_abre_navegador"]) == ["oauth", *OPEN]
    assert methods(legado["parametro_vence_o_ambiente"]) == ["oauth", *OPEN]
    assert methods(legado["credencial_vazia_usa_o_ambiente"]) == [*SA, *OPEN]
    assert methods(legado["ambiente_vazio_conta_como_sem_arquivo"]) == ["oauth", *OPEN]


def test_argumentos_das_tres_vias(golden: tuple[dict[str, Any], dict[str, Any]]) -> None:
    """Scopes e argumentos nomeados de cada via são os do legado (e o novo os repete: ver o golden)."""
    casos, legado = golden
    scopes = "['https://www.googleapis.com/auth/spreadsheets', 'https://www.googleapis.com/auth/drive']"
    arquivo = casos["conta_de_servico"]["credentials_path"]
    chamadas = legado["authorize_falha_cai_no_oauth_com_arquivo"]["calls"]
    assert chamadas[0] == ["Credentials", "from_service_account_file", repr((arquivo,)), [["scopes", scopes]]]
    assert chamadas[1] == ["gspread", "authorize", "(<credencial falsa>,)", []]
    assert chamadas[2] == [
        "gspread",
        "oauth",
        "()",
        [["scopes", scopes], ["credentials_filename", repr(arquivo)]],
    ]
    assert chamadas[3] == ["client", "open_by_key", repr((SPREADSHEET_ID,)), []]
    assert chamadas[4] == ["book", "worksheet", "('Aba de teste',)", []]
    assert legado["sem_arquivo_abre_navegador"]["calls"][0] == [
        "gspread",
        "oauth",
        "()",
        [["scopes", scopes]],
    ]


def test_falhas_deixam_o_estado_do_legado(golden: tuple[dict[str, Any], dict[str, Any]]) -> None:
    """Aba inexistente: client preenchido e sheet None; falha antes do cliente: os dois None."""
    _, legado = golden
    passo = legado["aba_inexistente"]["steps"][0]
    assert (passo["result"]["repr"], passo["client"], passo["sheet"]) == (
        "False",
        "<cliente falso via authorize>",
        "None",
    )
    passo = legado["planilha_nao_abre"]["steps"][0]
    assert (passo["result"]["repr"], passo["client"], passo["sheet"]) == (
        "False",
        "<cliente falso via authorize>",
        "None",
    )
    passo = legado["conta_de_servico_e_oauth_com_arquivo_falham"]["steps"][0]
    assert (passo["result"]["repr"], passo["client"], passo["sheet"]) == ("False", "None", "None")
    passo = legado["sem_arquivo_e_navegador_falha"]["steps"][0]
    assert (passo["result"]["repr"], passo["client"], passo["sheet"]) == ("False", "None", "None")
    falha = "Falha de autenticação ou abertura da planilha Google Sheets."
    assert messages(legado["aba_inexistente"], "ERROR") == [falha]
    assert legado["aba_inexistente"]["logs"][-1][2] == "exception=Aba de teste"


def test_comportamentos_estranhos_preservados(golden: tuple[dict[str, Any], dict[str, Any]]) -> None:
    """Esquisitices do legado que o golden prova que continuam iguais (para o dono decidir depois)."""
    _, legado = golden
    # A 2ª autenticação falha ao abrir a planilha: devolve False, mas a aba ANTIGA continua em uso.
    passos = legado["segunda_autenticacao_falha_e_a_aba_antiga_fica"]["steps"]
    assert [p["result"]["repr"] for p in passos] == ["True", "False"]
    assert passos[1]["sheet"] == "<aba falsa>"
    # A 2ª autenticação não consegue cliente novo: o cliente ANTIGO fica guardado.
    passos = legado["segunda_autenticacao_sem_cliente_novo"]["steps"]
    assert (passos[1]["result"]["repr"], passos[1]["client"]) == ("False", "<cliente falso via authorize>")
    # worksheet() devolve None: authenticate diz True, com "Conexão estabelecida", e a aba é None.
    estranho = legado["worksheet_devolve_none"]
    assert results(estranho) == ["True", "False"]
    assert estranho["steps"][0]["sheet"] == "None"
    assert "Conexão estabelecida com a aba 'Aba de teste' da planilha." in messages(estranho, "SUCCESS")
    assert messages(estranho, "ERROR") == ["Falha ao atualizar status na planilha."]
    # O e-mail da conta de serviço vai inteiro para o log do legado (no novo, mascarado: ver diferenças).
    assert legado["conta_de_servico"]["logs"][2][2] == f"client_email={EMAIL}"
    assert legado["conta_de_servico_sem_email"]["logs"][2][2] == "client_email=N/A"

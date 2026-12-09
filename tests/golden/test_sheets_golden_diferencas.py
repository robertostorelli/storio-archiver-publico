"""Golden da planilha, diferenças declaradas: só aqui o app novo faz, de propósito, diferente do legado."""

from __future__ import annotations

import datetime as dt
import inspect
import sys
from typing import Any

import pytest

from storio_archiver.core.clock import FakeClock, SystemClock
from storio_archiver.sheets.client import SheetClient, SheetDeps

from .harness import create_sandbox
from .sheets_support import (
    EMAIL,
    LAST_DF,
    MISSING,
    NO_DEFAULT,
    SPREADSHEET_ID,
    TODAY,
    Stage,
    assert_same,
    capture_logs,
    comparable,
    describe_api,
    inherited,
    leaks,
    masked,
    messages,
    methods,
    new_client,
    resolve_paths,
    results,
    run_legacy,
    run_legacy_api,
    run_new,
    scenario,
)

# Cada diferença declarada entre o legado e o app novo tem um teste `test_diferenca_<chave>` abaixo.
DIFERENCAS_DECLARADAS = {
    "somente_leitura": "atributo novo read_only: True quando os dados vieram do CSV público, só isso",
    "sem_navegador": "SheetDeps.allow_interactive=False não tenta o OAuth pelo navegador e devolve False",
    "relogio_injetado": "a data da inclusão vem de deps.clock.now(), não de datetime.now()",
    "mascara_no_log": "ID da planilha e e-mail da conta de serviço mascarados no log (4 primeiros visíveis)",
    "deps_no_construtor": "parâmetro novo deps (só por nome) e atributos de apoio; cache em .columns",
}

ALFA = "Y:\\PROJETOS\\260101_ALFA"
ITEM = {"local_path": "Y:\\NOVA\\260201_UM", "size_bytes": 123456789}
CSV = 'Caminho,Status,Job ID\n"Y:\\PROJETOS\\260101_ALFA",Processar,\n'
SEM_AUTH = {"credentials_path": MISSING, "fail": {"oauth": "sempre"}}
USO_COMPLETO = [
    ["authenticate"],
    ["read_data"],
    ["validate_data", LAST_DF],
    ["update_status", ALFA, "Processando", 2],
    ["update_status", ALFA, "Erro"],
    ["get_status_of_row", 2],
    ["update_job_id", "11267", 2],
    ["find_next_available_row"],
    ["append_autologagem_rows", [ITEM]],
]
AVISO_SEM_NAVEGADOR = "Autenticação pelo navegador desativada neste modo: a planilha não foi autenticada."
FALHA_AUTH = "Falha de autenticação ou abertura da planilha Google Sheets."
ANTES_DO_NAVEGADOR = ("Arquivo JSON de credenciais", "Nenhum arquivo JSON configurado.")

CASOS: dict[str, dict[str, Any]] = {
    "autenticada": scenario(USO_COMPLETO),
    "csv_depois_autenticada": scenario(
        [["read_data"], ["read_data"], ["read_data"]], fail={"get_all_values": [1, 3]}, csv=CSV
    ),
    "csv_que_falha": scenario([["read_data"], ["read_data"]], fail={"get_all_values": [1]}),
    "csv_responde_e_depois_falha": scenario(
        [["read_data"], ["read_data"], ["read_data"]],
        fail={"get_all_values": "sempre", "read_csv": [2]},
        csv=CSV,
    ),
    "arquivo_ausente_navegador_falha": scenario(USO_COMPLETO, csv=CSV, **SEM_AUTH),
    "sem_arquivo_navegador_falha": scenario(
        USO_COMPLETO, csv=CSV, credentials_path=None, fail={"oauth": "sempre"}
    ),
    "arquivo_ausente_navegador_funciona": scenario(USO_COMPLETO, credentials_path=MISSING),
    "json_invalido_usa_oauth_com_arquivo": scenario(USO_COMPLETO, fail={"from_service_account_file": [1]}),
    "inclusao": scenario([["append_autologagem_rows", [ITEM]]]),
    "inclusao_falha_com_id_no_erro": scenario([["append_autologagem_rows", [ITEM]]], fail={"update": [1]}),
    "consulta_falha_com_id_no_erro": scenario([["get_status_of_row", 2]], fail={"cell": [1]}),
}


class CountingClock(FakeClock):
    """Relógio falso que conta quantas vezes a hora foi pedida."""

    def __init__(self, start: dt.datetime) -> None:
        """Começa na hora dada, com o contador zerado."""
        super().__init__(start)
        self.asked = 0

    def now(self) -> dt.datetime:
        """Conta o pedido e devolve a hora simulada."""
        self.asked += 1
        return super().now()


@pytest.fixture(scope="module")
def golden(tmp_path_factory: pytest.TempPathFactory) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Roda os cenários no legado e devolve (cenários resolvidos, resultados, descrição da classe legada)."""
    sandbox = create_sandbox(tmp_path_factory.mktemp("planilha-diferencas"))
    casos = {nome: resolve_paths(caso, sandbox.root / "_dados") for nome, caso in CASOS.items()}
    return casos, run_legacy(sandbox, casos), run_legacy_api(sandbox)


def sem_navegador(old: dict[str, Any], data: dict[str, Any]) -> list[list[str]]:
    """Monta, a partir do log do legado, as linhas herdadas esperadas com a via do navegador desligada."""
    expected: list[list[str]] = []
    for level, msg, dev in old["logs"]:
        if msg == FALHA_AUTH:
            continue
        if msg.startswith(ANTES_DO_NAVEGADOR):
            motivo = (
                "arquivo de credenciais não existe"
                if data["credentials_path"]
                else "nenhum arquivo de credenciais"
            )
            dev = f"motivo={motivo}, creds_file={data['credentials_path']}"
            level, msg = "WARNING", AVISO_SEM_NAVEGADOR
        expected.append([level, masked(msg, data), masked(dev, data)])
    return expected


def by_code(result: dict[str, Any], code: str) -> list[list[str]]:
    """Devolve as linhas do log novo que têm o código pedido."""
    return [line for line in result["logs"] if line[3] == code]


def test_toda_diferenca_declarada_tem_teste() -> None:
    """Cada diferença declarada tem um teste test_diferenca_<chave>, e todo test_diferenca_ é de uma delas."""
    testes = {nome for nome in vars(sys.modules[__name__]) if nome.startswith("test_diferenca_")}
    prefixos = {f"test_diferenca_{chave}" for chave in DIFERENCAS_DECLARADAS}
    assert prefixos <= testes
    assert [nome for nome in sorted(testes) if not nome.startswith(tuple(prefixos))] == []


@pytest.mark.parametrize("nome", sorted(CASOS))
def test_cenarios_das_diferencas_iguais_ao_legado(
    nome: str, golden: tuple[dict[str, Any], dict[str, Any], dict[str, Any]]
) -> None:
    """Com os padrões (navegador permitido, mesmo instante), estes cenários são idênticos ao legado."""
    casos, legado, _ = golden
    assert_same(legado[nome], run_new(casos[nome]), casos[nome])


def test_diferenca_somente_leitura(golden: tuple[dict[str, Any], dict[str, Any], dict[str, Any]]) -> None:
    """read_only não existe no legado; no novo acompanha a origem dos dados e não muda nenhum retorno."""
    casos, legado, api = golden
    assert "read_only" not in api["attributes"]
    assert set(legado["csv_depois_autenticada"]["read_only"]) == {None}  # o legado não tem o atributo
    cliente, _ = new_client(casos["autenticada"])
    assert cliente.read_only is False  # antes de qualquer leitura
    novo = run_new(casos["csv_depois_autenticada"])
    assert novo["read_only"] == [True, False, True]  # CSV, leitura autenticada, CSV de novo
    assert comparable(novo) == comparable(legado["csv_depois_autenticada"])
    assert run_new(casos["autenticada"])["read_only"] == [False] * len(USO_COMPLETO)
    assert run_new(casos["csv_que_falha"])["read_only"] == [False, False]  # sem dados não há modo leitura
    # Sem autenticação: os dados do CSV marcam somente leitura, e as escritas falham como no legado.
    sem_auth = run_new(casos["arquivo_ausente_navegador_falha"])
    assert sem_auth["read_only"] == [False] + [True] * (len(USO_COMPLETO) - 1)
    assert results(sem_auth) == results(legado["arquivo_ausente_navegador_falha"])
    mudancas = by_code(novo, "SHEETS-READ-ONLY")
    assert [line[0] for line in mudancas] == ["DEBUG"] * 3
    assert [line[2] for line in mudancas] == [
        "read_only=True, antes=False",
        "read_only=False, antes=True",
        "read_only=True, antes=False",
    ]


def test_diferenca_somente_leitura_acaba_quando_a_leitura_nao_traz_dados(
    golden: tuple[dict[str, Any], dict[str, Any], dict[str, Any]],
) -> None:
    """Depois de ler pelo CSV, uma leitura que não traz nada desliga o read_only; a seguinte liga de novo."""
    casos, legado, _ = golden
    nome = "csv_responde_e_depois_falha"
    assert results(legado[nome]) == ["<DataFrame>", "None", "<DataFrame>"]
    novo = run_new(casos[nome])
    assert novo["read_only"] == [True, False, True]
    assert comparable(novo) == comparable(legado[nome])
    assert [line[2] for line in by_code(novo, "SHEETS-READ-ONLY")] == [
        "read_only=True, antes=False",
        "read_only=False, antes=True",
        "read_only=True, antes=False",
    ]


@pytest.mark.parametrize("nome", ["arquivo_ausente_navegador_falha", "sem_arquivo_navegador_falha"])
def test_diferenca_sem_navegador(
    nome: str, golden: tuple[dict[str, Any], dict[str, Any], dict[str, Any]]
) -> None:
    """allow_interactive=False: a 3ª via não é tentada; o resto é igual ao legado com o navegador falhando."""
    casos, legado, _ = golden
    data, old = casos[nome], legado[nome]
    assert SheetDeps(gspread=None, credentials_cls=None, read_csv=None).allow_interactive is True  # padrão
    novo = run_new(data, allow_interactive=False)
    assert "oauth" in methods(old) and "oauth" not in methods(novo)
    assert novo["calls"] == [call for call in old["calls"] if call[1] != "oauth"]
    assert novo["steps"] == old["steps"]  # authenticate devolve False; client e sheet ficam None
    assert results(novo)[0] == "False" and novo["steps"][0]["client"] == "None"
    assert (novo["grid"], novo["row_count"]) == (old["grid"], old["row_count"])
    assert inherited(novo["logs"]) == sem_navegador(old, data)
    avisos = by_code(novo, "SHEETS-AUTH-INTERACTIVE-OFF")
    assert len(avisos) == methods(old).count("oauth") and {line[0] for line in avisos} == {"WARNING"}
    assert FALHA_AUTH not in messages(novo) and not leaks(novo, data)


def test_diferenca_sem_navegador_nao_muda_as_outras_vias(
    golden: tuple[dict[str, Any], dict[str, Any], dict[str, Any]],
) -> None:
    """Com allow_interactive=False, a conta de serviço e o OAuth com o arquivo seguem idênticos ao legado."""
    casos, legado, _ = golden
    for nome in ("autenticada", "json_invalido_usa_oauth_com_arquivo"):
        assert_same(legado[nome], run_new(casos[nome], allow_interactive=False), casos[nome])
    assert methods(legado["json_invalido_usa_oauth_com_arquivo"])[:2] == [
        "from_service_account_file",
        "oauth",
    ]
    # E com o padrão (True) o navegador é tentado como no legado.
    nome = "arquivo_ausente_navegador_funciona"
    assert methods(legado[nome])[0] == "oauth"
    assert_same(legado[nome], run_new(casos[nome], allow_interactive=True), casos[nome])


def test_diferenca_relogio_injetado(golden: tuple[dict[str, Any], dict[str, Any], dict[str, Any]]) -> None:
    """A data gravada (dd/mm/aaaa) vem do relógio injetado; no mesmo instante, tudo é igual ao legado."""
    casos, legado, _ = golden
    data, old = casos["inclusao"], legado["inclusao"]
    assert old["grid"][-1][3] == TODAY  # o legado usou datetime.now() (fixado pelo golden)
    assert_same(old, run_new(data), data)
    outro = run_new(data, clock=FakeClock(dt.datetime(2031, 12, 1, 23, 59, 59)))
    assert outro["grid"][-1] == [ITEM["local_path"], "AutoLogagem", "", "01/12/2031", "123456789", "", "", ""]
    assert by_code(outro, "SHEETS-APPEND-OK")[0][2].endswith("date='01/12/2031'")
    assert results(outro) == results(old) and methods(outro) == methods(old)
    # A hora é pedida uma vez por inclusão, depois de autenticar (como o datetime.now() do legado).
    relogio = CountingClock(dt.datetime(2026, 1, 2, 3, 4, 5))
    cliente, palco = new_client(scenario(), clock=relogio)
    assert cliente.append_autologagem_rows([]) == (True, 0, "Nenhum item selecionado para inserção.")
    assert relogio.asked == 0
    cliente.sheet = palco.worksheet
    assert cliente.append_autologagem_rows([ITEM, ITEM, ITEM])[:2] == (True, 3)
    assert relogio.asked == 1 and [linha[3] for linha in palco.grid[-3:]] == ["02/01/2026"] * 3
    sem_auth, _ = new_client(scenario(credentials_path=None, fail={"oauth": "sempre"}), clock=relogio)
    assert sem_auth.append_autologagem_rows([ITEM])[0] is False and relogio.asked == 1


def test_diferenca_relogio_injetado_padrao_e_o_do_sistema() -> None:
    """Sem relógio informado, o SheetDeps usa o do sistema e a data gravada é a de hoje."""
    palco = Stage()
    deps = SheetDeps(
        gspread=palco.gspread_namespace(), credentials_cls=palco.credentials_namespace(), read_csv=None
    )
    assert isinstance(deps.clock, SystemClock)
    cliente = SheetClient(SPREADSHEET_ID, "Aba de teste", deps=deps)
    cliente.sheet = palco.worksheet
    antes = dt.datetime.now().strftime("%d/%m/%Y")
    assert cliente.append_autologagem_rows([ITEM])[:2] == (True, 1)
    assert palco.grid[-1][3] in (antes, dt.datetime.now().strftime("%d/%m/%Y"))


def test_diferenca_mascara_no_log(golden: tuple[dict[str, Any], dict[str, Any], dict[str, Any]]) -> None:
    """O legado grava o ID da planilha e o e-mail inteiros; o novo mostra só os 4 primeiros caracteres."""
    casos, legado, _ = golden
    data, old = casos["autenticada"], legado["autenticada"]
    texto_legado = "\n".join(" | ".join(line) for line in old["logs"])
    assert SPREADSHEET_ID in texto_legado and EMAIL in texto_legado
    novo = run_new(data)
    texto_novo = "\n".join(" | ".join(line) for line in novo["logs"])
    assert SPREADSHEET_ID not in texto_novo and EMAIL not in texto_novo
    assert (
        f"spreadsheet_id={SPREADSHEET_ID[:4]}***" in texto_novo
        and f"client_email={EMAIL[:4]}***" in texto_novo
    )
    # A máscara é só no log: o gspread recebe o ID inteiro, e o CSV público é pedido pela URL inteira.
    assert ["client", "open_by_key", repr((SPREADSHEET_ID,)), []] in novo["calls"]
    csv = run_new(casos["csv_que_falha"])
    pedido = [call for call in csv["calls"] if call[1] == "read_csv"][0]
    assert f"/spreadsheets/d/{SPREADSHEET_ID}/gviz/" in pedido[2] and not leaks(csv, casos["csv_que_falha"])
    assert f"/spreadsheets/d/{SPREADSHEET_ID[:4]}***/gviz/" in by_code(csv, "SHEETS-CSV-FAIL")[0][2]
    # Texto de exceção com o ID: mascarado no log, mas devolvido a quem chamou igual ao legado.
    falha = run_new(casos["inclusao_falha_com_id_no_erro"])
    assert results(falha) == results(legado["inclusao_falha_com_id_no_erro"])
    assert SPREADSHEET_ID in results(falha)[0] and not leaks(falha, data)
    assert SPREADSHEET_ID in legado["inclusao_falha_com_id_no_erro"]["logs"][-1][1]
    consulta = run_new(casos["consulta_falha_com_id_no_erro"])
    assert SPREADSHEET_ID in legado["consulta_falha_com_id_no_erro"]["logs"][-1][1]
    assert not leaks(consulta, data) and f"({SPREADSHEET_ID[:4]}***)" in messages(consulta, "WARNING")[0]


def test_diferenca_deps_no_construtor(golden: tuple[dict[str, Any], dict[str, Any], dict[str, Any]]) -> None:
    """Mesmos métodos públicos e assinaturas; o novo só acrescenta deps (por nome) e atributos de apoio."""
    _, _, api = golden
    novo = describe_api(SheetClient)
    assert sorted(novo) == sorted(api["methods"])  # mesmos nomes públicos, nem um a mais nem a menos
    extra = novo["__init__"][-1]
    assert extra == ["deps", "KEYWORD_ONLY", "None"]
    novo["__init__"] = novo["__init__"][:-1]
    assert novo == api["methods"]  # mesmos parâmetros, na mesma ordem, com os mesmos padrões
    assert api["methods"]["update_status"][-1] == ["row_number", "POSITIONAL_OR_KEYWORD", "None"]
    assert api["methods"]["__init__"][1] == ["spreadsheet_id", "POSITIONAL_OR_KEYWORD", NO_DEFAULT]
    cliente, _ = new_client(
        scenario(credentials_path="credenciais.json", spreadsheet_id="ID-FALSO", page_name="Aba")
    )
    herdados = {nome: repr(getattr(cliente, nome)) for nome in api["attributes"]}
    assert herdados == api["attributes"]  # spreadsheet_id, page_name, credentials_path, client e sheet
    assert set(vars(cliente)) - set(api["attributes"]) == {"read_only", "deps", "log", "mask", "columns"}
    assert inspect.signature(SheetClient).parameters["deps"].default is None


def test_diferenca_mascara_no_log_acompanha_o_id_trocado() -> None:
    """spreadsheet_id é atributo público (como no legado): trocado depois, o ID novo também é mascarado."""
    outro = "OUTRO-ID-SINTETICO-9876543210-zyxwvutsrq"
    terceiro = "TERCEIRO-ID-SINTETICO-5555555555-mnopqrst"
    cliente, palco = new_client(scenario(fail={"get_all_values": "sempre"}))
    with capture_logs() as registro:
        cliente.spreadsheet_id = outro  # trocado antes de autenticar
        assert cliente.authenticate() is True
        cliente.spreadsheet_id = terceiro  # trocado com a aba já aberta
        assert cliente.read_data() is None  # a leitura autenticada falha e o CSV público também
    texto = "\n".join(" | ".join(line) for line in registro.lines)
    for segredo in (SPREADSHEET_ID, outro, terceiro):
        assert segredo not in texto
    assert f"spreadsheet_id={outro[:4]}***" in texto and f"args=('{outro[:4]}***')" in texto
    assert f"spreadsheet_id={terceiro[:4]}***" in texto and f"/d/{terceiro[:4]}***/gviz/" in texto
    assert f"({SPREADSHEET_ID[:4]}***)" in texto  # o ID antigo, citado no erro da leitura, segue mascarado
    # Só o log é mascarado: o gspread e a URL do CSV recebem o ID inteiro que estava no atributo.
    assert ["client", "open_by_key", repr((outro,)), []] in palco.calls
    assert f"/spreadsheets/d/{terceiro}/gviz/" in palco.calls[-1][2]
    # Mesmo sem passar pela autenticação do cliente (método trocado na instância), o CSV mascara o ID atual.
    solto, _ = new_client(scenario())
    solto.authenticate = lambda: False
    with capture_logs() as registro:
        solto.spreadsheet_id = outro
        assert solto.read_data() is None
    texto = "\n".join(" | ".join(line) for line in registro.lines)
    assert outro not in texto and f"/d/{outro[:4]}***/gviz/" in texto

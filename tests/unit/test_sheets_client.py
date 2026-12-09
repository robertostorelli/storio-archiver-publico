"""Unidade da planilha: peças internas do SheetClient (dependências, colunas, máscara, chamadas e log)."""

from __future__ import annotations

import datetime as dt
import inspect
import logging
import os
import re
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any, get_type_hints

import pandas as pd
import pytest

from storio_archiver.core.clock import FakeClock, SystemClock
from storio_archiver.logs import codes
from storio_archiver.logs.levels import level_from_name
from storio_archiver.sheets import SheetClient, SheetDeps, calls, columns, csv_fallback, masking
from storio_archiver.sheets.state import ColumnCache, SheetState

SRC = Path(__file__).resolve().parents[2] / "src"
SHEETS_DIR = SRC / "storio_archiver" / "sheets"
SHEET_ID = "ID-SINTETICO-0000000000000000000000000000"
EMAIL = "robo-de-teste@projeto-sintetico.example"
ALFA = "Y:\\PROJETOS\\260101_ALFA"
BETA = "Y:\\PROJETOS\\260102 BETA com espaço"
GRID = [
    ["Caminho", "Status", "Job ID", "Data", "Tamanho"],
    [ALFA, "Processar", "", "", ""],
    [BETA, "Logado", "(Manual) 11267", "", ""],
]
TODOS = ("get_all_values", "row_values", "col_values", "cell", "update_cell", "add_rows", "update")


class FakeSheet:
    """Aba falsa mínima: guarda a grade, grava cada chamada e falha nos métodos pedidos."""

    def __init__(self, grid: list[list[str]], row_count: int = 1000, fail: tuple[str, ...] = ()) -> None:
        """Copia a grade e anota em quais métodos levantar erro (o texto do erro leva o ID da planilha)."""
        self.grid = [list(row) for row in grid]
        self.row_count = row_count
        self.fail = set(fail)
        self.calls: list[tuple[Any, ...]] = []

    def enter(self, name: str, *args: Any, **kwargs: Any) -> None:
        """Grava a chamada e levanta a falha pedida."""
        self.calls.append((name, *args, kwargs) if kwargs else (name, *args))
        if name in self.fail:
            raise RuntimeError(f"falha em {name} ({SHEET_ID})")

    def write(self, row: int, col: int, value: Any) -> None:
        """Grava na grade, criando o que faltar."""
        while len(self.grid) < row:
            self.grid.append([])
        line = self.grid[row - 1]
        line.extend([""] * (col - len(line)))
        line[col - 1] = value

    def get_all_values(self) -> list[list[str]]:
        """Devolve uma cópia da grade."""
        self.enter("get_all_values")
        return [list(row) for row in self.grid]

    def row_values(self, row: int) -> list[str]:
        """Devolve a linha pedida."""
        self.enter("row_values", row)
        return list(self.grid[row - 1]) if 0 < row <= len(self.grid) else []

    def col_values(self, col: int) -> list[str]:
        """Devolve a coluna pedida."""
        self.enter("col_values", col)
        return [row[col - 1] for row in self.grid if len(row) >= col]

    def cell(self, row: int, col: int) -> Any:
        """Devolve a célula pedida (vazia vale None, como no gspread)."""
        self.enter("cell", row, col)
        inside = 0 < row <= len(self.grid) and 0 < col <= len(self.grid[row - 1])
        return SimpleNamespace(value=(self.grid[row - 1][col - 1] or None) if inside else None)

    def update_cell(self, row: int, col: int, value: Any) -> None:
        """Grava uma célula."""
        self.enter("update_cell", row, col, value)
        self.write(row, col, value)

    def add_rows(self, rows: int) -> None:
        """Aumenta o grid."""
        self.enter("add_rows", rows)
        self.row_count += rows

    def update(self, **kwargs: Any) -> None:
        """Grava um bloco a partir de "A<n>"."""
        self.enter("update", **kwargs)
        start = int(kwargs["range_name"][1:])
        for offset, line in enumerate(kwargs["values"]):
            for col, value in enumerate(line, start=1):
                self.write(start + offset, col, value)


class Lines(logging.Handler):
    """Guarda os registros de log da área "sheets"."""

    def __init__(self) -> None:
        """Aceita todos os níveis (até TRACE)."""
        super().__init__(level=1)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        """Anota o registro."""
        self.records.append(record)

    def codes(self) -> list[str]:
        """Devolve o código de cada registro, na ordem."""
        return [getattr(record, "code", "") for record in self.records]

    def by_code(self, code: str) -> list[logging.LogRecord]:
        """Devolve os registros de um código."""
        return [record for record in self.records if getattr(record, "code", "") == code]

    def text(self) -> str:
        """Junta mensagem, detalhe e campos de todos os registros (para procurar vazamentos)."""
        parts = [
            f"{r.getMessage()} | {getattr(r, 'dev', '')} | {getattr(r, 'fields', {})}" for r in self.records
        ]
        return "\n".join(parts)


@pytest.fixture
def log() -> Iterator[Lines]:
    """Captura tudo o que a área "sheets" registrar durante o teste."""
    logger = logging.getLogger("storio.archiver.sheets")
    handler = Lines()
    before = (logger.level, logger.propagate)
    logger.addHandler(handler)
    logger.setLevel(1)
    logger.propagate = False
    yield handler
    logger.removeHandler(handler)
    logger.setLevel(before[0])
    logger.propagate = before[1]


def boom(*args: Any, **kwargs: Any) -> Any:
    """Faz o papel de uma chamada externa que falha (o texto leva o ID e uma senha de awsock)."""
    raise RuntimeError(f"recusado para {SHEET_ID} via awsock://operador:senha-sintetica@203.0.113.9:8000")


def make_client(
    sheet: FakeSheet | None = None, credentials_path: str | None = "cred.json", **fields: Any
) -> SheetClient:
    """Cria um SheetClient com tudo falso; `fields` troca campos do SheetDeps."""
    api = SimpleNamespace(open_by_key=lambda key: SimpleNamespace(worksheet=lambda name: sheet))
    creds = SimpleNamespace(service_account_email=EMAIL)
    deps: dict[str, Any] = {
        "gspread": SimpleNamespace(authorize=lambda creds: api, oauth=lambda **kwargs: api),
        "credentials_cls": SimpleNamespace(from_service_account_file=lambda path, scopes: creds),
        "read_csv": lambda url: pd.DataFrame({"Caminho": [ALFA], "Status": ["Processar"]}),
        "env": {},
        "clock": FakeClock(dt.datetime(2026, 3, 9, 14, 30, 5)),
        "exists": lambda path: True,
    }
    deps.update(fields)
    return SheetClient(SHEET_ID, "Aba de teste", credentials_path, deps=SheetDeps(**deps))


# ------------------------------------------------------------------ construção e dependências


def test_construtor_nao_abre_nada() -> None:
    """Criar o cliente não autentica nem chama nada: cliente e aba começam None, como no legado."""
    recusa = SimpleNamespace(authorize=boom, oauth=boom)
    cliente = make_client(
        gspread=recusa, credentials_cls=SimpleNamespace(from_service_account_file=boom), read_csv=boom
    )
    assert (cliente.spreadsheet_id, cliente.page_name, cliente.credentials_path) == (
        SHEET_ID,
        "Aba de teste",
        "cred.json",
    )
    assert cliente.client is None and cliente.sheet is None and cliente.read_only is False
    assert cliente.columns == ColumnCache(status=None, job_id=None)


def test_dependencias_padrao_sao_as_reais() -> None:
    """Sem deps, o cliente usa gspread, a Credentials do Google, pandas.read_csv, os.environ e o relógio."""
    import gspread
    from google.oauth2.service_account import Credentials

    deps = SheetClient(SHEET_ID, "Aba").deps
    assert deps.gspread is gspread and deps.credentials_cls is Credentials
    assert deps.read_csv is pd.read_csv and deps.env is os.environ and deps.exists is os.path.exists
    assert isinstance(deps.clock, SystemClock) and deps.allow_interactive is True


def test_importar_o_pacote_nao_carrega_gspread_nem_google() -> None:
    """gspread e as bibliotecas do Google só são importados quando alguém pede as dependências padrão."""
    code = (
        "import sys\nimport storio_archiver.sheets\n"
        "pesados = {'gspread', 'google.auth', 'google.oauth2', 'google_auth_oauthlib', 'requests'}\n"
        "print(sorted(pesados & set(sys.modules)))"
    )
    env = {**os.environ, "PYTHONPATH": str(SRC), "PYTHONIOENCODING": "utf-8"}
    done = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True)
    assert done.stdout.strip() == "[]"


def test_cliente_cumpre_o_contrato_de_estado() -> None:
    """O SheetClient tem todos os atributos e métodos que auth, reader, writer e autolog esperam."""
    cliente = make_client()
    for nome in get_type_hints(SheetState):
        assert hasattr(cliente, nome), nome
    assert callable(cliente.authenticate) and callable(cliente.find_next_available_row)


def test_credencial_do_ambiente_e_consultada_a_cada_autenticacao() -> None:
    """Sem caminho no construtor, o ambiente é lido na hora (como o os.getenv do legado), não na criação."""
    vistos: list[str] = []
    env: dict[str, str] = {}
    cliente = make_client(
        FakeSheet(GRID), credentials_path=None, env=env, exists=lambda p: vistos.append(p) or True
    )
    assert cliente.authenticate() is True and vistos == []  # sem arquivo: nem pergunta se existe
    env["GOOGLE_APPLICATION_CREDENTIALS"] = "do-ambiente.json"
    assert cliente.authenticate() is True and vistos == ["do-ambiente.json"]
    com_parametro = make_client(
        FakeSheet(GRID), credentials_path="do-parametro.json", env=env, exists=vistos.append
    )
    com_parametro.authenticate()
    assert vistos[-1] == "do-parametro.json"  # o parâmetro vence o ambiente


def test_gspread_real_tem_os_metodos_e_parametros_usados() -> None:
    """O gspread instalado aceita exatamente as chamadas que o legado (e o app novo) fazem."""
    import gspread
    from google.oauth2.service_account import Credentials

    assert {"scopes", "credentials_filename"} <= set(inspect.signature(gspread.oauth).parameters)
    inspect.signature(gspread.authorize).bind(object())
    inspect.signature(Credentials.from_service_account_file).bind("arquivo.json", scopes=[])
    inspect.signature(gspread.Client.open_by_key).bind(None, SHEET_ID)
    inspect.signature(gspread.Spreadsheet.worksheet).bind(None, "Aba")
    aba = gspread.Worksheet
    assert isinstance(inspect.getattr_static(aba, "row_count"), property)
    inspect.signature(aba.get_all_values).bind(None)
    inspect.signature(aba.row_values).bind(None, 1)
    inspect.signature(aba.col_values).bind(None, 1)
    inspect.signature(aba.cell).bind(None, 2, 2)
    inspect.signature(aba.update_cell).bind(None, 2, 2, "Processando")
    inspect.signature(aba.add_rows).bind(None, 3)
    inspect.signature(aba.update).bind(
        None, values=[[""]], range_name="A2", value_input_option="USER_ENTERED"
    )


# ------------------------------------------------------------------ colunas, linha e URL


def test_coluna_vem_do_cabecalho_e_fica_guardada(log: Lines) -> None:
    """A linha 1 é lida uma vez por coluna e por cliente; depois vale o índice guardado."""
    aba = FakeSheet([["Job ID", "Caminho", "x", "Status"], ["", ALFA, "", "Processar"]])
    cliente = make_client(aba)
    cliente.sheet = aba
    assert columns.status_column(cliente) == 4 and columns.status_column(cliente) == 4
    assert columns.job_id_column(cliente) == 1 and columns.job_id_column(cliente) == 1
    assert aba.calls == [("row_values", 1), ("row_values", 1)]
    assert cliente.columns == ColumnCache(status=4, job_id=1)
    resolvidas = log.by_code("SHEETS-COLUMN-RESOLVED")
    assert [(r.fields["header"], r.fields["col_idx"], r.fields["source"]) for r in resolvidas] == [
        ("Status", 4, "cabeçalho"),
        ("Job ID", 1, "cabeçalho"),
    ]
    assert {r.levelno for r in resolvidas} == {logging.DEBUG}


def test_coluna_ausente_ou_com_falha_usa_a_reserva_b_e_c(log: Lines) -> None:
    """Sem o cabeçalho exato (ou com erro ao ler a linha 1), Status vale B (2) e Job ID vale C (3)."""
    sem_nomes = FakeSheet([["caminho", "status ", "JOB ID"], [ALFA, "Processar", ""]])
    cliente = make_client(sem_nomes)
    cliente.sheet = sem_nomes
    assert (columns.status_column(cliente), columns.job_id_column(cliente)) == (2, 3)
    com_falha = FakeSheet(GRID, fail=("row_values",))
    outro = make_client(com_falha)
    outro.sheet = com_falha
    assert (columns.status_column(outro), columns.job_id_column(outro)) == (2, 3)
    assert (columns.status_column(outro), len(com_falha.calls)) == (2, 2)  # a falha fixa a reserva
    origens = [record.fields["source"] for record in log.by_code("SHEETS-COLUMN-RESOLVED")]
    assert origens == [
        columns.SOURCE_ABSENT,
        columns.SOURCE_ABSENT,
        columns.SOURCE_ERROR,
        columns.SOURCE_ERROR,
    ]
    assert SHEET_ID not in log.text()
    assert (columns.STATUS_HEADER, columns.STATUS_FALLBACK) == ("Status", 2)
    assert (columns.JOB_ID_HEADER, columns.JOB_ID_FALLBACK) == ("Job ID", 3)


def test_linha_da_planilha_e_o_indice_do_dataframe_mais_2() -> None:
    """Nada é filtrado: linhas vazias ficam, o índice é 0..n-1 e índice + 2 é a linha real da planilha."""
    grade = [GRID[0], GRID[1], ["", "", "", "", ""], GRID[2], ["   ", "", "", "", ""]]
    aba = FakeSheet(grade)
    cliente = make_client(aba)
    df = cliente.read_data()
    assert df is not None and list(df.index) == [0, 1, 2, 3] and list(df.columns) == GRID[0]
    assert df.shape == (4, 5) and all(isinstance(valor, str) for valor in df.to_numpy().ravel())
    for indice, linha in df.iterrows():
        assert list(linha) == grade[indice + 1]
        assert cliente.get_status_of_row(indice + 2) == grade[indice + 1][1].strip()
    assert cliente.update_status(BETA, "Processando", 3 + 2) is True
    assert aba.grid[4][:2] == ["   ", "Processando"] and aba.grid[3][1] == "Logado"


def test_url_do_csv_publico_codifica_so_os_espacos() -> None:
    """A URL é a do gviz e só os espaços do nome da aba viram %20 (acentos e símbolos ficam como estão)."""
    base = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/gviz/tq?tqx=out:csv&sheet="
    assert csv_fallback.public_csv_url(SHEET_ID, "CLIENTE EXEMPLO") == base + "CLIENTE%20EXEMPLO"
    assert (
        csv_fallback.public_csv_url(SHEET_ID, "Aba  ção & 100%/2026") == base + "Aba%20%20ção%20&%20100%/2026"
    )
    assert (
        csv_fallback.public_csv_url("", "")
        == "https://docs.google.com/spreadsheets/d//gviz/tq?tqx=out:csv&sheet="
    )


def test_validate_data_nao_toca_na_planilha() -> None:
    """A validação só olha o DataFrame: não autentica nem chama a aba."""
    cliente = make_client(gspread=SimpleNamespace(authorize=boom, oauth=boom))
    assert cliente.validate_data(pd.DataFrame([["a", "b"]], columns=["x", "y"])) is True
    assert cliente.validate_data(pd.DataFrame([["a"]], columns=["x"])) is False
    assert cliente.validate_data(pd.DataFrame(columns=["x", "y"])) is False
    assert cliente.validate_data(None) is False  # type: ignore[arg-type]
    assert cliente.client is None and cliente.sheet is None


# ------------------------------------------------------------------ máscara e chamadas instrumentadas


def test_mascara_do_id_e_do_email() -> None:
    """ID e e-mail ficam com os 4 primeiros caracteres; texto curto vira só "***"; o que não é e-mail fica."""
    mascara = masking.SheetMasker(SHEET_ID)
    assert mascara.text(f"spreadsheet_id={SHEET_ID}, page=Aba") == "spreadsheet_id=ID-S***, page=Aba"
    assert mascara.add_email(EMAIL) is True
    assert mascara.text(f"client_email={EMAIL}") == "client_email=robo***"
    assert (
        mascara.add_email("N/A") is False
        and mascara.add_email("None") is False
        and mascara.add_email(None) is False
    )
    assert mascara.text("creds_file=None, client_email=N/A") == "creds_file=None, client_email=N/A"
    assert masking.SheetMasker("ID-CURTO").text("id=ID-CURTO") == "id=***"
    assert masking.SheetMasker("abc").text("id=abc") == "id=abc"  # menos de 4 caracteres: não mascara
    assert masking.SheetMasker("").text("nada a esconder") == "nada a esconder"
    assert masking.SheetMasker(None).text(12) == "12"


def test_mascara_acompanha_o_id_em_uso() -> None:
    """track_id acrescenta o ID atual sem esquecer o anterior; None, vazio e ID curto não mudam nada."""
    mascara = masking.SheetMasker(SHEET_ID)
    outro = "OUTRO-ID-SINTETICO-0123456789"
    assert mascara.text(f"id={outro}") == f"id={outro}"  # ainda não é conhecido
    mascara.track_id(outro)
    mascara.track_id(outro)  # repetir não muda nada
    assert mascara.text(f"novo={outro}, antigo={SHEET_ID}") == "novo=OUTR***, antigo=ID-S***"
    for vazio in (None, "", "abc"):
        mascara.track_id(vazio)
    assert mascara.text("None e abc continuam visíveis") == "None e abc continuam visíveis"
    mascara.track_id(987654321012)  # ID que não é texto
    assert mascara.text("id=987654321012") == "id=9876***"


def test_mascara_esconde_senha_de_awsock_e_chave_privada() -> None:
    """A máscara da planilha não depende do filtro geral: senha em URL awsock e chave privada somem."""
    mascara = masking.SheetMasker(SHEET_ID)
    texto = mascara.text("erro em awsock://operador:senha-sintetica@203.0.113.9:8000 ao abrir")
    assert "senha-sintetica" not in texto and "awsock://operador:***@203.0.113.9:8000" in texto
    marca = "PRIV" + "ATE KEY"  # em pedaços: o fiscal de segredos procura o texto inteiro nos arquivos
    chave = f"-----BEGIN {marca}-----\nconteudo-sintetico\n-----END {marca}-----"
    assert "conteudo-sintetico" not in mascara.text(f"json={chave}")


def test_chamada_instrumentada_devolve_o_mesmo_e_registra(log: Lines) -> None:
    """api_call repassa argumentos e retorno sem mexer, e registra método, duração e resultado em DEBUG."""
    cliente = make_client()
    recebido: list[Any] = []
    retorno = calls.api_call(
        cliente, "update_cell", lambda *a, **k: recebido.append((a, k)) or {"ok": 1}, 3, 2, "Erro", x=1
    )
    assert retorno == {"ok": 1} and recebido == [((3, 2, "Erro"), {"x": 1})]
    registro = log.by_code("SHEETS-API-OK")[0]
    assert registro.levelno == logging.DEBUG and registro.getMessage() == "Chamada à planilha: update_cell"
    assert registro.fields["method"] == "update_cell" and registro.fields["duration_ms"] >= 0
    assert registro.dev.startswith("args=(3, 2, 'Erro', x=1), duration_ms=") and registro.dev.endswith(
        "result=<dict>"
    )


def test_chamada_instrumentada_repassa_a_mesma_excecao_e_mascara(log: Lines) -> None:
    """Na falha, a exceção original segue adiante (quem chamou decide) e o log sai sem ID nem senha."""
    cliente = make_client()
    with pytest.raises(RuntimeError) as erro:
        calls.api_call(cliente, "open_by_key", boom, SHEET_ID)
    assert SHEET_ID in str(erro.value)  # a exceção não é alterada
    registro = log.by_code("SHEETS-API-FAIL")[0]
    assert registro.levelno == logging.DEBUG and registro.fields["method"] == "open_by_key"
    assert registro.fields["error"].startswith("RuntimeError: recusado para ID-S***")
    assert SHEET_ID not in log.text() and "senha-sintetica" not in log.text()


def test_resumo_de_valores_para_o_log() -> None:
    """Texto e número aparecem; lista vira o tamanho; objeto vira o tipo; nada disso levanta erro."""
    assert calls.describe(None) == "None" and calls.describe(True) == "True" and calls.describe(2.5) == "2.5"
    assert calls.describe("Y:\\A") == "'Y:\\\\A'"
    assert calls.describe("x" * 300) == repr("x" * calls.MAX_TEXT + "…")
    assert calls.describe(["a", "b"]) == "['a', 'b']" and calls.describe([["a"], ["b"]]) == "lista[2]"
    assert calls.describe(["a", "b", "c", "d"]) == "lista[4]" and calls.describe(()) == "[]"
    assert calls.describe(object()) == "<object>"
    assert calls.describe_args((3, "A2"), {"values": [[1]], "range_name": "A2"}) == (
        "args=(3, 'A2', values=lista[1], range_name='A2')"
    )

    class SemTexto:
        """Objeto cujo str() falha."""

        def __str__(self) -> str:
            """Levanta sempre."""
            raise ValueError("sem texto")

    assert calls.safe_str(SemTexto()) == "<SemTexto: texto indisponível>" and calls.safe_str(7) == "7"


# ------------------------------------------------------------------ log verboso e catálogo de códigos


def tour() -> None:
    """Passa por todos os caminhos da planilha (sucesso e falha) para exercitar cada código de log."""
    cliente = make_client(FakeSheet(GRID))
    df = cliente.read_data()
    um_campo = pd.DataFrame([["a"]], columns=["x"])
    assert [cliente.validate_data(d) for d in (df, None, um_campo)] == [True, False, False]  # type: ignore[arg-type]
    assert [cliente.update_status(BETA, "Erro"), cliente.update_status("Y:\\NADA", "Erro")] == [True, False]
    assert cliente.get_status_of_row(2) == "Processar" and cliente.update_job_id("7", 2) is True
    assert cliente.append_autologagem_rows([{"local_path": "Y:\\N", "size_bytes": 5}])[1] == 1
    buraco = make_client(FakeSheet([GRID[0], GRID[1], ["", "", "", "", ""]], row_count=2))
    assert (
        buraco.find_next_available_row() == 3 and buraco.append_autologagem_rows([{"local_path": "Y:\\M"}])[0]
    )
    quebrada = FakeSheet(GRID, fail=TODOS)
    ruim = make_client(quebrada)
    assert ruim.read_data() is not None and ruim.read_only is True
    assert [ruim.update_status(ALFA, "Erro", 2), ruim.get_status_of_row(2), ruim.update_job_id("1", 2)] == [
        False,
        None,
        False,
    ]
    assert (
        ruim.find_next_available_row() == 2
        and ruim.append_autologagem_rows([{"local_path": "Y:\\K"}])[0] is False
    )
    vazia = make_client(FakeSheet([]), read_csv=boom)
    assert vazia.read_data() is None and vazia.find_next_available_row() == 2
    sem_auth = make_client(gspread=SimpleNamespace(authorize=boom, oauth=boom), exists=lambda path: False)
    assert [
        sem_auth.authenticate(),
        sem_auth.update_status(ALFA, "Erro", 2),
        sem_auth.update_job_id("1", 2),
    ] == [False] * 3
    assert sem_auth.append_autologagem_rows([{"local_path": "Y:\\J"}])[0] is False
    assert make_client(FakeSheet(GRID), credentials_path=None).authenticate() is True
    conta_ruim = SimpleNamespace(from_service_account_file=boom)
    assert make_client(FakeSheet(GRID), credentials_cls=conta_ruim).authenticate() is True
    assert make_client(credentials_path=None, allow_interactive=False).authenticate() is False


def test_codigos_do_codigo_fonte_estao_no_catalogo_e_vice_versa() -> None:
    """Todo código SHEETS-* usado em sheets/ está no catálogo, e o catálogo não tem SHEETS-* sem uso."""
    usados: set[str] = set()
    for arquivo in sorted(SHEETS_DIR.glob("*.py")):
        usados |= set(re.findall(r'"(SHEETS-[A-Z0-9-]+)"', arquivo.read_text(encoding="utf-8")))
    catalogados = {code for code in codes.CODES if code.startswith("SHEETS-")}
    assert usados == catalogados
    assert sorted(catalogados) == [
        code for code in codes.CODES if code.startswith("SHEETS-")
    ]  # ordem alfabética


def test_todo_codigo_e_emitido_no_nivel_do_catalogo(log: Lines) -> None:
    """O passeio completo emite TODOS os códigos SHEETS-*, cada um no nível que o catálogo declara."""
    tour()
    assert set(log.codes()) == {code for code in codes.CODES if code.startswith("SHEETS-")}
    for registro in log.records:
        assert registro.levelno == level_from_name(codes.level_of(registro.code)), registro.code
    assert SHEET_ID not in log.text() and EMAIL not in log.text() and "senha-sintetica" not in log.text()


def test_log_verboso_de_um_ciclo(log: Lines) -> None:
    """Cada etapa tem início, fim e duração; cada chamada externa tem método, duração e resultado."""
    aba = FakeSheet(GRID)
    cliente = make_client(aba)
    cliente.read_data()
    cliente.update_status(ALFA, "Processando", 2)
    cliente.update_job_id("11267", 2)
    etapas = [(r.getMessage(), r.fields["phase"]) for r in log.by_code("SHEETS-STEP")]
    assert etapas == [
        ("Leitura da planilha (início)", "start"),
        ("Autenticação na planilha (início)", "start"),
        ("Autenticação na planilha (fim)", "end"),
        ("Leitura da planilha (fim)", "end"),
        ("Gravação de status na planilha (início)", "start"),
        ("Gravação de status na planilha (fim)", "end"),
        ("Gravação de Job ID na planilha (início)", "start"),
        ("Gravação de Job ID na planilha (fim)", "end"),
    ]
    assert all(r.fields["duration_ms"] >= 0 for r in log.by_code("SHEETS-STEP") if r.fields["phase"] == "end")
    assert [r.fields["row"] for r in log.by_code("SHEETS-STEP")[4:]] == [2, 2, 2, 2]
    chamadas = [r.fields["method"] for r in log.by_code("SHEETS-API-OK")]
    assert chamadas[:4] == [
        "Credentials.from_service_account_file",
        "gspread.authorize",
        "open_by_key",
        "worksheet",
    ]
    assert chamadas[4:] == [call[0] for call in aba.calls]  # uma linha de log por chamada à aba, na ordem
    assert [r.fields["route"] for r in log.by_code("SHEETS-AUTH-ROUTE")] == ["conta de serviço"]
    lidas = log.by_code("SHEETS-READ-ROWS")[0]
    assert (lidas.fields["rows"], lidas.fields["columns"], lidas.fields["source"]) == (2, 5, "api")
    resultados = [(r.fields["method"], r.fields["ok"]) for r in log.by_code("SHEETS-STEP-RESULT")]
    assert resultados == [
        ("authenticate", True),
        ("read_data", True),
        ("update_status", True),
        ("update_job_id", True),
    ]
    gravacao = [r for r in log.by_code("SHEETS-API-OK") if r.fields["method"] == "update_cell"]
    assert [r.dev.split(", duration_ms=")[0] for r in gravacao] == [
        "args=(2, 2, 'Processando')",
        "args=(2, 3, '11267')",
    ]


def test_via_de_autenticacao_registrada(log: Lines) -> None:
    """O log diz qual das 3 vias funcionou; com o navegador desligado, avisa e não tenta."""
    make_client(FakeSheet(GRID)).authenticate()
    make_client(
        FakeSheet(GRID), credentials_cls=SimpleNamespace(from_service_account_file=boom)
    ).authenticate()
    make_client(FakeSheet(GRID), credentials_path=None).authenticate()
    assert [r.fields["route"] for r in log.by_code("SHEETS-AUTH-ROUTE")] == [
        "conta de serviço",
        "OAuth com o arquivo informado",
        "OAuth pelo navegador",
    ]
    desligado = make_client(
        credentials_path=None, allow_interactive=False, gspread=SimpleNamespace(oauth=boom)
    )
    assert desligado.authenticate() is False and desligado.client is None and desligado.sheet is None
    aviso = log.by_code("SHEETS-AUTH-INTERACTIVE-OFF")[0]
    assert aviso.levelno == logging.WARNING
    assert (
        aviso.getMessage()
        == "Autenticação pelo navegador desativada neste modo: a planilha não foi autenticada."
    )
    assert aviso.dev == "motivo=nenhum arquivo de credenciais, creds_file=None"
    assert log.by_code("SHEETS-AUTH-FAIL") == []

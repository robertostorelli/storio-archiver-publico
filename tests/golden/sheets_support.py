"""Apoio do golden da planilha: gspread, credenciais e read_csv falsos, iguais para o legado e o app novo.

Este arquivo só usa a biblioteca padrão ao ser importado, porque ele é carregado de duas formas:

- pelo pytest, como `golden.sheets_support` (lado do app novo: `run_new`);
- dentro do subprocesso isolado do harness, pelo caminho do arquivo (lado do legado: `legacy_batch`).

O "palco" (`Stage`) guarda a planilha falsa (uma grade de listas), grava cada chamada recebida (alvo,
método, argumentos posicionais e nomeados, na ordem) e segue o roteiro do cenário (falhas e retornos
trocados por número de chamada). Um cenário é um dicionário que passa por JSON; veja `scenario()`.
"""

from __future__ import annotations

import base64
import copy
import datetime as dt
import io
import json
import logging
import os
import pickle
import re
import sys
import types
import urllib.parse
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

SUPPORT_FILE = Path(__file__).resolve()
SPREADSHEET_ID = "ID-FALSO-PLANILHA-0123456789-abcdefghij"
PAGE = "Aba de teste"
EMAIL = "robo-sintetico@projeto-falso.example"
FIXED_NOW = (2026, 3, 9, 14, 30, 5)
TODAY = "09/03/2026"
ENV_CREDENTIALS = "GOOGLE_APPLICATION_CREDENTIALS"
EXISTING = "@existe"  # arquivo de credenciais que existe no disco (o conteúdo não importa: a classe é falsa)
MISSING = "@ausente"  # caminho de credenciais que não existe
LAST_DF = "@df"  # argumento de passo: o último DataFrame devolvido por read_data
GRID_STEP = "@grid"  # passo: troca a grade da planilha falsa no meio do cenário
STUB_STEP = "@stub"  # passo: troca um método DA INSTÂNCIA do leitor por um dublê que devolve o valor dado
ALWAYS = "sempre"
SHEET_LOGGER = "storio.archiver.sheets"
LEVELS = {5: "TRACE", 10: "DEBUG", 20: "INFO", 25: "SUCCESS", 30: "WARNING", 40: "ERROR", 50: "CRITICAL"}
INHERITED_LEVELS = ("INFO", "SUCCESS", "WARNING", "ERROR")
HEADER = ["Caminho", "Status", "Job ID", "Data", "Tamanho", "Logagem", "Conferência", "Arquivamento"]
HTTP = "http"  # chave de "fail"/"returns" no modo HTTP: número da requisição (falha 500 ou código trocado)
OTHER_TITLE = "Outra aba"  # título da única aba do servidor falso quando o cenário diz que a aba não existe

LEGACY_SNIPPET = """\
import importlib.util as _util
_spec = _util.spec_from_file_location("sheets_support", {support!r})
_support = _util.module_from_spec(_spec)
_sys.modules["sheets_support"] = _support
_spec.loader.exec_module(_support)
golden_emit(_support.{call})
"""
NO_DEFAULT = "<sem padrão>"


class ScriptedFailure(Exception):
    """Falha pedida pelo roteiro do cenário (o texto sempre leva o ID da planilha, para testar a máscara)."""


class FakeCell:
    """Célula devolvida por worksheet.cell: só tem o valor."""

    def __init__(self, value: Any) -> None:
        """Guarda o valor da célula (None quando ela está vazia, como no gspread)."""
        self.value = value


class FakeCredentials:
    """Credencial de conta de serviço falsa; o e-mail é opcional."""

    def __init__(self, email: str | None) -> None:
        """Cria a credencial; sem e-mail, o atributo service_account_email não existe."""
        if email is not None:
            self.service_account_email = email

    def __repr__(self) -> str:
        """Texto estável, para a credencial aparecer igual nas chamadas gravadas."""
        return "<credencial falsa>"


class FakeBook:
    """Planilha aberta por open_by_key: só sabe devolver a aba."""

    def __init__(self, stage: Stage) -> None:
        """Liga a planilha falsa ao palco."""
        self._stage = stage

    def __repr__(self) -> str:
        """Texto estável da planilha falsa."""
        return "<planilha falsa>"

    def worksheet(self, *args: Any, **kwargs: Any) -> Any:
        """Devolve a aba falsa; levanta o nome da aba quando o cenário diz que ela não existe."""
        stage = self._stage
        done, value = stage.enter("book", "worksheet", args, kwargs)
        if done:
            return value
        if stage.scenario["worksheet_missing"]:
            raise ScriptedFailure(str(args[0]))
        return stage.worksheet


class FakeGspreadClient:
    """Cliente devolvido por gspread.authorize e gspread.oauth."""

    def __init__(self, stage: Stage, route: str) -> None:
        """Guarda o palco e por qual via o cliente nasceu."""
        self._stage = stage
        self.route = route

    def __repr__(self) -> str:
        """Texto estável do cliente falso."""
        return f"<cliente falso via {self.route}>"

    def open_by_key(self, *args: Any, **kwargs: Any) -> Any:
        """Abre a planilha falsa pelo ID."""
        done, value = self._stage.enter("client", "open_by_key", args, kwargs)
        return value if done else FakeBook(self._stage)


class FakeWorksheet:
    """Aba falsa sobre uma grade de listas; cada método grava a chamada antes de responder."""

    def __init__(self, stage: Stage) -> None:
        """Liga a aba ao palco (a grade e o tamanho do grid ficam no palco)."""
        self._stage = stage

    def __repr__(self) -> str:
        """Texto estável da aba falsa."""
        return "<aba falsa>"

    def __getattr__(self, name: str) -> Any:
        """Grava e recusa qualquer método que o legado não usa (o golden falha se alguém usar)."""
        self._stage.calls.append(["worksheet", name, "<atributo desconhecido>", "[]"])
        raise AttributeError(name)

    @property
    def row_count(self) -> Any:
        """Devolve o número de linhas do grid (cada leitura é gravada)."""
        done, value = self._stage.enter("worksheet", "row_count", (), {})
        return value if done else self._stage.rows_in_grid

    def get_all_values(self, *args: Any, **kwargs: Any) -> Any:
        """Devolve uma cópia da grade inteira."""
        done, value = self._stage.enter("worksheet", "get_all_values", args, kwargs)
        return value if done else copy.deepcopy(self._stage.grid)

    def row_values(self, *args: Any, **kwargs: Any) -> Any:
        """Devolve uma cópia da linha pedida (lista vazia se ela não existe)."""
        done, value = self._stage.enter("worksheet", "row_values", args, kwargs)
        if done:
            return value
        grid = self._stage.grid
        return list(grid[args[0] - 1]) if 0 < args[0] <= len(grid) else []

    def col_values(self, *args: Any, **kwargs: Any) -> Any:
        """Devolve a coluna pedida, sem as células vazias do fim."""
        done, value = self._stage.enter("worksheet", "col_values", args, kwargs)
        if done:
            return value
        column = [row[args[0] - 1] if len(row) >= args[0] else "" for row in self._stage.grid]
        while column and column[-1] == "":
            column.pop()
        return column

    def cell(self, *args: Any, **kwargs: Any) -> Any:
        """Devolve a célula pedida; vazia ou fora da grade vale None."""
        done, value = self._stage.enter("worksheet", "cell", args, kwargs)
        if done:
            return FakeCell(value)
        grid, (row, col) = self._stage.grid, args
        inside = 0 < row <= len(grid) and 0 < col <= len(grid[row - 1])
        return FakeCell((grid[row - 1][col - 1] or None) if inside else None)

    def update_cell(self, *args: Any, **kwargs: Any) -> Any:
        """Grava um valor na grade."""
        done, value = self._stage.enter("worksheet", "update_cell", args, kwargs)
        if done:
            return value
        row, col, content = args
        self._stage.write(row, col, content)
        return {"updatedCells": 1}

    def update(self, *args: Any, **kwargs: Any) -> Any:
        """Grava um bloco de linhas a partir da célula "A<n>" de range_name."""
        done, value = self._stage.enter("worksheet", "update", args, kwargs)
        if done:
            return value
        start = int(str(kwargs["range_name"]).lstrip("A"))
        for offset, line in enumerate(kwargs["values"]):
            for col, content in enumerate(line, start=1):
                self._stage.write(start + offset, col, content)
        return {"updatedRows": len(kwargs["values"])}

    def add_rows(self, *args: Any, **kwargs: Any) -> Any:
        """Aumenta o grid."""
        done, value = self._stage.enter("worksheet", "add_rows", args, kwargs)
        if not done:
            self._stage.rows_in_grid += args[0]
        return value if done else None


class InstanceStub:
    """Dublê posto no lugar de um método da instância do leitor: grava a chamada e devolve o valor fixo.

    Serve para provar que os métodos se chamam pela instância (`self.authenticate()`,
    `self.find_next_available_row()`), como no legado: quem troca o método na instância é obedecido.
    """

    def __init__(self, stage: Stage, method: str, value: Any) -> None:
        """Guarda o palco, o nome do método trocado e o valor a devolver."""
        self._stage = stage
        self._method = method
        self._value = value

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        """Grava a chamada na mesma lista das chamadas ao gspread e devolve o valor fixo."""
        named = [[name, repr(value)] for name, value in kwargs.items()]
        self._stage.calls.append(["leitor", self._method, repr(tuple(args)), named])
        return self._value


class Stage:
    """Palco do cenário: planilha falsa, roteiro de falhas e a lista de chamadas recebidas."""

    def __init__(self) -> None:
        """Começa sem cenário; `load` prepara tudo."""
        self.real_read_csv: Any = None
        self.worksheet = FakeWorksheet(self)
        self.load(scenario())

    def load(self, data: dict[str, Any]) -> None:
        """Carrega um cenário e zera as chamadas gravadas."""
        self.scenario = data
        self.grid: list[Any] = copy.deepcopy(data["grid"])
        self.rows_in_grid: int = data["row_count"]
        self.calls: list[list[Any]] = []
        self.counts: dict[str, int] = {}

    def enter(
        self, target: str, method: str, args: tuple[Any, ...], kwargs: dict[str, Any]
    ) -> tuple[bool, Any]:
        """Grava a chamada, aplica a falha roteirizada e devolve (True, valor) se o cenário troca o valor."""
        number = self.counts.get(method, 0) + 1
        self.counts[method] = number
        named = [[name, repr(value)] for name, value in kwargs.items()]
        self.calls.append([target, method, repr(tuple(args)), named])
        planned = self.scenario["fail"].get(method, [])
        if planned == ALWAYS or number in planned:
            raise ScriptedFailure(
                f"falha roteirizada em {method} #{number} ({self.scenario['spreadsheet_id']})"
            )
        swapped = self.scenario["returns"].get(method, {})
        return (True, swapped[str(number)]) if str(number) in swapped else (False, None)

    def write(self, row: int, col: int, content: Any) -> None:
        """Grava na grade, criando linhas e colunas que faltarem."""
        while len(self.grid) < row:
            self.grid.append([])
        line = self.grid[row - 1]
        line.extend([""] * (col - len(line)))
        line[col - 1] = content

    def oauth(self, *args: Any, **kwargs: Any) -> Any:
        """Faz o papel de gspread.oauth."""
        done, value = self.enter("gspread", "oauth", args, kwargs)
        return value if done else FakeGspreadClient(self, "oauth")

    def authorize(self, *args: Any, **kwargs: Any) -> Any:
        """Faz o papel de gspread.authorize."""
        done, value = self.enter("gspread", "authorize", args, kwargs)
        return value if done else FakeGspreadClient(self, "authorize")

    def from_service_account_file(self, *args: Any, **kwargs: Any) -> Any:
        """Faz o papel de Credentials.from_service_account_file."""
        done, value = self.enter("Credentials", "from_service_account_file", args, kwargs)
        return value if done else FakeCredentials(self.scenario["email"])

    def read_csv(self, *args: Any, **kwargs: Any) -> Any:
        """Faz o papel de pandas.read_csv: lê o CSV do cenário da memória (None = documento inacessível)."""
        done, value = self.enter("pandas", "read_csv", args, kwargs)
        if done:
            return value
        if self.scenario["csv"] is None:
            raise ScriptedFailure(f"HTTP Error 400: Bad Request ({args[0]})")
        return self.real_read_csv(io.StringIO(self.scenario["csv"]))

    def gspread_namespace(self) -> Any:
        """Devolve o objeto que faz o papel do módulo gspread."""
        return types.SimpleNamespace(oauth=self.oauth, authorize=self.authorize)

    def credentials_namespace(self) -> Any:
        """Devolve o objeto que faz o papel da classe Credentials."""
        return types.SimpleNamespace(from_service_account_file=self.from_service_account_file)


def scenario(steps: list[list[Any]] | None = None, **changes: Any) -> dict[str, Any]:
    """Monta um cenário: planilha normal autenticada pela conta de serviço, mais as trocas pedidas."""
    base: dict[str, Any] = {
        "spreadsheet_id": SPREADSHEET_ID,
        "page_name": PAGE,
        "credentials_path": EXISTING,
        "env_credentials": None,
        "email": EMAIL,
        "grid": normal_grid(),
        "row_count": 1000,
        "worksheet_missing": False,
        "fail": {},
        "returns": {},
        "csv": None,
        "steps": steps or [],
    }
    unknown = set(changes) - set(base)
    if unknown:
        raise KeyError(f"Chave de cenário desconhecida: {sorted(unknown)}")
    base.update(changes)
    return base


def normal_grid() -> list[list[str]]:
    """Devolve a planilha de exemplo: cabeçalho e linhas com os status que o fluxo conhece."""
    return [
        list(HEADER),
        ["Y:\\PROJETOS\\260101_ALFA", "Processar", "", "", "", "", "", ""],
        ["Y:\\PROJETOS\\260102_BETA", "Concluido", "10231", "01/02/2026", "1024", "", "", ""],
        ["Y:\\PROJETOS\\260103 GAMA com espaço", "AutoLogagem", "", "02/02/2026", "2048", "", "", ""],
        ["Y:\\PROJETOS\\260104_DELTA", "Logado", "(Manual) 11267", "", "", "", "", ""],
    ]


def resolve_paths(data: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    """Troca "@existe"/"@ausente" por caminhos de verdade dentro de `data_dir` (cria o arquivo que existe)."""
    data_dir.mkdir(parents=True, exist_ok=True)
    existing = data_dir / "credenciais-sinteticas.json"
    existing.write_text("{}", encoding="utf-8")
    paths = {EXISTING: str(existing), MISSING: str(data_dir / "nao-existe.json")}
    resolved = dict(data)
    for key in ("credentials_path", "env_credentials"):
        resolved[key] = paths.get(data[key], data[key])
    return resolved


def normalize(value: Any) -> Any:
    """Transforma um retorno em algo comparável depois do JSON, sem perder o tipo."""
    if hasattr(value, "itertuples") and hasattr(value, "dtypes"):
        return normalize_frame(value)
    if isinstance(value, tuple):
        return {"tuple": [normalize(item) for item in value]}
    return {"type": type(value).__name__, "repr": repr(value)}


def normalize_frame(df: Any) -> dict[str, Any]:
    """Descreve um DataFrame por inteiro: colunas, índice, tipos e cada valor com o tipo dele."""
    return {
        "frame": True,
        "shape": list(df.shape),
        "columns": [repr(name) for name in df.columns],
        "columns_dtype": str(df.columns.dtype),
        "index_type": type(df.index).__name__,
        "index": [repr(label) for label in df.index],
        "dtypes": [str(kind) for kind in df.dtypes],
        "values": [
            [f"{type(v).__name__}:{v!r}" for v in row] for row in df.itertuples(index=False, name=None)
        ],
    }


def step_argument(value: Any, last_df: Any) -> Any:
    """Resolve um argumento de passo: "@df" é o último DataFrame lido; {"@frame": ...} monta um."""
    if value == LAST_DF:
        return last_df
    if isinstance(value, dict) and "@frame" in value:
        import pandas as pd

        return pd.DataFrame(value["@frame"]["rows"], columns=value["@frame"]["columns"])
    return value


def run_steps(reader: Any, data: dict[str, Any], stage: Stage) -> dict[str, Any]:
    """Executa os passos do cenário no leitor (legado ou novo) e devolve os retornos e o estado."""
    steps: list[dict[str, Any]] = []
    read_only: list[Any] = []
    frames: list[str | None] = []
    last_df: Any = None
    for name, *raw in data["steps"]:
        if name == GRID_STEP:
            stage.grid = copy.deepcopy(raw[0])
            continue
        if name == STUB_STEP:
            setattr(reader, raw[0], InstanceStub(stage, raw[0], raw[1]))
            continue
        entry: dict[str, Any] = {"step": name}
        try:
            result = getattr(reader, name)(*[step_argument(value, last_df) for value in raw])
        except Exception as exc:
            entry["raised"] = [type(exc).__name__, str(exc)]
        else:
            entry["result"] = normalize(result)
            last_df = result if name == "read_data" else last_df
        entry["client"] = repr(reader.client)
        entry["sheet"] = repr(reader.sheet)
        steps.append(entry)
        read_only.append(getattr(reader, "read_only", None))
        frames.append(encode_frame(entry, result if "result" in entry else None))
    return {"steps": steps, "read_only": read_only, "frames": frames}


def encode_frame(entry: dict[str, Any], result: Any) -> str | None:
    """Serializa o DataFrame devolvido pelo passo (pickle em base64); None quando o passo não devolveu um."""
    if "frame" not in entry.get("result", {}):
        return None
    return base64.b64encode(pickle.dumps(result, protocol=4)).decode("ascii")


def decode_frame(text: str) -> Any:
    """Refaz o DataFrame serializado por `encode_frame` (só para dados gerados pelo próprio golden)."""
    return pickle.loads(base64.b64decode(text.encode("ascii")))


def collect(stage: Stage, ran: dict[str, Any], logs: list[list[str]]) -> dict[str, Any]:
    """Junta tudo o que o golden compara em um cenário."""
    return {
        "steps": ran["steps"],
        "read_only": ran["read_only"],
        "frames": ran["frames"],
        "calls": copy.deepcopy(stage.calls),
        "logs": [list(line) for line in logs],
        "grid": copy.deepcopy(stage.grid),
        "row_count": stage.rows_in_grid,
    }


# ---------------------------------------------------------------- gspread REAL sobre uma sessão HTTP falsa


class FakeHttpResponse:
    """Resposta HTTP mínima que o gspread real entende: ok, status_code, text e json()."""

    def __init__(self, status: int, body: Any) -> None:
        """Guarda o código e o corpo (um dicionário que vira JSON)."""
        self.status_code = status
        self.ok = status < 400
        self.text = json.dumps(body)
        self._body = body

    def __repr__(self) -> str:
        """Texto estável (o gspread põe a resposta dentro de algumas exceções)."""
        return f"<Response [{self.status_code}]>"

    def json(self) -> Any:
        """Devolve o corpo já decodificado."""
        return self._body


class FakeHttpSession:
    """Faz o papel da sessão HTTP do gspread real: grava cada requisição e responde como a API do Sheets.

    Só entende o que o leitor usa: metadados da planilha, valores (tudo, uma linha, uma coluna, uma
    célula), gravação a partir de uma célula e mudança do número de linhas do grid. Como a API de verdade,
    devolve as linhas sem as células vazias do fim e sem as linhas vazias do fim. Nenhuma rede é usada.
    """

    def __init__(self, data: dict[str, Any]) -> None:
        """Carrega a grade, o tamanho do grid e o título da aba do cenário."""
        self.data = data
        self.grid: list[list[Any]] = copy.deepcopy(data["grid"])
        self.rows: int = data["row_count"]
        self.title: str = OTHER_TITLE if data["worksheet_missing"] else data["page_name"]
        self.log: list[list[Any]] = []

    def request(self, method: str, url: str, **kwargs: Any) -> FakeHttpResponse:
        """Grava [verbo, endereço, parâmetros, corpo] e devolve a resposta do roteiro ou da planilha falsa."""
        verb, address = method.upper(), urllib.parse.unquote(url)
        params = {
            name: str(value) for name, value in (kwargs.get("params") or {}).items() if value is not None
        }
        self.log.append([verb, address, dict(sorted(params.items())), copy.deepcopy(kwargs.get("json"))])
        number = len(self.log)
        planned = self.data["fail"].get(HTTP, [])
        status = 500 if planned == ALWAYS or number in planned else 200
        status = self.data["returns"].get(HTTP, {}).get(str(number), status)
        if status != 200:
            message = f"falha roteirizada na requisição #{number} ({self.data['spreadsheet_id']})"
            return FakeHttpResponse(
                status, {"error": {"code": status, "message": message, "status": "FALHA"}}
            )
        return FakeHttpResponse(200, self.answer(verb, address, kwargs.get("json"), params))

    def answer(self, verb: str, address: str, body: Any, params: dict[str, str]) -> dict[str, Any]:
        """Escolhe a resposta pelo endereço: batchUpdate, metadados, gravação ou leitura de valores."""
        if address.endswith(":batchUpdate"):
            properties = body["requests"][0]["updateSheetProperties"]["properties"]
            self.rows = properties["gridProperties"]["rowCount"]
            return {"spreadsheetId": str(self.data["spreadsheet_id"]), "replies": [{}]}
        if "/values/" not in address:
            return self.metadata()
        full_range = address.split("/values/")[1]
        cells = full_range.partition("!")[2]
        if verb == "PUT":
            return self.put(full_range, cells, body["values"])
        values = self.get(cells)
        out: dict[str, Any] = {"range": full_range, "majorDimension": params.get("majorDimension", "ROWS")}
        return {**out, "values": values} if values else out

    def metadata(self) -> dict[str, Any]:
        """Devolve os metadados da planilha: uma aba só, com o título e o tamanho do grid atuais."""
        grid = {"rowCount": self.rows, "columnCount": 26}
        sheet = {"sheetId": 7, "title": self.title, "index": 0, "gridProperties": grid}
        return {"properties": {"title": "Planilha sintética"}, "sheets": [{"properties": sheet}]}

    def trimmed(self) -> list[list[Any]]:
        """Devolve a grade como a API: sem células vazias no fim de cada linha e sem linhas vazias no fim."""
        rows = [list(row) for row in self.grid]
        for row in rows:
            while row and row[-1] == "":
                row.pop()
        while rows and not rows[-1]:
            rows.pop()
        return rows

    def get(self, cells: str) -> list[list[Any]]:
        """Lê tudo (""), uma linha ("A1:1"), uma coluna ("A:A", em colunas) ou uma célula ("B2")."""
        rows = self.trimmed()
        if not cells:
            return rows
        if match := re.fullmatch(r"A(\d+):\d+", cells):
            index = int(match.group(1)) - 1
            return [rows[index]] if index < len(rows) and rows[index] else []
        if match := re.fullmatch(r"([A-Z]):[A-Z]", cells):
            col = ord(match.group(1)) - ord("A")
            column = [row[col] if col < len(row) else "" for row in rows]
            while column and column[-1] == "":
                column.pop()
            return [column] if column else []
        match = re.fullmatch(r"([A-Z])(\d+)", cells)
        if match is None:
            raise AssertionError(f"Intervalo que a sessão falsa não conhece: {cells!r}")
        col, index = ord(match.group(1)) - ord("A"), int(match.group(2)) - 1
        value = rows[index][col] if index < len(rows) and col < len(rows[index]) else ""
        return [[value]] if value != "" else []

    def put(self, full_range: str, cells: str, values: list[list[Any]]) -> dict[str, Any]:
        """Grava o bloco a partir da célula dada (como USER_ENTERED com textos: o valor fica como veio)."""
        match = re.fullmatch(r"([A-Z])(\d+)", cells)
        if match is None:
            raise AssertionError(f"Intervalo de gravação que a sessão falsa não conhece: {cells!r}")
        col, first = ord(match.group(1)) - ord("A"), int(match.group(2))
        for offset, line in enumerate(values):
            while len(self.grid) < first + offset:
                self.grid.append([])
            target = self.grid[first + offset - 1]
            target.extend([""] * (col + len(line) - len(target)))
            target[col : col + len(line)] = ["" if value is None else str(value) for value in line]
        return {"updatedRange": full_range, "updatedRows": len(values)}


class HttpGspread:
    """Faz o papel do módulo gspread, mas devolve um Client REAL ligado à sessão HTTP falsa."""

    def __init__(self) -> None:
        """Importa o gspread de verdade (antes de qualquer troca em sys.modules) e começa sem sessão."""
        import gspread

        self._client_cls = gspread.Client
        self.session: FakeHttpSession | None = None

    def authorize(self, *args: Any, **kwargs: Any) -> Any:
        """Como gspread.authorize: devolve o Client real, que só fala com a sessão falsa."""
        return self._client_cls(auth=None, session=self.session)

    def oauth(self, *args: Any, **kwargs: Any) -> Any:
        """Como gspread.oauth: devolve o mesmo tipo de Client, sem abrir navegador."""
        return self._client_cls(auth=None, session=self.session)


def collect_http(session: FakeHttpSession, ran: dict[str, Any], logs: list[list[str]]) -> dict[str, Any]:
    """Junta o que o golden HTTP compara; o repr do Client real tem endereço de memória e fica de fora."""
    steps = [{key: value for key, value in step.items() if key != "client"} for step in ran["steps"]]
    return {
        "steps": steps,
        "read_only": ran["read_only"],
        "frames": ran["frames"],
        "http": copy.deepcopy(session.log),
        "logs": [list(line) for line in logs],
        "grid": copy.deepcopy(session.grid),
        "row_count": session.rows,
    }


# ---------------------------------------------------------------- lado do legado (dentro do subprocesso)


class FixedDateTime(dt.datetime):
    """datetime cujo now() devolve sempre o instante fixo do golden."""

    @classmethod
    def now(cls, tz: dt.tzinfo | None = None) -> FixedDateTime:
        """Devolve o instante fixo."""
        return cls(*FIXED_NOW)


def install_fakes(stage: Stage) -> None:
    """Põe os módulos falsos em sys.modules ANTES de o legado importar gspread e as credenciais."""
    import pandas

    stage.real_read_csv = pandas.read_csv
    pandas.read_csv = stage.read_csv
    gspread = types.ModuleType("gspread")
    gspread.oauth = stage.oauth  # type: ignore[attr-defined]
    gspread.authorize = stage.authorize  # type: ignore[attr-defined]
    account = types.ModuleType("google.oauth2.service_account")
    account.Credentials = stage.credentials_namespace()  # type: ignore[attr-defined]
    oauth2 = types.ModuleType("google.oauth2")
    oauth2.service_account = account  # type: ignore[attr-defined]
    google = types.ModuleType("google")
    google.oauth2 = oauth2  # type: ignore[attr-defined]
    sys.modules.update(
        {
            "gspread": gspread,
            "google": google,
            "google.oauth2": oauth2,
            "google.oauth2.service_account": account,
        }
    )


def prepare_legacy(stage: Stage) -> tuple[Any, list[list[str]]]:
    """Instala os falsos, importa o legado e desvia o log e o relógio; devolve (módulo do leitor, linhas)."""
    install_fakes(stage)
    import logger as legacy_logger
    import spreadsheet_reader

    logs: list[list[str]] = []
    legacy_logger.IngestLogger.log = lambda self, simple_msg, complex_msg="", level="INFO": logs.append(
        [level.upper(), simple_msg, complex_msg]
    )
    dt.datetime = FixedDateTime  # type: ignore[misc]
    return spreadsheet_reader, logs


def legacy_reader(module: Any, data: dict[str, Any]) -> Any:
    """Ajusta o ambiente do cenário e cria o SpreadsheetReader do legado."""
    os.environ.pop(ENV_CREDENTIALS, None)
    if data["env_credentials"] is not None:
        os.environ[ENV_CREDENTIALS] = data["env_credentials"]
    return module.SpreadsheetReader(
        spreadsheet_id=data["spreadsheet_id"],
        page_name=data["page_name"],
        credentials_path=data["credentials_path"],
    )


def legacy_batch(scenarios_json: str) -> dict[str, Any]:
    """Roda todos os cenários no SpreadsheetReader do legado (chamado dentro do sandbox do harness)."""
    stage = Stage()
    module, logs = prepare_legacy(stage)
    results: dict[str, Any] = {}
    for name, data in json.loads(scenarios_json).items():
        stage.load(data)
        logs.clear()
        reader = legacy_reader(module, data)
        results[name] = collect(stage, run_steps(reader, data, stage), logs)
    return results


def legacy_http_batch(scenarios_json: str) -> dict[str, Any]:
    """Roda os cenários no legado com o gspread REAL sobre a sessão HTTP falsa (dentro do sandbox)."""
    bridge = HttpGspread()  # importa o gspread real ANTES de install_fakes trocar sys.modules
    stage = Stage()
    module, logs = prepare_legacy(stage)
    sys.modules["gspread"].authorize = bridge.authorize  # type: ignore[attr-defined]
    sys.modules["gspread"].oauth = bridge.oauth  # type: ignore[attr-defined]
    results: dict[str, Any] = {}
    for name, data in json.loads(scenarios_json).items():
        stage.load(data)
        logs.clear()
        bridge.session = FakeHttpSession(data)
        reader = legacy_reader(module, data)
        results[name] = collect_http(bridge.session, run_steps(reader, data, stage), logs)
    return results


def run_legacy_http(sandbox: Any, scenarios: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Roda os cenários HTTP no legado, em UM subprocesso do harness, e devolve o resultado por nome."""
    call = f"legacy_http_batch({json.dumps(scenarios)!r})"
    snippet = LEGACY_SNIPPET.format(support=str(SUPPORT_FILE), call=call)
    # No Windows o gspread real lê APPDATA ao ser importado; o ambiente mínimo do harness não tem a variável.
    env = {"APPDATA": str(sandbox.root / "_home")}
    return sandbox.run(snippet, env=env, timeout=180.0).value


def run_legacy(sandbox: Any, scenarios: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Roda os cenários no legado, em UM subprocesso do harness, e devolve o resultado por nome."""
    call = f"legacy_batch({json.dumps(scenarios)!r})"
    return sandbox.run(LEGACY_SNIPPET.format(support=str(SUPPORT_FILE), call=call), timeout=180.0).value


def describe_api(cls: Any) -> dict[str, list[list[str]]]:
    """Descreve os métodos públicos (e o __init__) de uma classe: [nome, forma, padrão] por parâmetro."""
    import inspect

    described: dict[str, list[list[str]]] = {}
    for name, member in inspect.getmembers(cls, inspect.isfunction):
        if name.startswith("_") and name != "__init__":
            continue
        described[name] = [
            [param.name, param.kind.name, NO_DEFAULT if param.default is param.empty else repr(param.default)]
            for param in inspect.signature(member).parameters.values()
        ]
    return described


def legacy_api() -> dict[str, Any]:
    """Descreve a classe SpreadsheetReader do legado e os atributos de um leitor recém-criado (no sandbox)."""
    install_fakes(Stage())
    import spreadsheet_reader

    reader = spreadsheet_reader.SpreadsheetReader("ID-FALSO", "Aba", "credenciais.json")
    attributes = {name: repr(value) for name, value in vars(reader).items()}
    return {"methods": describe_api(spreadsheet_reader.SpreadsheetReader), "attributes": attributes}


def run_legacy_api(sandbox: Any) -> dict[str, Any]:
    """Pede ao legado, no subprocesso do harness, a descrição da classe SpreadsheetReader."""
    snippet = LEGACY_SNIPPET.format(support=str(SUPPORT_FILE), call="legacy_api()")
    return sandbox.run(snippet, timeout=180.0).value


# ---------------------------------------------------------------- lado do app novo (no pytest)


class ListHandler(logging.Handler):
    """Guarda cada registro do log novo como [nível, mensagem, detalhe, código, campos em JSON]."""

    def __init__(self) -> None:
        """Começa com a lista vazia e aceita todos os níveis."""
        super().__init__(level=1)
        self.lines: list[list[str]] = []
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        """Anota o registro."""
        level = LEVELS.get(record.levelno, str(record.levelno))
        self.records.append(record)
        fields = json.dumps(getattr(record, "fields", {}), sort_keys=True, default=str, ensure_ascii=False)
        dev, code = getattr(record, "dev", ""), getattr(record, "code", "")
        self.lines.append([level, record.getMessage(), dev, code, fields])


@contextmanager
def capture_logs() -> Iterator[ListHandler]:
    """Captura tudo (até TRACE) o que a área "sheets" registrar dentro do bloco."""
    logger = logging.getLogger(SHEET_LOGGER)
    handler = ListHandler()
    before = (logger.level, logger.propagate)
    logger.addHandler(handler)
    logger.setLevel(1)
    logger.propagate = False
    try:
        yield handler
    finally:
        logger.removeHandler(handler)
        logger.setLevel(before[0])
        logger.propagate = before[1]


def new_client(data: dict[str, Any], **overrides: Any) -> tuple[Any, Stage]:
    """Cria o SheetClient novo ligado a um palco com o cenário dado; `overrides` troca campos do SheetDeps."""
    import pandas

    from storio_archiver.core.clock import FakeClock
    from storio_archiver.sheets.client import SheetClient, SheetDeps

    stage = Stage()
    stage.load(data)
    stage.real_read_csv = pandas.read_csv
    env = {} if data["env_credentials"] is None else {ENV_CREDENTIALS: data["env_credentials"]}
    fields: dict[str, Any] = {
        "gspread": stage.gspread_namespace(),
        "credentials_cls": stage.credentials_namespace(),
        "read_csv": stage.read_csv,
        "env": env,
        "clock": FakeClock(dt.datetime(*FIXED_NOW)),
    }
    fields.update(overrides)
    client = SheetClient(
        spreadsheet_id=data["spreadsheet_id"],
        page_name=data["page_name"],
        credentials_path=data["credentials_path"],
        deps=SheetDeps(**fields),
    )
    return client, stage


def run_new(data: dict[str, Any], **overrides: Any) -> dict[str, Any]:
    """Roda um cenário no SheetClient novo e devolve o mesmo formato de `legacy_batch` (passado por JSON)."""
    with capture_logs() as handler:
        client, stage = new_client(data, **overrides)
        ran = run_steps(client, data, stage)
    result = collect(stage, ran, handler.lines)
    return json.loads(json.dumps(result, sort_keys=True, default=str))


def run_new_http(data: dict[str, Any], **overrides: Any) -> dict[str, Any]:
    """Roda um cenário no SheetClient novo com o gspread REAL sobre a sessão HTTP falsa."""
    bridge = HttpGspread()
    bridge.session = FakeHttpSession(data)
    with capture_logs() as handler:
        client, stage = new_client(data, gspread=bridge, **overrides)
        ran = run_steps(client, data, stage)
    result = collect_http(bridge.session, ran, handler.lines)
    return json.loads(json.dumps(result, sort_keys=True, default=str))


def assert_same_http(old: dict[str, Any], new: dict[str, Any], data: dict[str, Any]) -> None:
    """Garantia do golden HTTP: mesmas requisições à API do Sheets, mesmos retornos, grade e log herdado."""
    assert [line[:2] for line in new["http"]] == [line[:2] for line in old["http"]], (
        "sequência de requisições"
    )
    assert new["http"] == old["http"], "parâmetros e corpo das requisições"
    assert new["steps"] == old["steps"], "retornos e aba depois de cada passo"
    assert new["grid"] == old["grid"], "conteúdo final da planilha"
    assert new["row_count"] == old["row_count"], "tamanho final do grid"
    expected = [[level, masked(msg, data), masked(dev, data)] for level, msg, dev in old["logs"]]
    assert inherited(new["logs"]) == expected, "linhas de log herdadas do legado"
    assert not leaks(new, data), "ID da planilha ou e-mail inteiro no log novo"


def inherited(logs: list[list[str]]) -> list[list[str]]:
    """Filtra as linhas herdadas do legado (INFO, SUCCESS, WARNING e ERROR): [nível, mensagem, detalhe]."""
    return [line[:3] for line in logs if line[0] in INHERITED_LEVELS]


def masked(text: str, data: dict[str, Any]) -> str:
    """Aplica ao texto do legado a máscara declarada: ID e e-mail ficam só com os 4 primeiros caracteres.

    Regra (a mesma de config.model.mask_id): mais de 8 caracteres, 4 visíveis + "***"; de 4 a 8, só "***";
    menos de 4 não é mascarado (trocar um texto tão curto estragaria o resto da linha). O "e-mail" só é
    mascarado quando tem "@": outro texto não é e-mail e mascará-lo poderia estragar as linhas seguintes.
    """
    for secret in secrets_of(data):
        text = text.replace(secret, (secret[:4] if len(secret) > 8 else "") + "***")
    return text


def secrets_of(data: dict[str, Any]) -> list[str]:
    """Devolve o que o log novo não pode mostrar inteiro neste cenário: o ID e o e-mail (se for e-mail)."""
    email = data["email"] if data["email"] and "@" in data["email"] else ""
    sheet_id = "" if data["spreadsheet_id"] is None else str(data["spreadsheet_id"])  # ID pode não ser texto
    return [text for text in (sheet_id, email) if text and len(text) >= 4]


def comparable(result: dict[str, Any]) -> dict[str, Any]:
    """Devolve o que tem de ser IGUAL nos dois lados: passos, chamadas, grade final e tamanho do grid."""
    return {key: result[key] for key in ("steps", "calls", "grid", "row_count")}


def leaks(result: dict[str, Any], data: dict[str, Any]) -> list[list[str]]:
    """Lista as linhas do log novo que ainda mostram o ID da planilha ou o e-mail inteiros."""
    secrets = secrets_of(data)
    return [line for line in result["logs"] if any(secret in part for secret in secrets for part in line)]


def assert_same(old: dict[str, Any], new: dict[str, Any], data: dict[str, Any]) -> None:
    """Garantia do golden: mesmos retornos, chamadas, grade e linhas de log herdadas (com a máscara)."""
    assert [call[:2] for call in new["calls"]] == [call[:2] for call in old["calls"]], "sequência de chamadas"
    assert new["calls"] == old["calls"], "argumentos das chamadas ao gspread"
    assert new["steps"] == old["steps"], "retornos e estado depois de cada passo"
    assert new["grid"] == old["grid"], "conteúdo final da planilha"
    assert new["row_count"] == old["row_count"], "tamanho final do grid"
    expected = [[level, masked(msg, data), masked(dev, data)] for level, msg, dev in old["logs"]]
    assert inherited(new["logs"]) == expected, "linhas de log herdadas do legado"
    assert not leaks(new, data), "ID da planilha ou e-mail inteiro no log novo"


def results(result: dict[str, Any]) -> list[str]:
    """Devolve o repr do retorno de cada passo ("<DataFrame>" para tabelas e "!Tipo" para exceção)."""
    out: list[str] = []
    for step in result["steps"]:
        if "raised" in step:
            out.append("!" + step["raised"][0])
        elif "frame" in step["result"]:
            out.append("<DataFrame>")
        elif "tuple" in step["result"]:
            out.append("(" + ", ".join(item["repr"] for item in step["result"]["tuple"]) + ")")
        else:
            out.append(step["result"]["repr"])
    return out


def methods(result: dict[str, Any]) -> list[str]:
    """Devolve só os nomes dos métodos chamados no gspread falso, na ordem."""
    return [call[1] for call in result["calls"]]


def messages(result: dict[str, Any], level: str | None = None) -> list[str]:
    """Devolve as mensagens simples do log (de um nível, se pedido), na ordem."""
    return [line[1] for line in result["logs"] if level is None or line[0] == level]

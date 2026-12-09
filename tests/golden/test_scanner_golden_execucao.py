"""Golden da execução da varredura: `scanner.runner.run_scan` x `start_scan_and_compare` da tela do legado.

O método da tela roda DE VERDADE no sandbox (gui.py importado com tkinter falso; ver GUI_PRELUDE em
`scanner_support.py`), inclusive a thread de trabalho. As três peças que ele cria (`SpreadsheetReader`,
`LTOWriter` e `FolderScanner`) são trocadas por dublês roteirizados que anotam a ordem das chamadas; a fila
de eventos da tela e o logger anotam na MESMA lista. Do lado novo, os mesmos dublês entram por parâmetro.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import pytest

from storio_archiver.logs.levels import TRACE, register_levels
from storio_archiver.scanner.runner import run_scan

from .harness import LegacySandbox, create_sandbox
from .scanner_support import GUI_PRELUDE, P5_CONFIG, first_difference

CASES_FILE = "_execucao_casos.json"
RESULTS = [{"local_path": "Y:\\01_X\\a", "selected": True}, {"local_path": "Y:\\01_X\\b", "selected": False}]
PROGRESS = [[10, "Consultando catálogo do Archiware P5..."], [98, "Cruzando [1/1]: a"], [100, "fim"]]

RUN_DRIVER = """
import builtins as _builtins


def _fail(case, where):
    spec = case.get("raises", {}).get(where)
    if spec:
        name, _, message = spec.partition(": ")
        raise getattr(_builtins, name)(message)


def _run_case(case):
    trace = []

    class _Reader:
        def __init__(self, **kwargs):
            trace.append(["reader.init", sorted(kwargs)])
            _fail(case, "reader.init")

        def read_data(self):
            trace.append(["reader.read_data"])
            _fail(case, "reader.read_data")
            return None if case.get("sheet") is None else case["sheet"]

    class _Writer:
        def __init__(self, p5_config=None, dry_run=None):
            trace.append(["writer.init", sorted(p5_config), dry_run])
            _fail(case, "writer.init")

        def close(self):
            trace.append(["writer.close"])
            _fail(case, "writer.close")

    class _Scanner:
        def __init__(self, writer=None, dry_run=None):
            trace.append(["scanner.init", type(writer).__name__, dry_run])
            _fail(case, "scanner.init")

        def scan_and_compare(self, text_input, df_sheet=None, progress_callback=None, expand_subdirs=True):
            trace.append(["scan", text_input, df_sheet, expand_subdirs])
            for pct, msg in case.get("progress", []):
                progress_callback(pct, 100, msg)
            _fail(case, "scan")
            return case.get("results", [])

    class _Queue:
        def put(self, item):
            trace.append(["event", item[0], item[1]])

    class _Text:
        def get(self, *args):
            return case["text"]

    class _Var:
        def get(self):
            return case.get("expand", True)

    dialogs = _Dialogs()
    app = _new_app(dialogs)
    app.queue, app.txt_scan_input, app.var_expand_subdirs = _Queue(), _Text(), _Var()
    app.scan_thread = None
    _gui.SpreadsheetReader, _gui.LTOWriter, _gui.FolderScanner = _Reader, _Writer, _Scanner
    _gui.logger.log = lambda msg, dev="", level="INFO": trace.append(["log", level.upper(), msg, dev])
    app.start_scan_and_compare()
    started = app.scan_thread is not None
    if started:
        app.scan_thread.join(30)
    return {"trace": trace, "started": started, "dialogs": [call[:2] for call in dialogs.calls]}


with open(__CASES__, encoding="utf-8") as _handle:
    _cases = _json_file.load(_handle)
golden_emit({name: _run_case(case) for name, case in _cases.items()})
"""

CASOS: dict[str, dict[str, Any]] = {
    "varredura_completa": {
        "text": "  Y:\\01_X  \n",
        "sheet": "planilha",
        "progress": PROGRESS,
        "results": RESULTS,
    },
    "sem_expandir_e_sem_planilha": {"text": "Y:\\01_X\\a", "sheet": None, "expand": False, "results": []},
    "texto_vazio": {"text": "   \n  "},
    "leitor_nao_abre": {"text": "Y:\\a", "raises": {"reader.init": "RuntimeError: credencial ausente"}},
    "planilha_falha": {"text": "Y:\\a", "raises": {"reader.read_data": "OSError: sem rede"}},
    "cliente_p5_nao_abre": {"text": "Y:\\a", "raises": {"writer.init": "FileNotFoundError: nsdchat"}},
    "scanner_nao_abre": {"text": "Y:\\a", "raises": {"scanner.init": "ValueError: parametro"}},
    "varredura_falha_no_meio": {
        "text": "Y:\\a",
        "progress": PROGRESS[:1],
        "raises": {"scan": "PermissionError: [Errno 13] acesso negado"},
    },
    "fechar_falha_depois_do_sucesso": {
        "text": "Y:\\a",
        "results": RESULTS,
        "raises": {"writer.close": "OSError: canal fechado"},
    },
    "varredura_e_fechar_falham": {
        "text": "Y:\\a",
        "raises": {"scan": "RuntimeError: caiu", "writer.close": "OSError: canal fechado"},
    },
}


@pytest.fixture(scope="module")
def legado(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """Roda todos os casos no start_scan_and_compare da tela do legado, em um subprocesso isolado."""
    base: Path = tmp_path_factory.mktemp("execucao_legado")
    sandbox: LegacySandbox = create_sandbox(base, config_ini="[P5]\nip = 203.0.113.9\n")
    cases_file = sandbox.root / CASES_FILE
    cases_file.write_text(json.dumps(CASOS, ensure_ascii=True), encoding="utf-8")
    driver = (GUI_PRELUDE + RUN_DRIVER).replace("__CASES__", json.dumps(str(cases_file)))
    return sandbox.run(driver.replace("__NOW__", "(2026, 3, 9, 14, 30, 5)"), timeout=300.0).value


def _fail(case: dict[str, Any], where: str) -> None:
    """Levanta a exceção roteirizada do caso para a etapa dada (mesma regra do driver do legado)."""
    spec = case.get("raises", {}).get(where)
    if spec:
        name, _, message = spec.partition(": ")
        raise getattr(__import__("builtins"), name)(message)


class Palco:
    """Os dublês do lado novo: anotam as chamadas na mesma lista e seguem o roteiro do caso."""

    def __init__(self, case: dict[str, Any]) -> None:
        """Guarda o caso e começa com a lista vazia."""
        self.case = case
        self.trace: list[list[Any]] = []

    def read_sheet(self) -> Any:
        """Faz o papel de criar o leitor e ler a planilha (as duas etapas que o legado fazia em sequência)."""
        _fail(self.case, "reader.init")
        self.trace.append(["reader.read_data"])
        _fail(self.case, "reader.read_data")
        return self.case.get("sheet")

    def writer_factory(self) -> Palco:
        """Faz o papel de criar o cliente P5."""
        self.trace.append(["writer.init"])
        _fail(self.case, "writer.init")
        return self

    def close(self) -> None:
        """Fecha o cliente P5 falso."""
        self.trace.append(["writer.close"])
        _fail(self.case, "writer.close")

    def scanner(self, writer: Any = None, dry_run: Any = None) -> Palco:
        """Faz o papel da classe FolderScanner (recebe writer e dry_run por nome, como no legado)."""
        self.trace.append(["scanner.init", writer is self, dry_run])
        _fail(self.case, "scanner.init")
        return self

    def scan_and_compare(
        self,
        text_input: str,
        df_sheet: Any = None,
        progress_callback: Any = None,
        expand_subdirs: bool = True,
    ) -> Any:
        """Anota os argumentos, avisa o progresso do roteiro e devolve (ou falha) como o caso manda."""
        self.trace.append(["scan", text_input, df_sheet, expand_subdirs])
        for pct, msg in self.case.get("progress", []):
            progress_callback(pct, 100, msg)
        _fail(self.case, "scan")
        return self.case.get("results", [])

    def event(self, event_type: str, data: dict[str, Any]) -> None:
        """Recebe os eventos publicados (o papel da fila da tela)."""
        self.trace.append(["event", event_type, data])


class _Herdados(logging.Handler):
    """Põe na lista do palco as linhas de log que o legado já gravava."""

    def __init__(self, palco: Palco) -> None:
        """Liga a captura ao palco."""
        super().__init__(level=TRACE)
        self.palco = palco

    def emit(self, record: logging.LogRecord) -> None:
        """Anota só as linhas herdadas (campo legacy)."""
        if getattr(record, "fields", {}).get("legacy"):
            self.palco.trace.append(
                ["log", record.levelname, record.getMessage(), getattr(record, "dev", "")]
            )


def run_new(case: dict[str, Any]) -> dict[str, Any]:
    """Roda um caso em run_scan com os dublês do palco e devolve o relato na forma do legado."""
    palco = Palco(case)
    register_levels()
    root = logging.getLogger("storio.archiver")
    handler, before = _Herdados(palco), root.level
    root.setLevel(TRACE)
    root.addHandler(handler)
    try:
        started = run_scan(
            case["text"],
            case.get("expand", True),
            palco.event,
            read_sheet=palco.read_sheet,
            writer_factory=palco.writer_factory,
            scanner_cls=palco.scanner,
        )
    finally:
        root.removeHandler(handler)
        root.setLevel(before)
    return json.loads(json.dumps({"trace": palco.trace, "started": started}, sort_keys=True))


def normalize_legacy(report: dict[str, Any]) -> dict[str, Any]:
    """Tira do relato do legado o que é montagem da tela: criação do leitor, config do P5 e diálogos."""
    trace = []
    for entry in report["trace"]:
        if entry[0] == "reader.init":
            continue  # no app novo quem cria o leitor é o serviço (read_sheet já chega pronto)
        if entry[0] == "writer.init":
            entry = ["writer.init"]  # a configuração do P5 é montada por Settings.p5_config()
        if entry[0] == "scanner.init":
            entry = ["scanner.init", entry[1] == "_Writer", entry[2]]
        trace.append(entry)
    return {"trace": trace, "started": report["started"]}


@pytest.mark.parametrize("nome", sorted(CASOS))
def test_execucao_igual_a_tela_do_legado(nome: str, legado: dict[str, Any]) -> None:
    """Mesma ordem de chamadas, mesmos eventos (com o mesmo conteúdo) e mesma linha de erro no log."""
    difference = first_difference(normalize_legacy(legado[nome]), run_new(CASOS[nome]))
    assert not difference, f"caso {nome!r}: legado e novo divergem em {difference}"


def test_o_legado_seguiu_a_ordem_esperada(legado: dict[str, Any]) -> None:
    """Confere no LEGADO: planilha, cliente P5 (14 chaves, dry_run False), varredura, evento e fechamento."""
    trace = legado["varredura_completa"]["trace"]
    assert [entry[0] for entry in trace] == [
        "reader.init",
        "reader.read_data",
        "writer.init",
        "scanner.init",
        "scan",
        "event",
        "event",
        "event",
        "event",
        "writer.close",
    ]
    assert trace[0][1] == ["credentials_path", "page_name", "spreadsheet_id"]
    assert trace[2] == ["writer.init", sorted(P5_CONFIG), False] and trace[3] == [
        "scanner.init",
        "_Writer",
        False,
    ]
    assert trace[4] == ["scan", "Y:\\01_X", "planilha", True]
    assert trace[5] == ["event", "SCAN_PROGRESS", {"pct": 10, "msg": PROGRESS[0][1]}]
    assert trace[8] == ["event", "SCAN_COMPLETE", {"results": RESULTS}]
    falha = legado["varredura_falha_no_meio"]["trace"]
    assert falha[-3:] == [
        ["writer.close"],
        [
            "log",
            "ERROR",
            "Erro durante varredura e comparação: [Errno 13] acesso negado",
            "exception=[Errno 13] acesso negado",
        ],
        ["event", "SCAN_ERROR", {"error": "[Errno 13] acesso negado"}],
    ]
    assert legado["texto_vazio"] == {"trace": [], "started": False, "dialogs": [["warning", "Entrada Vazia"]]}
    assert legado["fechar_falha_depois_do_sucesso"]["trace"][-2:] == [
        ["event", "SCAN_COMPLETE", {"results": RESULTS}],
        ["writer.close"],
    ]

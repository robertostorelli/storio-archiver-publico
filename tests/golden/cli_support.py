"""Apoio do golden da linha de comando: o MESMO roteiro roda no main() do legado e na CLI do app novo.

Este arquivo só usa a biblioteca padrão ao ser importado, porque ele é carregado de duas formas:

- pelo pytest, como `golden.cli_support` (lado do app novo: `new_*`, em processo);
- dentro do subprocesso isolado do harness, pelo caminho do arquivo (lado do legado: `legacy_*`).

Três provas usam este apoio:

- tabela-verdade: para cada lista de argumentos, o que roda (fluxo, varredura ou interface) e com quais
  valores, medido por gravadores postos no lugar de run_backup_flow, FolderScanner, LTOWriter,
  SpreadsheetReader e gui (legado) e de seus equivalentes (app novo);
- terminal do --cli: o texto que sai no terminal, do começo ao fim, com planilha falsa, relógio falso e
  o cliente P5 de verdade em simulação (ou roteirizado, no modo real), ou com uma sequência fixa de eventos;
- terminal do --scan: a tabela, com a varredura trocada por resultados fixos.

A comparação do terminal só normaliza o que está declarado em `normalize_legacy` e `normalize_new`.
"""

from __future__ import annotations

import copy
import datetime as dt
import io
import json
import re
import sys
import types
from pathlib import Path
from typing import Any

SUPPORT_FILE = Path(__file__).resolve()
EPOCH = 1767650400.0
BASE_DATE = (2026, 1, 5)
MEMORY_LIMIT_BYTES = 2 * 1024**3
LEGACY_TIMEOUT = 30.0
MAX_SLEEPS = 2000
PAYLOAD_FILE = "_cli_roteiro.json"
HEADER = ["Caminho", "Status", "Job ID"]
SHEET_ID = "ID-FALSO-CLI-0123456789-abcdefghijklmnop"
P5_PASSWORD = "senha-p5-sintetica"
SSH_PASSWORD = "senha-ssh-sintetica"
MASK = "***"
RETURNED = "retornou"
END_OF_SCRIPT = "fim-do-roteiro"
STAMP = "<DATA>"
CONFIG_MARK = "<CONFIG>"
STAMP_RE = re.compile(r"\d{2}-\d{2}-\d{4} - \d{2}-\d{2}-\d{2} -> ")
DEBUG_LINE_RE = re.compile(re.escape(STAMP) + r" -> \[DEBUG\] [^\n]*\n")
# Linhas de log que só o app novo tem em nível INFO ou acima (cabeçalho da sessão): saem da comparação.
NEW_ONLY_CODES = ("APP-START", "CONFIG-LOADED", "CONFIG-MISSING")
NEW_ONLY_RE = re.compile(
    re.escape(STAMP) + r" -> \[[A-Z]+\] [^\n]*\[DEV: code=(?:" + "|".join(NEW_ONLY_CODES) + r")[ \]][^\n]*\n"
)
CODE_ONLY_RE = re.compile(r" \| \[DEV: code=[A-Z0-9]+(?:-[A-Z0-9]+)*\](?=\n)")
CODE_PREFIX_RE = re.compile(r"\[DEV: code=[A-Z0-9]+(?:-[A-Z0-9]+)* \| ")
LEGACY_ARGS = ("cli", "live", "dryrun", "dryrun_sheet", "ignore_schedule", "scan", "auto_add")

CONFIG_INI = (
    "[P5]\nip = 203.0.113.9\nuser = operador\npassword = " + P5_PASSWORD + "\nvolume = /Volumes/acervo\n"
    "use_ssh = false\nssh_password = " + SSH_PASSWORD + "\n\n"
    "[GoogleSheets]\nID = " + SHEET_ID + "\nPage = Aba de teste\nprocessar_Logado = false\n\n"
    "[General]\ndebug = false\n\n"
    "[Scheduler]\nscheduler_enabled = {scheduler}\nscheduler_start = {start}\nscheduler_end = {end}\n"
)

LEGACY_SNIPPET = """\
import importlib.util as _util
_spec = _util.spec_from_file_location("cli_support", {support!r})
_support = _util.module_from_spec(_spec)
_sys.modules["cli_support"] = _support
_spec.loader.exec_module(_support)
golden_emit(_support.{function}({payload!r}))
"""


class EndOfScript(BaseException):
    """O roteiro acabou: interrompe, nos dois lados, o laço sem fim do fluxo com agendador."""


def config_text(scheduler: bool = False, start: str = "21:00", end: str = "06:00") -> str:
    """Devolve o config.ini sintético usado pelos dois lados (endereços e ID falsos)."""
    return CONFIG_INI.format(scheduler="true" if scheduler else "false", start=start, end=end)


def scenario(**changes: Any) -> dict[str, Any]:
    """Monta um roteiro com os padrões: simulação, planilha de uma linha e relógio parado ao meio-dia."""
    base: dict[str, Any] = {
        "argv": ["--cli"],
        "grid": [["Y:\\01_PROJETOS\\260105_ALFA", "Processar", ""]],
        "live": {},  # linha da planilha -> status que a releitura ao vivo devolve
        "read": "grid",  # "none" = a leitura devolve None
        "valid": True,
        "writer": "real",  # "real" = cliente P5 de verdade (só em simulação) | "scripted"
        "connection": True,
        "items": {},  # nº da submissão -> {"tape": [ok, msg], "submit": [ok, valor], "monitor": {...}}
        "start": "12:00:00",
        "time_step": 0.0,
        "end_at_sleep": 0,
        "raise_at_row": 0,  # linha da planilha em que a releitura ao vivo levanta exceção
        "events": None,  # sequência fixa de eventos no lugar do fluxo
        "results": None,  # resultados fixos da varredura
        "append": [True, 0, "ok"],
        "scheduler": [False, "21:00", "06:00"],
        "no_terminal": False,  # True = sys.stdout é None (executável de janela, sem terminal)
    }
    base.update(changes)
    return base


# ---------------------------------------------------------------- peças comuns aos dois lados


class FakeClock:
    """Relógio do roteiro: serve de `time` e de `datetime` ao legado e de `Clock` ao app novo."""

    def __init__(self, data: dict[str, Any]) -> None:
        """Começa na hora do roteiro; cada leitura de time() anda `time_step` segundos."""
        hour, minute, second = (int(part) for part in data["start"].split(":"))
        self.base = dt.datetime(*BASE_DATE, hour, minute, second)
        self.step = float(data["time_step"])
        self.end_at_sleep = int(data["end_at_sleep"])
        self.t = 0.0
        self.sleeps: list[float] = []

    def now(self) -> dt.datetime:
        """Equivale a datetime.now()."""
        return self.base + dt.timedelta(seconds=self.t)

    def time(self) -> float:
        """Equivale a time.time(); cada leitura avança `time_step` segundos."""
        value = EPOCH + self.t
        self.t += self.step
        return value

    def sleep(self, seconds: float, stop: Any = None) -> bool:
        """Equivale a time.sleep(): anota a espera, encerra o roteiro na espera combinada ou anda a hora."""
        self.sleeps.append(seconds)
        if len(self.sleeps) == self.end_at_sleep or len(self.sleeps) > MAX_SLEEPS:
            raise EndOfScript("roteiro encerrado na espera " + str(len(self.sleeps)))
        if stop is not None and stop.requested:
            return False
        self.t += seconds
        return True


class FakeState:
    """Estado SSH falso com .value e .name, como o Enum SSHState."""

    value = "Desconectado"
    name = "DISCONNECTED"


class World:
    """O mundo de um roteiro: a grade da planilha falsa, o relógio e o que foi chamado."""

    def __init__(self, data: dict[str, Any]) -> None:
        """Copia a grade do roteiro e zera as contagens."""
        self.data = data
        self.grid = copy.deepcopy(data["grid"])
        self.clock = FakeClock(data)
        self.calls: list[list[Any]] = []
        self.submissions = 0

    def note(self, *entry: Any) -> None:
        """Anota uma chamada feita a um dublê."""
        self.calls.append(list(entry))


class FakeSheet:
    """Planilha falsa: responde pela grade do roteiro e anota cada escrita."""

    def __init__(self, world: World, *args: Any, **kwargs: Any) -> None:
        """Anota os três valores de criação (ID, aba e credenciais), venham por posição ou por nome."""
        self.world = world
        self.read_only = False
        names = ("spreadsheet_id", "page_name", "credentials_path")
        values = [kwargs.get(name, args[i] if i < len(args) else None) for i, name in enumerate(names)]
        world.note("reader.new", *values)

    def read_data(self) -> Any:
        """Devolve a grade como DataFrame (ou None, se o roteiro mandar)."""
        self.world.note("reader.read_data")
        if self.world.data["read"] == "none":
            return None
        import pandas

        return pandas.DataFrame([list(row) for row in self.world.grid], columns=HEADER)

    def validate_data(self, df: Any) -> bool:
        """Devolve a validade combinada no roteiro."""
        return bool(self.world.data["valid"])

    def get_status_of_row(self, row_number: int) -> Any:
        """Devolve o status ao vivo da linha: o do roteiro, se houver; senão o da grade."""
        self.world.note("reader.get_status_of_row", row_number)
        if self.world.data["raise_at_row"] == row_number:
            raise RuntimeError("falha sintética da planilha")
        live = self.world.data["live"].get(str(row_number))
        return live if live is not None else self.world.grid[row_number - 2][1]

    def update_status(self, folder_path: str, status: str, row_number: Any = None) -> bool:
        """Grava o status na grade falsa."""
        self.world.note("reader.update_status", folder_path, status, row_number)
        self.world.grid[row_number - 2][1] = status
        return True

    def update_job_id(self, job_id: str, row_number: int) -> bool:
        """Grava o Job ID na grade falsa."""
        self.world.note("reader.update_job_id", job_id, row_number)
        self.world.grid[row_number - 2][2] = job_id
        return True

    def append_autologagem_rows(self, items: list) -> tuple:
        """Anota a inclusão automática e devolve a resposta do roteiro."""
        self.world.note("reader.append", [item["local_path"] for item in items])
        return tuple(self.world.data["append"])


class FakeWriter:
    """Cliente P5 roteirizado (modo real sem P5): responde pelo roteiro, item a item."""

    def __init__(self, world: World, *args: Any, **kwargs: Any) -> None:
        """Anota como foi criado (dry_run por posição ou por nome)."""
        self.world = world
        self.ssh_state = FakeState()
        self.last_job_id_inferred = False
        self.deps = kwargs.get("deps")
        self.config = kwargs.get("p5_config", args[0] if args else None)
        self.dry_run = kwargs.get("dry_run", args[1] if len(args) > 1 else False)
        world.note("writer.new", sorted(self.config or {}), self.dry_run)

    def _item(self) -> dict[str, Any]:
        """Devolve o roteiro do item em andamento."""
        return self.world.data["items"].get(str(self.world.submissions), {})

    def check_connection(self) -> bool:
        """Devolve a conexão combinada no roteiro."""
        return bool(self.world.data["connection"])

    def convert_path(self, local_path: str) -> str:
        """Converte o caminho de forma determinística (a conversão real é provada no golden do P5)."""
        return "/Volumes/acervo/" + local_path.replace("\\", "/").split(":", 1)[-1].lstrip("/")

    def check_tape_space(self, plan_id: str, required_bytes: int) -> tuple:
        """Aprova a fita, salvo roteiro [ok, mensagem]; conta o item."""
        self.world.submissions += 1
        return tuple(self._item().get("tape", [True, "Pool sintético com espaço livre"]))

    def archive_folder(self, plan_id: str, client_name: str, p5_path: str) -> tuple:
        """Devolve um Job ID sintético, salvo roteiro [ok, valor]."""
        self.world.note("writer.archive_folder", plan_id, client_name, p5_path)
        self.last_job_id_inferred = bool(self._item().get("inferred", False))
        return tuple(self._item().get("submit", [True, "7000" + str(self.world.submissions)]))

    def monitor_job(self, *args: Any, **kwargs: Any) -> tuple:
        """Entrega os progressos do roteiro ao callback e devolve o resultado combinado."""
        shaped = self._item().get("monitor", {})
        job_id = kwargs.get("job_id", args[0] if args else None)
        callback = kwargs.get("progress_callback", args[5] if len(args) > 5 else None)
        default = [{"status": "running", "pct": 50, "elapsed": 30, "eta": 30, "speed": 118.25}]
        for payload in shaped.get("progress", default):
            callback(dict(payload, job_id=job_id))
        return tuple(shaped.get("result", [True, "Concluido"]))

    def close(self) -> None:
        """Anota o fechamento."""
        self.world.note("writer.close")


class FakeScanner:
    """Varredura com resultados fixos: prova a tabela do --scan sem depender do disco nem do P5."""

    def __init__(self, world: World, *args: Any, **kwargs: Any) -> None:
        """Anota o dry_run recebido e se veio um cliente P5."""
        self.world = world
        writer = kwargs.get("writer", args[0] if args else None)
        dry_run = kwargs.get("dry_run", args[1] if len(args) > 1 else False)
        world.note("scanner.new", getattr(writer, "dry_run", None), dry_run)

    def scan_and_compare(self, text_input: str, df_sheet: Any = None, **kwargs: Any) -> list:
        """Devolve os resultados do roteiro (ou levanta a exceção combinada)."""
        self.world.note("scanner.scan", text_input, df_sheet is not None, sorted(kwargs))
        results = self.world.data["results"]
        if isinstance(results, str):
            raise RuntimeError(results)
        return copy.deepcopy(results)


def simple_calls(world: World) -> list[list[Any]]:
    """Devolve as chamadas anotadas, já em forma de JSON."""
    return json.loads(json.dumps(world.calls, default=str))


# ---------------------------------------------------------------- lado do legado (dentro do sandbox)


def limit_memory() -> None:
    """Põe um teto de 2 GB de memória no subprocesso do legado, onde o sistema permite."""
    try:
        import resource
    except ImportError:
        return
    try:
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY_LIMIT_BYTES, MEMORY_LIMIT_BYTES))
    except (ValueError, OSError):
        return


class Legacy:
    """Os módulos do legado importados no sandbox e o que precisa ser reposto entre roteiros."""

    def __init__(self) -> None:
        """Importa main.py (e o que ele importa) e guarda as funções e classes originais."""
        import config as legacy_config
        import logger as legacy_logger
        import lto_writer as legacy_lto
        import main as legacy_main
        import scanner as legacy_scanner

        self.config = legacy_config
        self.logger = legacy_logger
        self.lto = legacy_lto
        self.main = legacy_main
        self.scanner = legacy_scanner
        self.originals = {
            (legacy_main, name): getattr(legacy_main, name)
            for name in ("run_backup_flow", "SpreadsheetReader", "LTOWriter", "time", "datetime")
        }
        self.originals[(legacy_lto, "time")] = legacy_lto.time
        self.originals[(legacy_lto, "datetime")] = legacy_lto.datetime
        self.originals[(legacy_scanner, "FolderScanner")] = legacy_scanner.FolderScanner
        self.gui_calls = 0
        fake_gui = types.ModuleType("gui")
        fake_gui.run_gui = self.run_gui  # type: ignore[attr-defined]
        sys.modules["gui"] = fake_gui

    def run_gui(self) -> None:
        """Fica no lugar de gui.run_gui: só conta a chamada."""
        self.gui_calls += 1

    def reset(self) -> None:
        """Repõe tudo o que um roteiro trocou."""
        for (module, name), value in self.originals.items():
            setattr(module, name, value)
        self.gui_calls = 0

    def install(self, world: World) -> None:
        """Liga o roteiro ao legado: relógio, planilha falsa, cliente P5 e, se pedido, varredura fixa."""
        self.reset()
        data, clock = world.data, world.clock
        enabled, start, end = data["scheduler"]
        self.config.SCHEDULER_ENABLED, self.config.SCHEDULER_START, self.config.SCHEDULER_END = (
            enabled,
            start,
            end,
        )
        self.main.time = self.main.datetime = self.lto.time = self.lto.datetime = clock
        self.main.SpreadsheetReader = lambda *args, **kwargs: FakeSheet(world, *args, **kwargs)
        if data["writer"] == "scripted":
            self.main.LTOWriter = lambda *args, **kwargs: FakeWriter(world, *args, **kwargs)
        if data["results"] is not None:
            self.scanner.FolderScanner = lambda *args, **kwargs: FakeScanner(world, *args, **kwargs)
        if data["events"] is not None:
            self.main.run_backup_flow = LegacyFeeder(self, world)

    def run_main(self, argv: list[str], no_terminal: bool = False) -> dict[str, Any]:
        """Roda main() com os argumentos dados e devolve código de saída, desfecho e texto do terminal."""
        out, err = io.StringIO(), io.StringIO()
        saved = (sys.argv, sys.stdout, sys.stderr)
        sys.argv, sys.stdout, sys.stderr = ["main.py", *argv], None if no_terminal else out, err
        code, ended = 0, RETURNED
        try:
            self.main.main()
        except SystemExit as exc:
            code, ended = exc.code if isinstance(exc.code, int) else 1, "SystemExit"
        except EndOfScript:
            ended = END_OF_SCRIPT
        except KeyboardInterrupt:  # o Python mostraria o traceback e sairia como "morto por SIGINT" (130)
            code, ended = 130, "KeyboardInterrupt"
        except Exception as exc:  # o Python mostraria o traceback e sairia com 1
            code, ended = 1, f"{type(exc).__name__}: {exc}"
        finally:
            sys.argv, sys.stdout, sys.stderr = saved
        report = {"exit": code, "ended": ended, "out": out.getvalue(), "gui": self.gui_calls}
        return dict(report, err=err.getvalue())


class LegacyFeeder:
    """Fica no lugar de run_backup_flow do legado: entrega ao callback a sequência fixa do roteiro."""

    def __init__(self, legacy: Legacy, world: World) -> None:
        """Guarda os módulos do legado e o mundo do roteiro."""
        self.legacy = legacy
        self.world = world

    def __call__(self, **kwargs: Any) -> None:
        """Percorre a sequência: evento comum, linha de log ("@LOG") ou leitura local real ("@LOCAL")."""
        callback = kwargs["event_callback"]
        for kind, *rest in self.world.data["events"]:
            if kind == "@LOG":
                level, msg, dev = rest
                self.legacy.logger.logger.log(msg, dev, level=level)
            elif kind == "@LOCAL":
                path, dry_run = rest
                self.legacy.main.get_local_folder_info(
                    path, dry_run, lambda files, size: callback("SCANNING", {"files": files, "size": size})
                )
            elif kind == "@RAISE":
                raise RuntimeError(rest[0])
            elif kind == "@INTERRUPT":
                raise KeyboardInterrupt
            else:
                callback(kind, rest[0])


class LegacyTruth:
    """Gravadores postos no lugar das peças do legado para medir a tabela-verdade de main()."""

    def __init__(self, legacy: Legacy) -> None:
        """Troca run_backup_flow, SpreadsheetReader, LTOWriter e FolderScanner por gravadores."""
        self.legacy = legacy
        self.seen: dict[str, Any] = {}
        legacy.reset()
        legacy.main.run_backup_flow = self.flow
        legacy.main.SpreadsheetReader = lambda *args, **kwargs: TruthReader(self.seen)
        legacy.main.LTOWriter = lambda *args, **kwargs: TruthWriter(self.seen, *args, **kwargs)
        legacy.scanner.FolderScanner = lambda *args, **kwargs: TruthScanner(self.seen, *args, **kwargs)

    def flow(self, *args: Any, **kwargs: Any) -> None:
        """Fica no lugar de run_backup_flow: anota os três valores do modo."""
        note_flow(self.seen, args, kwargs)

    def measure(self, argv: list[str]) -> dict[str, Any]:
        """Roda main() com os argumentos e devolve o que rodou e com quais valores."""
        self.seen.clear()
        self.legacy.gui_calls = 0
        result = self.legacy.run_main(argv)
        return dict(outcome(self.seen, result["exit"], bool(result["gui"])), err=result["err"])


def note_flow(seen: dict[str, Any], args: tuple, kwargs: dict[str, Any]) -> None:
    """Anota dry_run, sheet_write e ignore_schedule de uma chamada a run_backup_flow."""
    names = ("dry_run", "event_callback", "sheet_write", "ignore_schedule")
    values = {name: kwargs.get(name, args[i] if i < len(args) else None) for i, name in enumerate(names)}
    seen["flow"] = {name: values[name] for name in ("dry_run", "sheet_write", "ignore_schedule")}
    seen["flow"]["callback"] = callable(values["event_callback"])


class TruthReader:
    """Leitor da planilha da tabela-verdade: anota a leitura e a inclusão automática."""

    def __init__(self, seen: dict[str, Any]) -> None:
        """Conta o leitor criado."""
        self.seen = seen
        seen["readers"] = seen.get("readers", 0) + 1

    def read_data(self) -> None:
        """Anota a leitura e devolve None (a varredura falsa não usa a planilha)."""
        self.seen["read_data"] = self.seen.get("read_data", 0) + 1

    def append_autologagem_rows(self, items: list) -> tuple:
        """Anota quantas pastas foram incluídas."""
        self.seen["appended"] = len(items)
        return True, len(items), "ok"


class TruthWriter:
    """Cliente P5 da tabela-verdade: anota o dry_run recebido e o fechamento."""

    def __init__(self, seen: dict[str, Any], *args: Any, **kwargs: Any) -> None:
        """Anota o dry_run (por posição ou por nome) e as chaves do p5_config."""
        self.seen = seen
        self.dry_run = kwargs.get("dry_run", args[1] if len(args) > 1 else False)
        config = kwargs.get("p5_config", args[0] if args else {})
        seen["writer_dry_run"] = self.dry_run
        seen["p5_keys"] = list(config)

    def close(self) -> None:
        """Anota o fechamento."""
        self.seen["writer_closed"] = True


class TruthScanner:
    """Varredura da tabela-verdade: anota o dry_run e devolve duas pastas, uma marcada."""

    def __init__(self, seen: dict[str, Any], *args: Any, **kwargs: Any) -> None:
        """Anota o dry_run (por posição ou por nome) e se o cliente P5 recebido é o criado antes."""
        self.seen = seen
        writer = kwargs.get("writer", args[0] if args else None)
        seen["scanner_dry_run"] = kwargs.get("dry_run", args[1] if len(args) > 1 else False)
        seen["scanner_has_writer"] = isinstance(writer, TruthWriter)

    def scan_and_compare(self, text_input: str, df_sheet: Any = None, **kwargs: Any) -> list:
        """Anota o texto varrido; "SEM-MARCADAS" no texto devolve só pastas não marcadas."""
        self.seen["scan_text"] = text_input
        marked = "SEM-MARCADAS" not in text_input
        row = {"p5_status_str": "Não Logado", "sheet_status": "Não Cadastrado", "size_gb": 1.5}
        return [
            dict(row, local_path="Y:\\A\\260105_UM", selected=marked),
            dict(row, local_path="Y:\\A\\260105_DOIS", selected=False),
        ]


def outcome(seen: dict[str, Any], exit_code: int, gui: bool) -> dict[str, Any]:
    """Resume o que rodou: fluxo, varredura, interface ou nada, com os valores de cada um."""
    ran = "scan" if "scan_text" in seen else "flow" if "flow" in seen else "gui" if gui else "none"
    scan = None
    if ran == "scan":
        scan = {
            "text": seen["scan_text"],
            "writer_dry_run": seen.get("writer_dry_run"),
            "scanner_dry_run": seen.get("scanner_dry_run"),
            "scanner_has_writer": seen.get("scanner_has_writer"),
            "auto_add": "appended" in seen,
            "appended": seen.get("appended", 0),
            "writer_closed": seen.get("writer_closed", False),
            "readers": seen.get("readers", 0),
            "read_data": seen.get("read_data", 0),
            "p5_keys": seen.get("p5_keys"),
        }
    return {"exit": exit_code, "ran": ran, "flow": seen.get("flow"), "scan": scan}


def legacy_truth_table(payload_file: str) -> dict[str, Any]:
    """Mede a tabela-verdade de main() do legado para cada lista de argumentos do arquivo."""
    limit_memory()
    with open(payload_file, encoding="utf-8") as handle:
        cases = json.load(handle)
    truth = LegacyTruth(Legacy())
    return {name: truth.measure(argv) for name, argv in cases.items()}


def legacy_terminal(payload_file: str) -> dict[str, Any]:
    """Roda main() do legado para cada roteiro do arquivo e devolve o terminal de cada um."""
    limit_memory()
    with open(payload_file, encoding="utf-8") as handle:
        scenarios = json.load(handle)
    legacy = Legacy()
    reports: dict[str, Any] = {}
    for name, data in scenarios.items():
        world = World(data)
        legacy.install(world)
        report = legacy.run_main(data["argv"], data["no_terminal"])
        report.update(calls=simple_calls(world), grid=world.grid, sleeps=world.clock.sleeps)
        report["config_path"] = str(legacy.config.CONFIG_INI_PATH)
        reports[name] = report
    legacy.reset()
    return reports


def run_legacy(sandbox: Any, function: str, payload: Any, full: bool = False) -> Any:
    """Grava o roteiro em arquivo e roda `function` deste módulo no subprocesso do harness (até 30 s)."""
    target = sandbox.root / PAYLOAD_FILE
    target.write_text(json.dumps(payload, ensure_ascii=True), encoding="utf-8")
    snippet = LEGACY_SNIPPET.format(support=str(SUPPORT_FILE), function=function, payload=str(target))
    result = sandbox.run(snippet, timeout=LEGACY_TIMEOUT)
    return result if full else result.value


# ---------------------------------------------------------------- lado do app novo (no pytest)


class NewFeeder:
    """Fica no lugar de run_backup_flow do app novo: entrega ao callback a sequência fixa do roteiro."""

    def __init__(self, world: World) -> None:
        """Guarda o mundo do roteiro."""
        self.world = world

    def __call__(self, **kwargs: Any) -> None:
        """Percorre a sequência: evento comum, linha de log ("@LOG") ou leitura local real ("@LOCAL")."""
        from storio_archiver.archive.flowlog import inherited
        from storio_archiver.logs.api import get_logger

        callback, deps = kwargs["event_callback"], kwargs["deps"]
        for kind, *rest in self.world.data["events"]:
            if kind == "@LOG":
                level, msg, dev = rest
                inherited(get_logger("flow"), level, msg, dev)
            elif kind == "@LOCAL":
                path, dry_run = rest
                deps.local_info(
                    path, dry_run, lambda files, size: callback("SCANNING", {"files": files, "size": size})
                )
            elif kind == "@RAISE":
                raise RuntimeError(rest[0])
            elif kind == "@INTERRUPT":
                raise KeyboardInterrupt
            else:
                callback(kind, rest[0])


class NewSide:
    """Monta o app novo para um roteiro: pasta de dados sintética, relógio falso e dublês nas fábricas."""

    def __init__(self, monkeypatch: Any, data_dir: Path) -> None:
        """Aponta a pasta de dados (STORIO_ARCHIVER_HOME) para a pasta do teste."""
        self.monkeypatch = monkeypatch
        self.data_dir = data_dir
        data_dir.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv("STORIO_ARCHIVER_HOME", str(data_dir))
        for name in (
            "NSDCHAT_PATH",
            "GOOGLE_APPLICATION_CREDENTIALS",
            "LTO_WRITE_SPEED_MB",
            "LTO_FILE_OVERHEAD",
        ):
            monkeypatch.delenv(name, raising=False)
        self.runtimes: list[Any] = []

    def write_config(self, data: dict[str, Any]) -> None:
        """Grava o config.ini do roteiro na pasta de dados."""
        enabled, start, end = data["scheduler"]
        text = config_text(enabled, start, end)
        (self.data_dir / "config.ini").write_bytes(text.encode("utf-8"))

    def install(self, world: World) -> None:
        """Troca o relógio do runtime e as classes criadas pelas fábricas pelos dublês do roteiro."""
        from storio_archiver.app import bootstrap, cli, cli_modes, factories
        from storio_archiver.archive import factories as archive_factories

        data, runtimes = world.data, self.runtimes

        def build(*args: Any, **kwargs: Any) -> Any:
            runtime = bootstrap.build_runtime(*args, **kwargs)
            runtime.clock = world.clock
            runtimes.append(runtime)
            return runtime

        self.write_config(data)
        self.monkeypatch.setattr(cli, "build_runtime", build)
        sheet = lambda *args, **kwargs: FakeSheet(world, *args, **kwargs)  # noqa: E731
        self.monkeypatch.setattr(archive_factories, "SheetClient", sheet)
        if data["writer"] == "scripted":
            writer = lambda *args, **kwargs: FakeWriter(world, *args, **kwargs)  # noqa: E731
            self.monkeypatch.setattr(archive_factories, "P5Client", writer)
        if data["results"] is not None:
            scanner = lambda *args, **kwargs: FakeScanner(world, *args, **kwargs)  # noqa: E731
            self.monkeypatch.setattr(factories, "FolderScanner", scanner)
        if data["events"] is not None:
            self.monkeypatch.setattr(cli_modes, "run_backup_flow", NewFeeder(world))

    def run_main(self, argv: list[str], capsys: Any, no_terminal: bool = False) -> dict[str, Any]:
        """Roda cli.main() com os argumentos dados e devolve código de saída, desfecho e terminal."""
        from storio_archiver.app import cli

        capsys.readouterr()
        code, ended = 0, RETURNED
        saved = sys.stdout
        if no_terminal:
            sys.stdout = None  # type: ignore[assignment]
        try:
            code = cli.main(list(argv))
        except SystemExit as exc:
            code, ended = exc.code if isinstance(exc.code, int) else 1, "SystemExit"
        except EndOfScript:
            ended = END_OF_SCRIPT
        finally:
            sys.stdout = saved
        captured = capsys.readouterr()
        return {"exit": code, "ended": ended, "out": captured.out, "err": captured.err}

    def terminal(self, data: dict[str, Any], capsys: Any) -> dict[str, Any]:
        """Roda um roteiro de terminal no app novo e devolve o mesmo relato que `legacy_terminal`."""
        world = World(data)
        self.install(world)
        report = self.run_main(data["argv"], capsys, data["no_terminal"])
        report.update(calls=simple_calls(world), grid=world.grid, sleeps=world.clock.sleeps)
        report["config_path"] = str(self.data_dir / "config.ini")
        report["world"] = world
        return report


class NewTruth:
    """Gravadores postos no lugar das peças do app novo para medir a tabela-verdade de cli.main()."""

    def __init__(self, side: NewSide) -> None:
        """Troca run_backup_flow, SheetClient, P5Client, FolderScanner e a interface por gravadores."""
        from storio_archiver.app import cli, cli_modes, factories
        from storio_archiver.archive import factories as archive_factories

        self.side = side
        self.seen: dict[str, Any] = {}
        self.gui = 0
        seen, patch = self.seen, side.monkeypatch
        side.write_config(scenario())
        patch.setattr(cli_modes, "run_backup_flow", self.flow)
        patch.setattr(cli, "run_interface", self.interface)
        patch.setattr(archive_factories, "SheetClient", lambda *args, **kwargs: TruthReader(seen))
        patch.setattr(
            archive_factories, "P5Client", lambda *args, **kwargs: TruthWriter(seen, *args, **kwargs)
        )
        patch.setattr(factories, "FolderScanner", lambda *args, **kwargs: TruthScanner(seen, *args, **kwargs))

    def flow(self, *args: Any, **kwargs: Any) -> None:
        """Fica no lugar de run_backup_flow: anota os três valores do modo."""
        note_flow(self.seen, args, kwargs)

    def interface(self, args: Any, raw: list[str]) -> int:
        """Fica no lugar de run_interface (janela ou servidor): só conta a chamada."""
        self.gui += 1
        return 0

    def measure(self, argv: list[str], capsys: Any) -> dict[str, Any]:
        """Roda cli.main() com os argumentos e devolve o que rodou e com quais valores."""
        self.seen.clear()
        self.gui = 0
        result = self.side.run_main(argv, capsys)
        return dict(outcome(self.seen, result["exit"], bool(self.gui)), err=result["err"])


# ---------------------------------------------------------------- comparação do terminal


def mask_secrets(text: str) -> str:
    """Aplica ao texto do legado a máscara que o app novo aplica: senhas e ID da planilha (4 primeiros)."""
    for secret in (P5_PASSWORD, SSH_PASSWORD):
        text = text.replace(secret, MASK)
    return text.replace(SHEET_ID, SHEET_ID[:4] + MASK)


def normalize_legacy(report: dict[str, Any]) -> str:
    """Normaliza o terminal do legado: data e hora, caminho do config, segredos e linhas DEBUG."""
    text = STAMP_RE.sub(STAMP + " -> ", report["out"])
    text = text.replace(report["config_path"], CONFIG_MARK)
    return DEBUG_LINE_RE.sub("", mask_secrets(text))  # diferença declarada: DEBUG não vai ao terminal


def normalize_new(report: dict[str, Any]) -> str:
    """Normaliza o terminal do app novo: data e hora, caminho do config, cabeçalho da sessão e códigos."""
    text = STAMP_RE.sub(STAMP + " -> ", report["out"])
    text = NEW_ONLY_RE.sub("", text)
    text = text.replace(report["config_path"], CONFIG_MARK)
    return CODE_PREFIX_RE.sub("[DEV: ", CODE_ONLY_RE.sub("", text))


def first_text_difference(legacy: str, new: str) -> str:
    """Devolve a primeira linha em que os dois terminais diferem (vazio se são iguais)."""
    if legacy == new:
        return ""
    left, right = legacy.split("\n"), new.split("\n")
    for index, (old, fresh) in enumerate(zip(left, right, strict=False)):
        if old != fresh:
            return f"linha {index + 1}:\n  legado: {old!r}\n  novo:   {fresh!r}"
    longer, side = (left, "legado") if len(left) > len(right) else (right, "novo")
    return f"só o {side} tem a linha {min(len(left), len(right)) + 1}: {longer[min(len(left), len(right))]!r}"


def assert_same_terminal(name: str, legacy: dict[str, Any], new: dict[str, Any]) -> None:
    """Falha se o terminal, o desfecho, as esperas ou as chamadas aos dublês diferirem entre os lados."""
    difference = first_text_difference(normalize_legacy(legacy), normalize_new(new))
    assert not difference, f"roteiro {name!r}: o terminal diverge na {difference}"
    for key in ("ended", "exit", "sleeps", "calls", "grid"):
        assert legacy[key] == new[key], f"roteiro {name!r}: {key} diverge: {legacy[key]!r} x {new[key]!r}"

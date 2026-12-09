"""Apoio do golden do fluxo de gravação: o MESMO roteiro roda no legado (main.py) e no app novo (archive/).

Este arquivo só usa a biblioteca padrão ao ser importado, porque ele é carregado de duas formas:

- pelo pytest, como `golden.archive_support` (lado do app novo: `run_new`, em processo);
- dentro do subprocesso isolado do harness, pelo caminho do arquivo (lado do legado: `legacy_*`).

O "mundo" (`World`) de um cenário guarda UMA lista ordenada com tudo o que o fluxo fez: cada evento
entregue ao callback (tipo, payload e ordem das chaves), cada leitor e cada cliente P5 criados, cada
chamada a eles (método, argumentos posicionais e nomeados), cada espera pedida ao relógio, cada leitura
da hora e cada linha de log que o legado já gravava (nível, mensagem simples e detalhe).

- Relógio falso: `time.sleep`/`time.time`/`datetime.now` do legado e o `Clock` do app novo são o mesmo
  objeto; a hora começa em `start` e anda com as esperas (e com a duração roteirizada do monitor).
- Leitor e cliente P5: gravadores roteirizados (`ScriptedReader`, `ScriptedWriter`) ou, com
  `writer="real"`, o LTOWriter/P5Client de verdade em simulação, atrás de um procurador que grava.
- Leitura local: roteirizada (`local="scripted"`) ou a função de verdade sobre uma pasta do teste.
- Gatilhos (`triggers`): no N-ésimo evento, espera ou chamada, mudam a configuração (nos dois lados),
  editam a planilha falsa, levantam exceção ou pedem a parada (só o app novo tem parada).
- O fluxo com agendador não termina sozinho: o roteiro levanta `EndOfScript` na N-ésima espera
  (`end_at_sleep`), igual nos dois lados, e a comparação vai até ali.
"""

from __future__ import annotations

import builtins
import copy
import datetime as dt
import json
import ntpath
import re
from pathlib import Path
from typing import Any

SUPPORT_FILE = Path(__file__).resolve()
EPOCH = 1767650400.0
BASE_DATE = (2026, 1, 5)
MAX_SLEEPS = 400
MAX_ENTRIES = 60000
MEMORY_LIMIT_BYTES = 2 * 1024**3
LEGACY_TIMEOUT = 30.0
DEFAULT = "<padrão>"
CALLBACK = "<callback>"
MASK = "***"
END_OF_SCRIPT = "fim-do-roteiro"
RETURNED = "retornou"
CONFIG_PATH = "C:\\Storio\\dados\\config.ini"
HEADER = ["Caminho", "Status", "Job ID"]
SCENARIOS_FILE = "_archive_cenarios.json"
P5_PASSWORD = "senha-p5-sintetica"
SSH_PASSWORD = "senha-ssh-sintetica"
SHEET_ID = "ID-FALSO-PLANILHA-0123456789-abcdefghij"

# Configuração base (nomes dos campos de Settings); só valores sintéticos.
BASE_CONFIG: dict[str, Any] = {
    "p5_ip": "203.0.113.9",
    "p5_user": "operador",
    "p5_password": P5_PASSWORD,
    "p5_volume": "/Volumes/acervo",
    "nsdchat_path": "",
    "use_ssh": False,
    "ssh_host": "203.0.113.20",
    "ssh_port": 22,
    "ssh_user": "suporte",
    "ssh_password": SSH_PASSWORD,
    "ssh_key_path": "",
    "ssh_use_sudo": False,
    "ssh_use_awsock": True,
    "ssh_nsdchat_path": "/usr/local/aw/bin/nsdchat",
    "spreadsheet_id": SHEET_ID,
    "spreadsheet_page": "Aba de teste",
    "google_creds_path": None,
    "processar_logado": False,
    "scheduler_enabled": False,
    "scheduler_start": "21:00",
    "scheduler_end": "06:00",
    "lto_write_speed_mb": 120.0,
    "lto_file_overhead": 0.05,
}
# Campo de Settings -> global do config.py do legado.
LEGACY_NAMES: dict[str, str] = {
    "p5_ip": "P5_IP",
    "p5_user": "P5_USER",
    "p5_password": "P5_PASSWORD",
    "p5_volume": "P5_VOLUME",
    "nsdchat_path": "NSDCHAT_PATH",
    "use_ssh": "USE_SSH",
    "ssh_host": "SSH_HOST",
    "ssh_port": "SSH_PORT",
    "ssh_user": "SSH_USER",
    "ssh_password": "SSH_PASSWORD",
    "ssh_key_path": "SSH_KEY_PATH",
    "ssh_use_sudo": "SSH_USE_SUDO",
    "ssh_use_awsock": "SSH_USE_AWSOCK",
    "ssh_nsdchat_path": "SSH_NSDCHAT_PATH",
    "spreadsheet_id": "SPREADSHEET_ID",
    "spreadsheet_page": "SPREADSHEET_PAGE",
    "google_creds_path": "GOOGLE_CREDS_PATH",
    "processar_logado": "PROCESSAR_LOGADO",
    "scheduler_enabled": "SCHEDULER_ENABLED",
    "scheduler_start": "SCHEDULER_START",
    "scheduler_end": "SCHEDULER_END",
    "lto_write_speed_mb": "LTO_WRITE_SPEED_MB",
    "lto_file_overhead": "LTO_FILE_OVERHEAD",
}
# Chaves que só existem no app novo (o legado tem os valores fixos no código).
NEW_ONLY_KEYS = ("p5_plan_id", "p5_client")
TRACKER_FIELDS = (
    "current_action",
    "active_job_id",
    "active_job_info",
    "last_commands",
    "last_command_time",
    "last_output",
    "last_status",
    "history",
)

LEGACY_SNIPPET = """\
import importlib.util as _util
_spec = _util.spec_from_file_location("archive_support", {support!r})
_support = _util.module_from_spec(_spec)
_sys.modules["archive_support"] = _support
_spec.loader.exec_module(_support)
golden_emit(_support.{function}({payload!r}))
"""


class EndOfScript(BaseException):
    """O roteiro acabou: interrompe, nos dois lados, o laço sem fim do fluxo com agendador."""


class Runaway(BaseException):
    """Trava de segurança: o cenário passou do limite de esperas ou de registros."""


class FakeState:
    """Estado SSH falso com .value e .name, como o Enum SSHState."""

    def __init__(self, value: str, name: str) -> None:
        """Guarda o texto e o nome do estado."""
        self.value = value
        self.name = name


def make_exception(spec: str) -> BaseException:
    """Transforma "NomeDaClasse: mensagem" em uma exceção embutida do Python."""
    name, _, message = spec.partition(": ")
    return getattr(builtins, name)(message)


def jsonable(value: Any) -> Any:
    """Copia o valor trocando o que não cabe em JSON (callbacks, tabelas, objetos) por um texto estável."""
    if isinstance(value, dict):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if hasattr(value, "columns") and hasattr(value, "shape"):
        return {"tabela": [len(value), [str(column) for column in value.columns]]}
    if callable(value):
        return CALLBACK
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def fake_convert(local_path: str) -> str:
    """Conversão de caminho do cliente P5 roteirizado (determinística; a real é provada no golden do P5)."""
    drive, rest = ntpath.splitdrive(local_path)
    return ("/Volumes/acervo" if drive else "") + rest.replace("\\", "/")


class FakeClock:
    """Relógio do cenário: serve de `time` e de `datetime` ao legado e de `Clock` ao app novo."""

    def __init__(self, world: World) -> None:
        """Liga o relógio ao mundo do cenário."""
        self.world = world

    def now(self) -> dt.datetime:
        """Equivale a datetime.now(): a hora de início mais o tempo que já passou."""
        self.world.add("now")
        return self.world.base + dt.timedelta(seconds=self.world.t)

    def time(self) -> float:
        """Equivale a time.time(); cada leitura avança `time_step` segundos (0 por padrão)."""
        world = self.world
        world.add("time")
        value = EPOCH + world.t
        world.t += world.data["time_step"]
        return value

    def sleep(self, seconds: float, stop: Any = None) -> bool:
        """Equivale a time.sleep(): grava a espera, dispara gatilhos, encerra o roteiro ou avança a hora."""
        world = self.world
        world.add("sleep", seconds)
        count = world.hit("sleep")
        if count == world.data["end_at_sleep"]:
            raise EndOfScript("roteiro encerrado na espera " + str(count))
        if count > MAX_SLEEPS:
            raise Runaway("esperas demais: " + str(count))
        if stop is not None and stop.requested:
            world.add("sleep.interrompida")
            return False
        world.t += seconds
        return True


class ScriptedReader:
    """Leitor da planilha roteirizado: grava cada chamada e responde pela grade falsa do cenário."""

    def __init__(self, world: World, args: list[Any]) -> None:
        """Numera o leitor (1, 2, ...) para provar que cada ciclo cria um novo."""
        self.world = world
        world.instances["reader"] += 1
        self.n = world.instances["reader"]
        world.add("new", "reader", self.n, jsonable(args))
        world.hit("new.reader")

    def _enter(self, method: str, args: tuple, kwargs: dict) -> Any:
        """Grava a chamada, dispara gatilhos e devolve a resposta roteirizada (ou DEFAULT)."""
        world = self.world
        world.add("reader", self.n, method, jsonable(args), jsonable(kwargs))
        world.hit("reader")
        return world.respond("reader." + method)

    def read_data(self, *args: Any, **kwargs: Any) -> Any:
        """Devolve a grade atual como DataFrame; "none" no roteiro devolve None."""
        response = self._enter("read_data", args, kwargs)
        if response == "none":
            return None
        import pandas

        shaped = response if isinstance(response, dict) else {}
        grid = shaped.get("grid", self.world.grid)
        frame = pandas.DataFrame([list(row) for row in grid], columns=shaped.get("header", self.world.header))
        if "index" in shaped:
            frame.index = shaped["index"]
        return frame

    def validate_data(self, *args: Any, **kwargs: Any) -> Any:
        """Devolve True, salvo resposta roteirizada."""
        response = self._enter("validate_data", args, kwargs)
        return True if response == DEFAULT else response

    def get_status_of_row(self, *args: Any, **kwargs: Any) -> Any:
        """Devolve o status atual da linha na grade falsa, salvo resposta roteirizada."""
        response = self._enter("get_status_of_row", args, kwargs)
        return self.world.live_status(args[0]) if response == DEFAULT else response

    def update_status(self, *args: Any, **kwargs: Any) -> Any:
        """Grava o status na grade falsa e devolve True, salvo resposta roteirizada."""
        response = self._enter("update_status", args, kwargs)
        done = True if response == DEFAULT else response
        if done:
            self.world.write_cell(args[2], 1, args[1])
        return done

    def update_job_id(self, *args: Any, **kwargs: Any) -> Any:
        """Grava o Job ID na grade falsa e devolve True, salvo resposta roteirizada."""
        response = self._enter("update_job_id", args, kwargs)
        done = True if response == DEFAULT else response
        if done:
            self.world.write_cell(args[1], 2, args[0])
        return done


class ScriptedWriter:
    """Cliente P5 roteirizado: grava cada chamada (método, argumentos) e responde pelo roteiro."""

    def __init__(self, world: World, p5_config: Any, dry_run: Any) -> None:
        """Numera o cliente (1, 2, ...) para provar que cada ciclo cria um novo."""
        self.world = world
        world.instances["writer"] += 1
        self.n = world.instances["writer"]
        self.ssh_state = FakeState(*world.data["ssh_state"])
        self.last_job_id_inferred = False
        world.add("new", "writer", self.n, jsonable(p5_config), dry_run)
        world.hit("new.writer")

    def _enter(self, method: str, args: tuple, kwargs: dict) -> Any:
        """Grava a chamada, dispara gatilhos e devolve a resposta roteirizada (ou DEFAULT)."""
        world = self.world
        world.add("writer", self.n, method, jsonable(args), jsonable(kwargs))
        world.hit("writer")
        return world.respond("writer." + method)

    def check_connection(self, *args: Any, **kwargs: Any) -> Any:
        """Devolve True, salvo resposta roteirizada."""
        response = self._enter("check_connection", args, kwargs)
        return True if response == DEFAULT else response

    def convert_path(self, *args: Any, **kwargs: Any) -> Any:
        """Converte o caminho de forma determinística, salvo resposta roteirizada."""
        response = self._enter("convert_path", args, kwargs)
        return fake_convert(args[0]) if response == DEFAULT else response

    def check_tape_space(self, *args: Any, **kwargs: Any) -> Any:
        """Aprova a fita, salvo resposta roteirizada [ok, mensagem]."""
        response = self._enter("check_tape_space", args, kwargs)
        return (True, "Pool sintético com espaço livre") if response == DEFAULT else tuple(response)

    def archive_folder(self, *args: Any, **kwargs: Any) -> Any:
        """Devolve um Job ID sintético por chamada, salvo resposta roteirizada [ok, valor]."""
        response = self._enter("archive_folder", args, kwargs)
        count = self.world.counts["writer.archive_folder"]
        self.last_job_id_inferred = count in self.world.data["inferred_jobs"]
        return (True, "5000" + str(count)) if response == DEFAULT else tuple(response)

    def monitor_job(self, *args: Any, **kwargs: Any) -> Any:
        """Entrega os progressos roteirizados ao callback, avança o relógio e devolve o resultado."""
        response = self._enter("monitor_job", args, kwargs)
        shaped = response if isinstance(response, dict) else {}
        callback = kwargs.get("progress_callback")
        job_id = kwargs.get("job_id", args[0] if args else None)
        for payload in shaped.get("progress", [{"status": "running", "pct": 50, "elapsed": 30, "eta": 30}]):
            if callback:
                callback(dict(payload, job_id=job_id))
        self.world.t += shaped.get("took", 60)
        return tuple(shaped.get("result", [True, "Concluido"]))

    def close(self, *args: Any, **kwargs: Any) -> None:
        """Grava o fechamento (o roteiro pode mandar levantar exceção)."""
        self._enter("close", args, kwargs)


class Recorded:
    """Método do cliente P5 de verdade atrás do procurador: grava a chamada e o retorno."""

    def __init__(self, proxy: RecordingProxy, name: str, method: Any) -> None:
        """Guarda de qual procurador e de qual método é a chamada."""
        self.proxy = proxy
        self.name = name
        self.method = method

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        """Grava a chamada, executa o método de verdade e grava o que ele devolveu."""
        world = self.proxy.world
        world.add("writer", self.proxy.n, self.name, jsonable(args), jsonable(kwargs))
        world.hit("writer")
        world.hit("writer." + self.name)
        result = self.method(*args, **kwargs)
        world.add("writer.ret", self.name, jsonable(result))
        return result


class RecordingProxy:
    """Procurador sobre o LTOWriter (legado) ou o P5Client (novo) de verdade, em simulação."""

    def __init__(self, world: World, target: Any, p5_config: Any, dry_run: Any) -> None:
        """Numera o cliente e grava a criação, como o cliente roteirizado."""
        self.world = world
        self.target = target
        world.instances["writer"] += 1
        self.n = world.instances["writer"]
        world.add("new", "writer", self.n, jsonable(p5_config), dry_run)
        world.hit("new.writer")

    def __getattr__(self, name: str) -> Any:
        """Devolve atributos como estão e métodos públicos embrulhados no gravador."""
        value = getattr(self.target, name)
        if name.startswith("_") or not callable(value):
            return value
        return Recorded(self, name, value)


class OsPathShim:
    """`os.path` do lto_writer no sandbox: nada existe e basename é o do Windows (a referência)."""

    basename = staticmethod(ntpath.basename)

    def exists(self, path: str) -> bool:
        """Nenhum executável nsdchat existe no cenário."""
        return False


class OsShim:
    """`os` do lto_writer no sandbox: Windows, sem variáveis de ambiente."""

    name = "nt"
    path = OsPathShim()

    def getenv(self, key: str, default: Any = None) -> Any:
        """Equivale a os.getenv com o ambiente vazio."""
        return default


class World:
    """Tudo o que um cenário precisa: a lista de registros, o relógio, a grade e os gatilhos."""

    def __init__(self, data: dict[str, Any], set_config: Any, stop: Any = None) -> None:
        """Monta o mundo; `set_config` aplica mudanças de configuração no lado que está rodando."""
        self.data = data
        self.entries: list[list[Any]] = []
        self.counts: dict[str, int] = {"writer.archive_folder": 0}
        self.instances = {"reader": 0, "writer": 0}
        self.t = 0.0
        self.set_config = set_config
        self.stop = stop
        self.grid = copy.deepcopy(data["grid"])
        self.header = list(data["header"])
        hour, minute, second = (int(part) for part in data["start"].split(":"))
        self.base = dt.datetime(*BASE_DATE, hour, minute, second)
        self.clock = FakeClock(self)
        self.tracker: Any = None

    def add(self, *entry: Any) -> None:
        """Acrescenta um registro à lista ordenada."""
        self.entries.append(list(entry))
        if len(self.entries) > MAX_ENTRIES:
            raise Runaway("registros demais")

    def hit(self, kind: str) -> int:
        """Conta mais uma ocorrência de `kind`, dispara os gatilhos marcados para ela e devolve a contagem."""
        count = self.counts[kind] = self.counts.get(kind, 0) + 1
        for trigger in self.data["triggers"]:
            if trigger["at"] == [kind, count]:
                self.fire(trigger)
        return count

    def fire(self, trigger: dict[str, Any]) -> None:
        """Executa um gatilho: muda a configuração, edita a grade, pede a parada ou levanta exceção."""
        self.add("gatilho", trigger["at"])
        if "set" in trigger:
            self.set_config(trigger["set"])
        for row, status in trigger.get("grid", []):
            self.write_cell(row, 1, status)
        if trigger.get("stop") and self.stop is not None:
            self.stop.request(trigger.get("reason", "pedido do teste"))
        if "raise" in trigger:
            raise make_exception(trigger["raise"])

    def respond(self, key: str) -> Any:
        """Conta a chamada, dispara gatilhos e devolve a resposta roteirizada para ela (ou DEFAULT)."""
        count = self.hit(key)
        script = self.data["script"].get(key, {})
        response = script.get(str(count), script.get("*", DEFAULT))
        if isinstance(response, dict) and "raise" in response:
            raise make_exception(response["raise"])
        return response

    def live_status(self, row: int) -> Any:
        """Devolve o status da linha da planilha falsa (None fora da grade), como get_status_of_row."""
        index = row - 2
        return self.grid[index][1] if 0 <= index < len(self.grid) else None

    def write_cell(self, row: int, column: int, value: Any) -> None:
        """Grava uma célula da grade falsa (linha da planilha = índice + 2)."""
        index = row - 2
        if 0 <= index < len(self.grid) and column < len(self.grid[index]):
            self.grid[index][column] = value

    def callback(self, event_type: str, data: dict) -> None:
        """Callback de eventos do fluxo: grava tipo, payload e ordem das chaves e dispara gatilhos."""
        self.add("event", event_type, jsonable(copy.deepcopy(data)), [str(key) for key in data])
        self.hit("event")
        self.hit("event." + event_type)

    def local_info(self, path_str: str, dry_run: bool, scan_callback: Any = None) -> Any:
        """Leitura local roteirizada: grava a chamada, entrega os progressos e devolve o resultado."""
        self.add("local", path_str, dry_run, scan_callback is not None)
        self.hit("local")
        response = self.respond("local.info")
        shaped = response if isinstance(response, dict) else {}
        for files, size in shaped.get("ticks", [[10, 1024**3], [42, 3 * 1024**3]]):
            scan_callback(files, size)
        return tuple(shaped.get("result", [True, 3 * 1024**3, 42, ""]))

    def new_legacy_reader(self, **kwargs: Any) -> ScriptedReader:
        """Fábrica que substitui SpreadsheetReader no main.py do legado."""
        return ScriptedReader(
            self, [kwargs["spreadsheet_id"], kwargs["page_name"], kwargs["credentials_path"]]
        )

    def new_legacy_writer(self, **kwargs: Any) -> ScriptedWriter:
        """Fábrica que substitui LTOWriter no main.py do legado."""
        return ScriptedWriter(self, kwargs["p5_config"], kwargs["dry_run"])


def scenario(**changes: Any) -> dict[str, Any]:
    """Monta um cenário (um dicionário que passa por JSON) a partir dos padrões abaixo."""
    data: dict[str, Any] = {
        "dry_run": False,
        "sheet_write": False,
        "ignore_schedule": False,
        "config": {},
        "start": "12:00:00",
        "time_step": 0.0,
        "header": list(HEADER),
        "grid": [],
        "script": {},
        "triggers": [],
        "writer": "scripted",
        "local": "scripted",
        "end_at_sleep": None,
        "ssh_state": ["Desconectado", "DISCONNECTED"],
        "inferred_jobs": [],
    }
    unknown = set(changes) - set(data)
    if unknown:
        raise KeyError("chave de cenário desconhecida: " + ", ".join(sorted(unknown)))
    data.update(changes)
    # Passa por JSON como no caminho do legado: sem listas compartilhadas (ex.: [linha] * 3) nem tuplas.
    return json.loads(json.dumps(data))


def at(kind: str, count: int, **action: Any) -> dict[str, Any]:
    """Monta um gatilho: na `count`-ésima ocorrência de `kind` ("event", "sleep", "reader.read_data"...)."""
    return dict(action, at=[kind, count])


def merged_config(data: dict[str, Any]) -> dict[str, Any]:
    """Devolve a configuração base com as trocas do cenário."""
    return {**BASE_CONFIG, **data["config"]}


def play(world: World, flow: Any) -> dict[str, Any]:
    """Roda o fluxo até ele devolver, o roteiro acabar ou uma exceção subir; devolve o relato."""
    try:
        flow()
        outcome = RETURNED
    except EndOfScript:
        outcome = END_OF_SCRIPT
    except Runaway as exc:
        outcome = "descontrolado: " + str(exc)
    except (Exception, GeneratorExit) as exc:
        # GeneratorExit é a BaseException que os roteiros usam (ex.: no close() do cliente P5): ela não é
        # `Exception`, então prova que o `except Exception` do finally do legado NÃO a engole.
        outcome = "exceção " + type(exc).__name__ + ": " + str(exc)
    return {"entries": world.entries, "outcome": outcome, "seconds": world.t, "grid": world.grid}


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
        return  # o sistema não aceita este teto (acontece no macOS): valem o limite de tempo e os do mundo


class LegacyModules:
    """Os módulos do legado importados no sandbox e o que precisa ser reposto entre cenários."""

    def __init__(self) -> None:
        """Importa main.py (e o que ele importa) e guarda as funções e classes originais."""
        import config as legacy_config
        import logger as legacy_logger
        import lto_writer as legacy_lto
        import main as legacy_main

        self.config = legacy_config
        self.logger = legacy_logger
        self.lto = legacy_lto
        self.main = legacy_main
        self.real_local = legacy_main.get_local_folder_info
        self.real_writer = legacy_lto.LTOWriter
        tracker = legacy_lto.P5Tracker
        self.pristine = {name: copy.deepcopy(getattr(tracker, name)) for name in TRACKER_FIELDS}

    def install(self, world: World) -> None:
        """Liga o cenário ao legado: log, relógio, configuração, leitor, cliente P5 e leitura local."""
        data = world.data
        self.logger.logger.log = LegacyLog(world)
        self.main.time = world.clock
        self.main.datetime = world.clock
        self.lto.time = world.clock
        self.lto.datetime = world.clock
        self.lto.os = OsShim()
        for name in TRACKER_FIELDS:
            setattr(self.lto.P5Tracker, name, copy.deepcopy(self.pristine[name]))
        self.config.CONFIG_INI_PATH = CONFIG_PATH
        apply_legacy_config(self.config, merged_config(data))
        self.main.SpreadsheetReader = world.new_legacy_reader
        real = data["writer"] == "real"
        self.main.LTOWriter = LegacyRealWriter(world, self.real_writer) if real else world.new_legacy_writer
        self.main.get_local_folder_info = self.real_local if data["local"] == "real" else world.local_info


class LegacyLog:
    """Substitui logger.log do legado: grava nível, mensagem simples e detalhe na lista do cenário."""

    def __init__(self, world: World) -> None:
        """Liga a captura ao mundo do cenário."""
        self.world = world

    def __call__(self, simple_msg: str, complex_msg: str = "", level: str = "INFO") -> str:
        """Grava a linha como o IngestLogger a escreveria (nível em maiúsculas)."""
        self.world.add("log", level.upper(), simple_msg, complex_msg)
        return ""


class LegacyRealWriter:
    """Fábrica que cria o LTOWriter de verdade e o entrega atrás do procurador que grava."""

    def __init__(self, world: World, cls: Any) -> None:
        """Guarda o mundo e a classe LTOWriter original."""
        self.world = world
        self.cls = cls

    def __call__(self, **kwargs: Any) -> RecordingProxy:
        """Cria o LTOWriter com os argumentos do main.py e devolve o procurador."""
        return RecordingProxy(self.world, self.cls(**kwargs), kwargs["p5_config"], kwargs["dry_run"])


def apply_legacy_config(module: Any, changes: dict[str, Any]) -> None:
    """Grava os valores nas globais do config.py do legado (as chaves só do app novo são ignoradas)."""
    for key, value in changes.items():
        if key not in NEW_ONLY_KEYS:
            setattr(module, LEGACY_NAMES[key], value)


def legacy_flow(modules: LegacyModules, data: dict[str, Any]) -> dict[str, Any]:
    """Roda main.run_backup_flow do legado para um cenário e devolve o relato."""
    world = World(data, lambda changes: apply_legacy_config(modules.config, changes))
    modules.install(world)
    report = play(
        world,
        lambda: modules.main.run_backup_flow(
            dry_run=data["dry_run"],
            event_callback=world.callback,
            sheet_write=data["sheet_write"],
            ignore_schedule=data["ignore_schedule"],
        ),
    )
    # O rastreador do legado é global (de classe) e o do app novo nasce com o primeiro cliente P5: quando
    # nenhum cliente chegou a ser criado (ex.: o roteiro acabou na espera da janela), não há o que comparar.
    created = data["writer"] == "real" and world.instances["writer"] > 0
    report["tracker"] = jsonable(modules.lto.P5Tracker.get_snapshot()) if created else None
    return report


def legacy_flow_batch(scenarios_file: str) -> dict[str, Any]:
    """Roda todos os cenários do arquivo no legado (chamado dentro do sandbox do harness)."""
    limit_memory()
    with open(scenarios_file, encoding="utf-8") as handle:
        scenarios = json.load(handle)
    modules = LegacyModules()
    return {name: legacy_flow(modules, data) for name, data in scenarios.items()}


def legacy_schedule_batch(cases_file: str) -> dict[str, Any]:
    """Roda main.is_within_schedule do legado para cada caso [início, fim, "HH:MM:SS"]."""
    limit_memory()
    with open(cases_file, encoding="utf-8") as handle:
        cases = json.load(handle)
    modules = LegacyModules()
    results: dict[str, Any] = {}
    for name, (start, end, now) in cases.items():
        world = World(scenario(start=now), lambda changes: None)
        modules.install(world)
        try:
            value: Any = jsonable(modules.main.is_within_schedule(start, end))
        except Exception as exc:
            value = "exceção " + type(exc).__name__ + ": " + str(exc)
        results[name] = {"result": value, "entries": world.entries}
    return results


def legacy_local_batch(cases_file: str) -> dict[str, Any]:
    """Roda main.get_local_folder_info do legado para cada caso {path, dry_run, callback, time_step}."""
    limit_memory()
    with open(cases_file, encoding="utf-8") as handle:
        cases = json.load(handle)
    modules = LegacyModules()
    results: dict[str, Any] = {}
    for name, case in cases.items():
        world = World(scenario(time_step=case.get("time_step", 0.0)), lambda changes: None)
        modules.install(world)
        results[name] = local_case(world, modules.real_local, case)
    return results


def local_case(world: World, function: Any, case: dict[str, Any]) -> dict[str, Any]:
    """Chama a leitura local (legado ou novo) com o callback que grava e devolve resultado e registros."""
    callback = (
        (lambda files, size: world.add("callback", files, size)) if case.get("callback", True) else None
    )
    try:
        value: Any = jsonable(function(case["path"], case["dry_run"], callback))
    except Exception as exc:
        value = "exceção " + type(exc).__name__ + ": " + str(exc)
    return {"result": value, "entries": world.entries}


def legacy_api(_payload: str) -> dict[str, Any]:
    """Descreve as assinaturas das três funções do main.py do legado (no sandbox)."""
    import main as legacy_main

    names = ("run_backup_flow", "get_local_folder_info", "is_within_schedule")
    return {name: describe_signature(getattr(legacy_main, name)) for name in names}


def describe_signature(function: Any) -> list[list[str]]:
    """Descreve os parâmetros de uma função: [nome, forma, padrão]."""
    import inspect

    return [
        [param.name, param.kind.name, DEFAULT if param.default is param.empty else repr(param.default)]
        for param in inspect.signature(function).parameters.values()
    ]


def run_legacy(sandbox: Any, function: str, payload: Any, full: bool = False) -> Any:
    """Grava o roteiro em arquivo e roda `function` deste módulo no subprocesso do harness (até 30 s)."""
    target = sandbox.root / SCENARIOS_FILE
    target.write_text(json.dumps(payload, ensure_ascii=True), encoding="utf-8")
    snippet = LEGACY_SNIPPET.format(support=str(SUPPORT_FILE), function=function, payload=str(target))
    result = sandbox.run(snippet, timeout=LEGACY_TIMEOUT)
    return result if full else result.value


# ---------------------------------------------------------------- lado do app novo (no pytest)


class FakeStore:
    """Configuração viva de teste: `current()` devolve o instantâneo que os gatilhos vão trocando."""

    def __init__(self, settings: Any) -> None:
        """Começa com o instantâneo do cenário."""
        self.settings = settings
        self.reads = 0

    def current(self) -> Any:
        """Devolve o instantâneo atual e conta a leitura."""
        self.reads += 1
        return self.settings

    def change(self, changes: dict[str, Any]) -> None:
        """Troca campos do instantâneo (como ConfigStore.set_* faz na hora)."""
        import dataclasses

        self.settings = dataclasses.replace(self.settings, **changes)


class NewRun:
    """Resultado de um cenário no app novo: o relato (já em JSON), os registros de log e as peças usadas."""

    def __init__(
        self, report: dict[str, Any], records: list[dict[str, Any]], store: FakeStore, stop: Any
    ) -> None:
        """Guarda as partes."""
        self.report = report
        self.records = records
        self.store = store
        self.stop = stop

    @property
    def entries(self) -> list[list[Any]]:
        """Devolve a lista ordenada de registros do cenário."""
        return self.report["entries"]

    def of(self, kind: str) -> list[list[Any]]:
        """Devolve os registros de um tipo ("event", "sleep", "reader", "writer", "log"...)."""
        return [entry for entry in self.entries if entry[0] == kind]

    def events(self, event_type: str | None = None) -> list[list[Any]]:
        """Devolve [tipo, payload] dos eventos, todos menos LOG ou só os do tipo pedido."""
        chosen = [entry[1:3] for entry in self.of("event")]
        if event_type is None:
            return [item for item in chosen if item[0] != "LOG"]
        return [item for item in chosen if item[0] == event_type]

    def by_code(self, code: str) -> list[dict[str, Any]]:
        """Devolve os registros de log com o código dado."""
        return [record for record in self.records if record["code"] == code]


def new_log_handler(world: World, records: list[dict[str, Any]]) -> Any:
    """Cria o handler que guarda todo registro novo e põe as linhas herdadas na lista do cenário."""
    import logging

    class Capture(logging.Handler):
        """Captura da árvore "storio.archiver" durante um cenário."""

        def emit(self, record: logging.LogRecord) -> None:
            """Guarda o registro; linha herdada do legado (campo legacy) entra na lista ordenada."""
            fields = dict(getattr(record, "fields", {}) or {})
            item = {
                "logger": record.name,
                "level": record.levelname,
                "msg": record.getMessage(),
                "dev": getattr(record, "dev", ""),
                "code": getattr(record, "code", ""),
                "fields": fields,
                "context": dict(getattr(record, "context", {}) or {}),
            }
            records.append(item)
            if fields.get("legacy"):
                world.add("log", item["level"], item["msg"], item["dev"])

    return Capture(level=1)


def new_writer(world: World, p5_config: dict[str, Any], dry_run: bool) -> Any:
    """Fábrica do app novo: cliente roteirizado ou o P5Client de verdade (simulação) atrás do procurador."""
    if world.data["writer"] != "real":
        return ScriptedWriter(world, p5_config, dry_run)
    from storio_archiver.p5.client import P5Client, P5Deps
    from storio_archiver.p5.tracker import P5Tracker

    if world.tracker is None:
        world.tracker = P5Tracker(world.clock)  # um só por execução, como o rastreador global do legado
    deps = P5Deps(
        clock=world.clock,
        tracker=world.tracker,
        env={},
        exists=lambda path: False,
        os_name="nt",
        encoding="cp1252",
    )
    return RecordingProxy(world, P5Client(p5_config, dry_run, deps=deps), p5_config, dry_run)


def new_reader(world: World, settings: Any) -> ScriptedReader:
    """Fábrica do app novo: o leitor roteirizado, com os três valores que o legado passa ao construtor."""
    return ScriptedReader(
        world, [settings.spreadsheet_id, settings.spreadsheet_page, settings.google_creds_path]
    )


def run_new(data: dict[str, Any], stop: Any = None, **deps_changes: Any) -> NewRun:
    """Roda o cenário em run_backup_flow do app novo, em processo, com o mesmo mundo do legado."""
    import functools
    import logging

    from storio_archiver.archive.flow import FlowDeps, run_backup_flow
    from storio_archiver.archive.local_scan import get_local_folder_info
    from storio_archiver.config.model import Settings
    from storio_archiver.core.stop import StopToken
    from storio_archiver.logs.levels import TRACE, register_levels

    register_levels()
    stop = stop if stop is not None else StopToken()
    store = FakeStore(Settings(**merged_config(data)))
    world = World(data, store.change, stop)
    real_local = functools.partial(get_local_folder_info, clock=world.clock, path_map=None)
    fields: dict[str, Any] = {
        "store": store,
        "clock": world.clock,
        "stop": stop,
        "reader_factory": functools.partial(new_reader, world),
        "writer_factory": functools.partial(new_writer, world),
        "local_info": real_local if data["local"] == "real" else world.local_info,
        "config_path": CONFIG_PATH,
    }
    fields.update(deps_changes)
    deps = FlowDeps(**fields)
    records: list[dict[str, Any]] = []
    handler = new_log_handler(world, records)
    root = logging.getLogger("storio.archiver")
    before = root.level
    root.setLevel(TRACE)
    root.addHandler(handler)
    try:
        raw = play(
            world,
            lambda: run_backup_flow(
                dry_run=data["dry_run"],
                event_callback=world.callback,
                sheet_write=data["sheet_write"],
                ignore_schedule=data["ignore_schedule"],
                deps=deps,
            ),
        )
    finally:
        root.removeHandler(handler)
        root.setLevel(before)
    raw["tracker"] = jsonable(world.tracker.get_snapshot()) if world.tracker is not None else None
    # Mesmo caminho do legado (golden_emit): JSON com chaves ordenadas e str() para o que não é JSON.
    report = json.loads(json.dumps(raw, ensure_ascii=True, sort_keys=True, default=str))
    return NewRun(report, records, store, stop)


def run_new_schedule(start: str, end: str, now: str) -> dict[str, Any]:
    """Roda is_within_schedule do app novo com a hora injetada e devolve o mesmo relato do legado."""
    import logging

    from storio_archiver.archive.schedule import is_within_schedule
    from storio_archiver.logs.levels import TRACE, register_levels

    register_levels()
    world = World(scenario(start=now), lambda changes: None)
    records: list[dict[str, Any]] = []
    handler = new_log_handler(world, records)
    root = logging.getLogger("storio.archiver")
    before = root.level
    root.setLevel(TRACE)
    root.addHandler(handler)
    try:
        value: Any = jsonable(is_within_schedule(start, end, world.clock.now()))
    except Exception as exc:
        value = "exceção " + type(exc).__name__ + ": " + str(exc)
    finally:
        root.removeHandler(handler)
        root.setLevel(before)
    return json.loads(json.dumps({"result": value, "entries": world.entries}))


def run_new_local(case: dict[str, Any], path_map: Any = None) -> dict[str, Any]:
    """Roda get_local_folder_info do app novo com o relógio do cenário e devolve o relato."""
    import functools
    import logging

    from storio_archiver.archive.local_scan import get_local_folder_info
    from storio_archiver.logs.levels import TRACE, register_levels

    register_levels()
    world = World(scenario(time_step=case.get("time_step", 0.0)), lambda changes: None)
    records: list[dict[str, Any]] = []
    handler = new_log_handler(world, records)
    root = logging.getLogger("storio.archiver")
    before = root.level
    root.setLevel(TRACE)
    root.addHandler(handler)
    try:
        function = functools.partial(get_local_folder_info, clock=world.clock, path_map=path_map)
        report = local_case(world, function, case)
    finally:
        root.removeHandler(handler)
        root.setLevel(before)
    report["records"] = records
    return json.loads(json.dumps(report, default=str))


# ---------------------------------------------------------------- comparação


def mask_legacy_text(text: Any, config: dict[str, Any]) -> Any:
    """Aplica a um texto do legado a diferença declarada 3: senhas do P5 e do SSH viram "***"."""
    if not isinstance(text, str):
        return text
    for key, field in (("password", "p5_password"), ("ssh_password", "ssh_password")):
        secret = config[field]
        if secret:
            text = text.replace(f"'{key}': {secret!r}", f"'{key}': '{MASK}'")
            text = text.replace(secret, MASK) if len(secret) >= 4 else text
    return re.sub(r"(awsock://[^:@/\s]*:)[^@\s]*@", r"\g<1>" + MASK + "@", text)


def normalize_legacy(report: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    """Aplica ao relato do legado as diferenças declaradas (senhas mascaradas em log e no evento LOG)."""
    report = copy.deepcopy(report)
    config = merged_config(data)
    for entry in report["entries"]:
        if entry[0] == "log":
            entry[2], entry[3] = mask_legacy_text(entry[2], config), mask_legacy_text(entry[3], config)
        elif entry[0] == "event" and entry[1] == "LOG":
            payload = entry[2]
            payload["msg"] = mask_legacy_text(payload["msg"], config)
            payload["complex"] = mask_legacy_text(payload["complex"], config)
    return report


def first_difference(legacy: Any, new: Any, path: str = "") -> str:
    """Devolve o caminho e os valores da primeira diferença entre os dois relatos (vazio se iguais)."""
    if isinstance(legacy, dict) and isinstance(new, dict):
        for key in sorted(set(legacy) | set(new)):
            if key not in legacy or key not in new:
                return f"{path}.{key}: só existe em um dos lados ({legacy.get(key)!r} x {new.get(key)!r})"
            found = first_difference(legacy[key], new[key], f"{path}.{key}")
            if found:
                return found
        return ""
    if isinstance(legacy, list) and isinstance(new, list):
        for index, (left, right) in enumerate(zip(legacy, new, strict=False)):
            found = first_difference(left, right, f"{path}[{index}]")
            if found:
                return found
        if len(legacy) != len(new):
            extra = (legacy if len(legacy) > len(new) else new)[min(len(legacy), len(new))]
            return f"{path}: tamanhos {len(legacy)} (legado) x {len(new)} (novo); primeiro a mais: {extra!r}"
        return ""
    # Tipos também contam: 50 e 50.0 (ou True e 1) são iguais para o Python, mas não para a planilha e a tela.
    same = type(legacy) is type(new) and legacy == new
    return "" if same else f"{path}: legado={legacy!r} novo={new!r}"


def compare(legacy_all: dict[str, Any], name: str, data: dict[str, Any]) -> NewRun:
    """Compara o relato do legado com o do app novo para um cenário e devolve a execução nova."""
    legacy = normalize_legacy(legacy_all[name], data)
    run = run_new(data)
    assert not legacy["outcome"].startswith("descontrolado"), f"cenário {name!r}: {legacy['outcome']}"
    difference = first_difference(legacy, run.report)
    assert not difference, f"cenário {name!r}: legado e novo divergem em {difference}"
    return run


def secrets_in(value: Any, secrets: tuple[str, ...] = (P5_PASSWORD, SSH_PASSWORD)) -> list[str]:
    """Lista os segredos que aparecem em qualquer lugar de um valor (procura no JSON dele)."""
    text = json.dumps(value, ensure_ascii=False, default=str)
    return [secret for secret in secrets if secret in text]

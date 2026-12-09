"""Apoio do golden do P5: os MESMOS dublês de transporte e relógio rodam no legado e no app novo.

Como funciona:

- o trecho entre as marcas "DUBLES" é autocontido (só biblioteca padrão). Ele é executado aqui, em
  processo, para o `P5Client`, e é copiado como está para o sandbox do legado (ver `harness.py`), onde
  substitui `subprocess.run`, `paramiko`, `time.sleep`/`time.time`, `datetime.now` e `os.path.exists`;
- um cenário é um dicionário JSON: configuração, respostas roteirizadas e passos (chamadas de método);
- o relato de cada lado é uma lista ÚNICA e ordenada de eventos (chamadas de transporte com argv, stdin
  em texto e em hexadecimal, kwargs; relógio; logs; progresso), cada um com o estado SSH, o estado do
  job e a ação do rastreador naquele instante, mais o retorno e o snapshot do rastreador a cada passo.

`os.path.basename` do legado depende do sistema. A referência é o Windows: no sandbox o módulo `os` do
legado é trocado por um objeto cujo `path.basename` é `ntpath.basename` (no Windows isso é o próprio
`os.path`; fora dele faz o legado se comportar como no Windows). Essa função não toca o disco.

Também ficam aqui: a comparação estrita dos relatos (`compare`, `first_difference`, que também compara
tipos), o golden do catálogo (`run_legacy_catalog` importa o scanner do legado e intercepta
`writer.run_commands`; `run_new_catalog` monta o mesmo relato com `p5/tcl`) e os montadores de cenário
(`scenario`, `call`, `ref`, `gen`, `mon`, `local_config`, `ssh_config`), só com valores sintéticos.
"""

from __future__ import annotations

import copy
import functools
import json
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from storio_archiver.logs.levels import TRACE, register_levels
from storio_archiver.p5.client import P5Client, P5Deps
from storio_archiver.p5.tcl.parsers import parse_catalog_lines, parse_catalog_results
from storio_archiver.p5.tcl.scripts import catalog_commands
from storio_archiver.p5.tracker import P5Tracker

from .harness import LegacySandbox, create_sandbox

# isort: off
# === DUBLES: início (trecho autocontido; é copiado como está para o sandbox do legado) ===
import builtins as _builtins  # noqa: E402
import datetime as _datetime  # noqa: E402
import ntpath as _ntpath  # noqa: E402
import subprocess as _subprocess  # noqa: E402

EPOCH = 1767650400.0
BASE_NOW = _datetime.datetime(2026, 1, 5, 21, 0, 0)
DEFAULT_TOOK = 0.25
KEY_NAMES = ("RSAKey", "Ed25519Key", "ECDSAKey", "DSSKey")
ROOT_CHECK = "id -u"


class ScriptExhausted(BaseException):
    """O roteiro de respostas acabou: interrompe, nos dois lados, os laços sem fim do monitor."""


class Recorder:
    """Lista única e ordenada de tudo o que aconteceu, com o estado do cliente a cada evento."""

    def __init__(self):
        """Começa vazio e sem sonda de estado (a sonda entra depois que o cliente existe)."""
        self.events = []
        self.probe = None

    def add(self, kind, **data):
        """Acrescenta um evento com o estado [SSH, job, ação do rastreador] daquele instante."""
        event = dict(data, kind=kind)
        event["state"] = self.probe() if self.probe is not None else None
        self.events.append(event)


class FakeTime:
    """Relógio falso: serve de `time`, de `datetime` (now) e de Clock; só avança quando mandam."""

    def __init__(self, rec):
        """Começa no instante zero."""
        self.rec = rec
        self.t = 0.0

    def advance(self, seconds):
        """Avança o tempo sem registrar (usado pelos transportes falsos)."""
        self.t += seconds

    def time(self):
        """Equivale a time.time()."""
        self.rec.add("clock.time", t=self.t)
        return EPOCH + self.t

    def sleep(self, seconds, stop=None):
        """Equivale a time.sleep(): registra a espera pedida e avança o tempo."""
        self.rec.add("clock.sleep", seconds=seconds)
        self.t += seconds
        return True

    def now(self):
        """Equivale a datetime.now()."""
        self.rec.add("clock.now", t=self.t)
        return BASE_NOW + _datetime.timedelta(seconds=self.t)


def make_exception(spec):
    """Transforma "NomeDaClasse: mensagem" em uma exceção embutida do Python."""
    name, _, message = spec.partition(": ")
    return getattr(_builtins, name)(message)


def as_response(item):
    """Aceita resposta abreviada: um texto vale {"stdout": texto}."""
    return {"stdout": item} if isinstance(item, str) else dict(item)


class Script:
    """Fila das respostas roteirizadas dos lotes; quando acaba, levanta ScriptExhausted."""

    def __init__(self, responses):
        """Guarda a fila e zera o contador de respostas usadas."""
        self.responses = [as_response(item) for item in responses]
        self.used = 0

    def next(self):
        """Devolve a próxima resposta do roteiro."""
        if self.used >= len(self.responses):
            raise ScriptExhausted("roteiro de respostas esgotado")
        self.used += 1
        return self.responses[self.used - 1]


class FakeRunner:
    """Substitui subprocess.run: grava argv, stdin (texto e bytes) e kwargs e devolve o roteiro."""

    def __init__(self, world):
        """Liga o gravador ao mundo do cenário."""
        self.world = world

    def __call__(self, args, **kwargs):
        """Grava a chamada e responde como o subprocess.run responderia (inclusive com check=True)."""
        world = self.world
        encoding = kwargs.get("encoding") or world.scenario.get("locale_encoding", "cp1252")
        text = kwargs.get("input")
        shown = {key: kwargs[key] for key in sorted(kwargs) if key != "input"}
        try:
            stdin_hex = text.encode(encoding, kwargs.get("errors") or "strict").hex()
            failure = None
        except UnicodeEncodeError as exc:
            stdin_hex, failure = None, exc
        world.rec.add(
            "local.run", argv=list(args), stdin=text, stdin_hex=stdin_hex, encoding=encoding, kwargs=shown
        )
        if failure is not None:
            raise failure  # o texto não cabe no encoding: o subprocess real falharia ao escrever no stdin
        response = world.script.next()
        world.clock.advance(response.get("took", DEFAULT_TOOK))
        if response.get("raise"):
            raise make_exception(response["raise"])
        stdout, stderr = response.get("stdout", ""), response.get("stderr", "")
        code = response.get("exit", 0)
        if code != 0 and kwargs.get("check"):
            raise _subprocess.CalledProcessError(code, args, output=stdout, stderr=stderr)
        return _subprocess.CompletedProcess(args, code, stdout, stderr)


class FakeChannel:
    """Canal de um fluxo SSH falso: grava settimeout e recv_exit_status."""

    def __init__(self, world, client, stream, response):
        """Guarda de qual cliente e de qual fluxo (stdout/stderr) é o canal."""
        self.world = world
        self.client = client
        self.stream = stream
        self.response = response

    def settimeout(self, timeout):
        """Grava o timeout pedido."""
        self.world.rec.add("ssh.settimeout", client=self.client, stream=self.stream, timeout=timeout)

    def recv_exit_status(self):
        """Grava a leitura do código de saída e devolve o do roteiro."""
        self.world.rec.add("ssh.recv_exit_status", client=self.client, stream=self.stream)
        self.world.fail_at(self.response, "exit")
        return self.response.get("exit", 0)


class FakeFile:
    """stdin, stdout ou stderr de um exec_command falso."""

    def __init__(self, world, client, stream, response):
        """Cria o fluxo e o canal dele."""
        self.world = world
        self.client = client
        self.stream = stream
        self.response = response
        self.channel = FakeChannel(world, client, stream, response)

    def write(self, data):
        """Grava o que foi escrito (texto e bytes em UTF-8, como o paramiko envia)."""
        raw = data.encode("utf-8") if isinstance(data, str) else bytes(data)
        self.world.rec.add("ssh.write", client=self.client, data=str(data), hex=raw.hex())
        self.world.fail_at(self.response, "write")

    def flush(self):
        """Grava o flush do stdin."""
        self.world.rec.add("ssh.flush", client=self.client)

    def read(self):
        """Grava a leitura e devolve os bytes do roteiro para este fluxo."""
        self.world.rec.add("ssh.read", client=self.client, stream=self.stream)
        self.world.fail_at(self.response, "read_" + self.stream)
        if self.stream + "_hex" in self.response:
            return bytes.fromhex(self.response[self.stream + "_hex"])
        return self.response.get(self.stream, "").encode("utf-8")


class FakeTransport:
    """Transporte do cliente SSH falso: responde is_active conforme o roteiro."""

    def __init__(self, world, client, active):
        """Guarda a resposta que is_active vai dar."""
        self.world = world
        self.client = client
        self.active = active

    def is_active(self):
        """Grava a consulta e devolve a resposta do roteiro."""
        self.world.rec.add("ssh.is_active", client=self.client, result=self.active)
        return self.active


class FakeSSHClient:
    """Substitui paramiko.SSHClient: grava política, connect, exec_command, get_transport e close."""

    def __init__(self, world):
        """Numera o cliente (1, 2, ...) para provar reuso e reconexão."""
        self.world = world
        world.clients += 1
        self.n = world.clients
        world.rec.add("ssh.new", client=self.n)

    def set_missing_host_key_policy(self, policy):
        """Grava a política de chave do servidor."""
        self.world.rec.add("ssh.policy", client=self.n, policy=type(policy).__name__)

    def connect(self, **kwargs):
        """Grava os argumentos do connect; falha se o roteiro mandar."""
        shown = dict(kwargs)
        shown["pkey"] = getattr(kwargs.get("pkey"), "label", kwargs.get("pkey"))
        self.world.rec.add("ssh.connect", client=self.n, kwargs=shown)
        self.world.clock.advance(DEFAULT_TOOK)
        outcome = self.world.pop("connects", "ok")
        if outcome != "ok":
            raise make_exception(outcome)

    def get_transport(self):
        """Grava a consulta; devolve transporte ativo, inativo, None ou levanta, conforme o roteiro."""
        self.world.rec.add("ssh.get_transport", client=self.n)
        outcome = self.world.pop("transports", "active")
        if outcome == "none":
            return None
        if outcome not in ("active", "inactive"):
            raise make_exception(outcome)
        return FakeTransport(self.world, self.n, outcome == "active")

    def exec_command(self, command, **kwargs):
        """Grava o comando; "id -u" responde pelo roteiro de UID ("hex:" = bytes); o resto, pela fila."""
        self.world.rec.add("ssh.exec", client=self.n, command=command, kwargs=dict(kwargs))
        if command == ROOT_CHECK:
            uid = self.world.pop("id_u", "501\n")
            if uid.startswith("raise "):
                raise make_exception(uid[6:])
            response = {"stdout_hex": uid[4:]} if uid.startswith("hex:") else {"stdout": uid}
        else:
            response = self.world.script.next()
            self.world.clock.advance(response.get("took", DEFAULT_TOOK))
            self.world.fail_at(response, "exec")
        streams = ("stdin", "stdout", "stderr")
        return tuple(FakeFile(self.world, self.n, stream, response) for stream in streams)

    def close(self):
        """Grava o close; falha se o roteiro mandar."""
        self.world.rec.add("ssh.close", client=self.n)
        if self.world.ssh.get("close_raises"):
            raise OSError("falha ao fechar")


class FakeKey:
    """Chave privada falsa (o connect grava o rótulo dela)."""

    def __init__(self, name):
        """Guarda de qual classe de chave ela veio."""
        self.label = "chave-" + name


class FakeKeyClass:
    """Substitui paramiko.RSAKey e as demais: grava cada tentativa de leitura da chave."""

    def __init__(self, world, name):
        """Guarda o nome da classe de chave."""
        self.world = world
        self.name = name

    def from_private_key_file(self, path, password=None):
        """Grava a tentativa e devolve a chave ou falha, conforme o roteiro (padrão: só RSA lê)."""
        self.world.rec.add("ssh.key", cls=self.name, path=path, password=password)
        outcome = self.world.ssh.get("keys", {"RSAKey": "ok"}).get(self.name, "fail")
        if outcome != "ok":
            raise ValueError(self.name + ": arquivo de chave inválido")
        return FakeKey(self.name)


class FakeAutoAddPolicy:
    """Substitui paramiko.AutoAddPolicy."""


class FakeParamiko:
    """Substitui o módulo paramiko; `missing_keys` simula versões sem alguma classe de chave."""

    def __init__(self, world):
        """Publica SSHClient, AutoAddPolicy e as classes de chave que o roteiro não retirou."""
        self.world = world
        self.AutoAddPolicy = FakeAutoAddPolicy
        for name in KEY_NAMES:
            if name not in world.ssh.get("missing_keys", ()):
                setattr(self, name, FakeKeyClass(world, name))

    def SSHClient(self):  # noqa: N802 - mesmo nome do paramiko
        """Cria um cliente SSH falso."""
        return FakeSSHClient(self.world)


class FakeExists:
    """Substitui os.path.exists: grava o caminho consultado e responde pelo roteiro."""

    def __init__(self, world):
        """Liga o gravador ao mundo do cenário."""
        self.world = world

    def __call__(self, path):
        """Grava a consulta e diz se o caminho está na lista `existing` do cenário."""
        found = path in self.world.scenario.get("existing", ())
        self.world.rec.add("exists", path=path, found=found)
        return found


class OsPathShim:
    """`os.path` do legado no sandbox: exists roteirizado e basename do Windows (ntpath)."""

    def __init__(self, world):
        """Publica só o que o lto_writer usa de os.path."""
        self.exists = world.exists
        self.basename = _ntpath.basename


class OsShim:
    """`os` do legado no sandbox: name e getenv do cenário e o os.path acima."""

    def __init__(self, world):
        """Publica só o que o lto_writer usa de os."""
        self.name = world.scenario.get("os_name", "nt")
        self.path = OsPathShim(world)
        self._env = dict(world.scenario.get("env", {}))

    def getenv(self, key, default=None):
        """Equivale a os.getenv, lendo do ambiente do cenário."""
        return self._env.get(key, default)


class World:
    """Tudo o que um cenário precisa: gravador, relógio, roteiro e os dublês de transporte."""

    def __init__(self, scenario):
        """Monta os dublês para um cenário."""
        self.scenario = scenario
        self.ssh = scenario.get("ssh", {})
        self.rec = Recorder()
        self.clock = FakeTime(self.rec)
        self.script = Script(scenario.get("responses", []))
        self.cursors = {}
        self.clients = 0
        self.exists = FakeExists(self)
        self.runner = FakeRunner(self)
        self.paramiko = FakeParamiko(self)

    def pop(self, name, default):
        """Devolve o próximo item da lista `ssh[name]` do cenário; depois do fim, o padrão."""
        items = self.ssh.get(name, [])
        index = self.cursors.get(name, 0)
        self.cursors[name] = index + 1
        return items[index] if index < len(items) else default

    def fail_at(self, response, stage):
        """Levanta a exceção do roteiro quando a resposta manda falhar nesta etapa do exec."""
        if response.get("raise") and response.get("raise_at", "exec") == stage:
            raise make_exception(response["raise"])


def resolve_args(args, outs):
    """Troca {"ref": n} pelo retorno do passo n e {"ref": n, "item": i} pelo item i desse retorno."""
    resolved = []
    for arg in args:
        if isinstance(arg, dict) and "ref" in arg:
            value = outs[arg["ref"]]["result"]
            arg = value[arg["item"]] if "item" in arg else value
        resolved.append(arg)
    return resolved


def call_args(args):
    """Troca {"gen": [...]} por um iterador (sem len e sem índice) só na hora da chamada."""
    return [iter(arg["gen"]) if isinstance(arg, dict) and "gen" in arg else arg for arg in args]


def run_step(step, subject, world, outs=()):
    """Executa um passo (chamada de método) e devolve retorno ou exceção, estados e snapshot."""
    name = step["call"]
    writer = subject["writer"]
    target = subject["tracker"] if name.startswith("tracker.") else writer
    kwargs = {}
    if step.get("callback") == "raise":
        world.callback_message = step.get("callback_message", "")
        kwargs["progress_callback"] = world.failing_callback
    elif step.get("callback"):
        kwargs["progress_callback"] = world.progress_callback
    world.rec.add("step", call=name)
    out = {"call": name}
    try:
        args = resolve_args(step.get("args", []), outs)
        out["args"] = list(args)
        out["result"] = getattr(target, name.split(".")[-1])(*call_args(args), **kwargs)
    except (Exception, ScriptExhausted) as exc:
        out["raised"] = type(exc).__name__ + ": " + str(exc)
    out["ssh_state"] = writer.ssh_state.value
    out["job_state"] = writer.job_state.value
    out["snapshot"] = subject["snapshot"]()
    return out


def _progress_callback(world, payload):
    """Grava o dicionário de progresso recebido do monitor."""
    world.rec.add("progress", payload=dict(payload), keys=list(payload))


def _failing_callback(world, payload):
    """Grava o progresso e falha, para provar que a exceção do callback sobe igual nos dois lados."""
    world.rec.add("progress", payload=dict(payload), keys=list(payload))
    detail = getattr(world, "callback_message", "")
    raise RuntimeError("callback de progresso falhou" + (": " + detail if detail else ""))


def play(scenario, build):
    """Roda um cenário contra o objeto criado por `build` e devolve o relato completo."""
    world = World(scenario)
    world.progress_callback = lambda payload: _progress_callback(world, payload)
    world.failing_callback = lambda payload: _failing_callback(world, payload)
    subject = build(scenario, world)
    writer = subject["writer"]
    world.rec.probe = lambda: [writer.ssh_state.value, writer.job_state.value, subject["action"]()]
    steps = []
    for step in scenario.get("steps", []):
        steps.append(run_step(step, subject, world, steps))
    return {
        "events": world.rec.events,
        "steps": steps,
        "nsdchat_path": writer.nsdchat_path,
        "responses_used": world.script.used,
    }


# === DUBLES: fim ===
# isort: on

MARK_START = "# === DUBLES: início"
MARK_END = "# === DUBLES: fim ==="
SCENARIOS_FILE = "_p5_cenarios.json"
MASK = "***"

# Driver do legado: instala os dublês nos módulos do legado, zera o P5Tracker (com os valores que a
# classe tinha ao ser importada) e roda cada cenário com um LTOWriter novo.
LEGACY_DRIVER = """
import copy as _copy
import json as _json_file
import sys as _sys_mod

import logger as _legacy_logger
import lto_writer as _lto

_T = _lto.P5Tracker
_FIELDS = ("current_action", "active_job_id", "active_job_info", "last_commands", "last_command_time",
           "last_output", "last_status", "history")
_PRISTINE = {name: _copy.deepcopy(getattr(_T, name)) for name in _FIELDS}


def _capture_log(world, simple_msg, complex_msg="", level="INFO"):
    world.rec.add("log", level=level.upper(), msg=simple_msg, dev=complex_msg)
    return ""


def _legacy_build(scenario, world):
    for name in _FIELDS:
        setattr(_T, name, _copy.deepcopy(_PRISTINE[name]))
    _legacy_logger.logger.log = lambda *args, **kwargs: _capture_log(world, *args, **kwargs)
    _lto.time = world.clock
    _lto.datetime = world.clock
    _lto.subprocess.run = world.runner
    _sys_mod.modules["paramiko"] = world.paramiko
    _lto.os = OsShim(world)
    config = _copy.deepcopy(scenario.get("config", {}))
    writer = _lto.LTOWriter(config, dry_run=scenario.get("dry_run", False))
    return {"writer": writer, "tracker": _T, "snapshot": _T.get_snapshot, "action": lambda: _T.current_action}


with open(__SCENARIOS__, encoding="utf-8") as _handle:
    _scenarios = _json_file.load(_handle)
golden_emit({"pristine": _PRISTINE, "results": {n: play(s, _legacy_build) for n, s in _scenarios.items()}})
"""


def doubles_source() -> str:
    """Devolve o texto do trecho de dublês deste arquivo (o mesmo código que roda aqui em processo)."""
    text = Path(__file__).read_text(encoding="utf-8")
    start = text.index(MARK_START)
    end = text.index(MARK_END, start)
    return text[start:end].replace("  # noqa: E402", "")


def run_legacy(base: Path, scenarios: dict[str, dict[str, Any]], timeout: float = 600.0) -> dict[str, Any]:
    """Roda todos os cenários no legado, em UM subprocesso isolado, e devolve {"pristine", "results"}."""
    sandbox: LegacySandbox = create_sandbox(base, config_ini="[P5]\nip = 203.0.113.9\n")
    scenarios_file = sandbox.root / SCENARIOS_FILE
    scenarios_file.write_text(json.dumps(scenarios, ensure_ascii=True), encoding="utf-8")
    driver = LEGACY_DRIVER.replace("__SCENARIOS__", json.dumps(str(scenarios_file)))
    return sandbox.run(doubles_source() + driver, timeout=timeout).value


class LogCapture(logging.Handler):
    """Guarda todos os registros do app novo e põe as linhas herdadas do legado no gravador do cenário."""

    def __init__(self) -> None:
        """Começa sem gravador; `_new_build` liga o gravador do cenário."""
        super().__init__(level=TRACE)
        self.rec: Recorder | None = None
        self.records: list[dict[str, Any]] = []

    def emit(self, record: logging.LogRecord) -> None:
        """Guarda o registro; se for linha herdada (campo legacy), entra na lista ordenada de eventos."""
        fields = dict(getattr(record, "fields", {}) or {})
        item = {
            "logger": record.name,
            "level": record.levelname,
            "msg": record.getMessage(),
            "dev": getattr(record, "dev", ""),
            "code": getattr(record, "code", ""),
            "fields": fields,
        }
        self.records.append(item)
        if fields.get("legacy") and self.rec is not None:
            self.rec.add("log", level=item["level"], msg=item["msg"], dev=item["dev"])


@contextmanager
def capturing(capture: LogCapture) -> Iterator[None]:
    """Liga a captura na árvore "storio.archiver" em TRACE e devolve tudo ao estado anterior no fim."""
    register_levels()
    root = logging.getLogger("storio.archiver")
    transcript = logging.getLogger("storio.archiver.p5.transcript")
    before = [(logger, logger.level, logger.propagate) for logger in (root, transcript)]
    root.setLevel(TRACE)
    transcript.setLevel(TRACE)
    transcript.propagate = True
    root.addHandler(capture)
    try:
        yield
    finally:
        root.removeHandler(capture)
        for logger, level, propagate in before:
            logger.setLevel(level)
            logger.propagate = propagate


def _new_build(scenario: dict[str, Any], world: World, capture: LogCapture, holder: dict[str, Any]) -> dict:
    """Cria o P5Client com os mesmos dublês, injetados por P5Deps."""
    capture.rec = world.rec
    tracker = P5Tracker(world.clock)
    deps = P5Deps(
        clock=world.clock,
        tracker=tracker,
        env=dict(scenario.get("env", {})),
        runner=world.runner,
        ssh_module=world.paramiko,
        exists=world.exists,
        os_name=scenario.get("os_name", "nt"),
        encoding=scenario.get("locale_encoding", "cp1252"),
    )
    config = copy.deepcopy(scenario.get("config", {}))
    client = P5Client(config, dry_run=scenario.get("dry_run", False), deps=deps)
    holder["client"] = client
    return {
        "writer": client,
        "tracker": tracker,
        "snapshot": tracker.get_snapshot,
        "action": lambda: tracker.current_action,
    }


class NewRun:
    """Resultado de um cenário no app novo: o relato (já em JSON), o cliente e todos os registros de log."""

    def __init__(self, result: dict[str, Any], client: P5Client, records: list[dict[str, Any]]) -> None:
        """Guarda as três partes."""
        self.result = result
        self.client = client
        self.records = records

    def by_code(self, code: str) -> list[dict[str, Any]]:
        """Devolve os registros de log com o código dado."""
        return [record for record in self.records if record["code"] == code]


def run_new(scenario: dict[str, Any]) -> NewRun:
    """Roda um cenário no P5Client, em processo, com os mesmos dublês do legado."""
    capture = LogCapture()
    holder: dict[str, Any] = {}
    with capturing(capture):
        raw = play(scenario, functools.partial(_new_build, capture=capture, holder=holder))
    # Mesmo caminho do legado (golden_emit): JSON com chaves ordenadas e str() para o que não é JSON.
    result = json.loads(json.dumps(raw, ensure_ascii=True, sort_keys=True, default=str))
    return NewRun(result, holder["client"], capture.records)


def mask_password(text: str, config: dict[str, Any]) -> str:
    """Aplica ao texto do legado a diferença declarada 4: senha do awsock trocada por "***"."""
    user, password = config.get("user"), config.get("password")
    if not password or not isinstance(text, str):
        return text
    return text.replace(f"awsock://{user}:{password}@", f"awsock://{user}:{MASK}@")


def normalize_legacy(result: dict[str, Any], scenario: dict[str, Any]) -> dict[str, Any]:
    """Aplica ao relato do legado as diferenças declaradas (senha mascarada nas linhas de log)."""
    result = copy.deepcopy(result)
    config = scenario.get("config", {})
    for event in result["events"]:
        if event["kind"] == "log":
            event["msg"] = mask_password(event["msg"], config)
            event["dev"] = mask_password(event["dev"], config)
    return result


def normalize_new(result: dict[str, Any]) -> dict[str, Any]:
    """Retira do relato novo os kwargs das diferenças declaradas 1 e 2 (creationflags e encoding)."""
    result = copy.deepcopy(result)
    for event in result["events"]:
        if event["kind"] == "local.run":
            event["kwargs"].pop("encoding", None)
            event["kwargs"].pop("creationflags", None)
    return result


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


def events_of(result: dict[str, Any], prefix: str) -> list[dict[str, Any]]:
    """Filtra os eventos do relato pelo começo do tipo (ex.: "ssh.", "local.run", "log")."""
    return [event for event in result["events"] if event["kind"].startswith(prefix)]


def sleeps_of(result: dict[str, Any]) -> list[float]:
    """Devolve as esperas pedidas ao relógio, na ordem."""
    return [event["seconds"] for event in events_of(result, "clock.sleep")]


def compare(legacy_all: dict[str, Any], name: str, scenario: dict[str, Any]) -> NewRun:
    """Compara o relato do legado com o do app novo para um cenário e devolve a execução nova."""
    legacy = normalize_legacy(legacy_all["results"][name], scenario)
    run = run_new(scenario)
    difference = first_difference(legacy, normalize_new(run.result))
    assert not difference, f"cenário {name!r}: legado e novo divergem em {difference}"
    return run


def step_results(result: dict[str, Any]) -> list[Any]:
    """Devolve, por passo, o retorno do método ou o texto da exceção levantada."""
    return [step.get("result", step.get("raised")) for step in result["steps"]]


# --- Catálogo (scanner.py:213-384 do legado x p5/tcl do app novo) ---------------------------------------

CATALOG_FILE = "_p5_catalogo.json"
CATALOG_DEFAULT = {"indexed": False, "status": "unknown", "volumes": [], "btime": "", "size": "", "error": ""}

# Driver do legado: importa o scanner de verdade, troca o writer por um gravador (intercepta
# run_commands) e devolve a lista tcl_commands, o resultado de query_p5_indexing e as linhas de log.
# os.path.basename depende do sistema e a referência é o Windows: o `os` visto pelo scanner é um
# procurador que só troca path.basename por ntpath.basename (função pura, não toca o disco).
CATALOG_DRIVER = """
import json as _json_file
import ntpath as _ntpath
import os as _real_os

import logger as _legacy_logger
import scanner as _scanner


class _PathProxy:
    basename = staticmethod(_ntpath.basename)

    def __getattr__(self, name):
        return getattr(_real_os.path, name)


class _OsProxy:
    path = _PathProxy()

    def __getattr__(self, name):
        return getattr(_real_os, name)


class _Writer:
    def __init__(self, case, report):
        self.case = case
        self.report = report

    def run_commands(self, commands):
        self.report["calls"] += 1
        self.report["commands"] = list(commands)
        self.report["commands_hex"] = [command.encode("utf-8").hex() for command in commands]
        return self.case.get("success", True), self.case.get("stdout", "")


def _catalog_log(report, simple_msg, complex_msg="", level="INFO"):
    report["logs"].append([level.upper(), simple_msg, complex_msg])
    return ""


def _catalog_case(case):
    report = {"calls": 0, "logs": [], "progress": []}
    _legacy_logger.logger.log = lambda *args, **kwargs: _catalog_log(report, *args, **kwargs)
    scan = _scanner.FolderScanner(writer=_Writer(case, report), dry_run=False)
    progress = lambda *args: report["progress"].append(list(args))
    report["results"] = scan.query_p5_indexing(list(case["paths"]), case.get("path_to_job"), progress)
    report["action"] = _scanner.P5Tracker.current_action
    return report


_scanner.os = _OsProxy()
with open(__CASES__, encoding="utf-8") as _handle:
    _cases = _json_file.load(_handle)
golden_emit({name: _catalog_case(case) for name, case in _cases.items()})
"""


def run_legacy_catalog(base: Path, cases: dict[str, dict[str, Any]], timeout: float = 600.0) -> dict:
    """Roda query_p5_indexing do scanner do legado para cada caso, em UM subprocesso isolado."""
    sandbox: LegacySandbox = create_sandbox(base, config_ini="[P5]\nip = 203.0.113.9\n")
    cases_file = sandbox.root / CATALOG_FILE
    cases_file.write_text(json.dumps(cases, ensure_ascii=True), encoding="utf-8")
    driver = CATALOG_DRIVER.replace("__CASES__", json.dumps(str(cases_file)))
    return sandbox.run(driver, timeout=timeout).value


def run_new_catalog(case: dict[str, Any]) -> dict[str, Any]:
    """Monta o mesmo relato do legado com catalog_commands, parse_catalog_lines e parse_catalog_results."""
    paths = list(case["paths"])
    commands = catalog_commands(paths, case.get("path_to_job"))
    report: dict[str, Any] = {
        "commands": commands,
        "commands_hex": [command.encode("utf-8").hex() for command in commands],
    }
    if case.get("success", True):
        stdout = case.get("stdout", "")
        results = {path: dict(CATALOG_DEFAULT) for path in paths}
        results.update(parse_catalog_results(stdout))
        report["results"] = results
        lines = [item for item in parse_catalog_lines(stdout) if item.log_level]
        report["logs"] = [[item.log_level.upper(), item.log_msg, item.log_dev] for item in lines]
    return json.loads(json.dumps(report, ensure_ascii=True, sort_keys=True, default=str))


# --- Montagem de cenários (valores sintéticos; nenhum é credencial ou endereço real) --------------------

P5_PASSWORD = "senha-p5-sintetica"
SSH_PASSWORD = "senha-ssh-sintetica"
P5_IP = "203.0.113.9"
SSH_HOST = "203.0.113.20"
KEY_FILE = "/chaves/id_sintetica"
REMOVE = "<remover>"

# As 14 chaves que o legado monta em main.py:163-178, com os tipos que o config.py do legado entrega.
BASE_CONFIG: dict[str, Any] = {
    "ip": P5_IP,
    "user": "operador",
    "password": P5_PASSWORD,
    "volume": "/Volumes/acervo",
    "nsdchat_path": "",
    "use_ssh": False,
    "ssh_host": SSH_HOST,
    "ssh_port": 22,
    "ssh_user": "suporte",
    "ssh_password": SSH_PASSWORD,
    "ssh_key_path": "",
    "ssh_use_sudo": False,
    "ssh_use_awsock": True,
    "ssh_nsdchat_path": "/usr/local/aw/bin/nsdchat",
}


def local_config(**changes: Any) -> dict[str, Any]:
    """Devolve a configuração base em modo local com as trocas pedidas (REMOVE apaga a chave)."""
    config = {**BASE_CONFIG, **changes}
    return {key: value for key, value in config.items() if value != REMOVE}


def ssh_config(**changes: Any) -> dict[str, Any]:
    """Devolve a configuração base em modo SSH com as trocas pedidas (REMOVE apaga a chave)."""
    return local_config(**{"use_ssh": True, **changes})


def call(name: str, *args: Any, callback: Any = None) -> dict[str, Any]:
    """Monta um passo: chamada de um método do cliente (ou "tracker.metodo") com os argumentos dados."""
    step: dict[str, Any] = {"call": name, "args": list(args)}
    if callback:
        step["callback"] = callback
    return step


def ref(step: int, item: int | None = None) -> dict[str, int]:
    """Aponta para o retorno de um passo anterior (ou para um item dele), resolvido em cada lado."""
    return {"ref": step} if item is None else {"ref": step, "item": item}


def gen(*items: Any) -> dict[str, list[Any]]:
    """Marca um argumento que deve chegar como iterador de uso único (gerador), e não como lista."""
    return {"gen": list(items)}


def scenario(
    steps: list[dict[str, Any]], responses: Any = (), config: dict[str, Any] | None = None, **extra: Any
) -> dict[str, Any]:
    """Monta um cenário: passos, respostas roteirizadas, configuração e os extras (ssh, env, existing...)."""
    built = {"steps": list(steps), "responses": list(responses)}
    built["config"] = dict(BASE_CONFIG if config is None else config)
    built.update(extra)
    return built


def mon(status: str, kb: Any = 0, files: Any = 0, report: str = "") -> str:
    """Monta a linha que o nsdchat devolve para o lote do monitor (format "P5_MON|...")."""
    return f"P5_MON|{status}|{kb}|{files}|{report}\n"

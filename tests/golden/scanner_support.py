"""Apoio do golden da varredura: os MESMOS dublês e o MESMO roteiro rodam no legado e no app novo.

Como funciona:

- o trecho entre as marcas "DUBLES" é autocontido (só biblioteca padrão). Ele roda aqui, em processo, para
  o `FolderScanner` novo, e é copiado como está para o sandbox do legado (ver `harness.py`);
- um cenário é um dicionário JSON: árvore de pastas (já criada no disco pelo teste), mapa de unidade
  ("Y:" -> pasta temporária), modo do writer, respostas roteirizadas do P5 e passos (chamadas de método);
- o relato de cada lado é uma lista ÚNICA e ordenada de eventos (logs herdados, progresso, lotes enviados
  por `writer.run_commands`, criação do pool de threads), mais o retorno de cada passo.

PLATAFORMA. Os caminhos da varredura são de Windows ("Y:\\01_X\\250315_Y") e a referência é o Windows.
O legado usa `pathlib.Path`, `os.path.basename`, `os.path.isdir` e `os.scandir`; no sandbox:

- `scanner.Path` vira `LegacyWinPath`, subclasse do `pathlib.WindowsPath` DE VERDADE (nome, partes,
  ordenação e montagem dos filhos são os do Windows; fora do Windows só o `__new__` é liberado), em que
  só o acesso ao disco (exists, is_dir, iterdir) é redirecionado da unidade "Y:" para a pasta temporária;
- `scanner.os` vira um procurador com `path.basename` do `ntpath` (função pura) e `path.isdir`/`scandir`
  redirecionados do mesmo jeito.

No Windows o redirecionamento também é usado (o CI não tem uma unidade "Y:"), e há ainda um cenário com o
legado 100 % nativo, sem nenhum dublê de caminho (`native=True`, caminhos relativos à pasta de trabalho).
"""

from __future__ import annotations

import concurrent.futures
import copy
import functools
import json
import os
from pathlib import Path
from typing import Any

import pandas as pd

from storio_archiver.p5.client import P5Client, P5Deps
from storio_archiver.p5.tracker import P5Tracker
from storio_archiver.scanner.deps import ScanDeps
from storio_archiver.scanner.service import FolderScanner

from .harness import LegacySandbox, create_sandbox
from .p5_support import LogCapture, capturing, first_difference

__all__ = ["first_difference"]

# isort: off
# === DUBLES: início (trecho autocontido; é copiado como está para o sandbox do legado) ===
import builtins as _builtins  # noqa: E402
import ntpath as _ntpath  # noqa: E402
import os as _os  # noqa: E402
import pathlib as _pathlib  # noqa: E402

NAN_MARK = "@nan"
POOL_ERROR = "pool de threads indisponível (roteiro)"


class Recorder:
    """Lista única e ordenada de tudo o que aconteceu no cenário."""

    def __init__(self):
        """Começa vazio e sem gravar (a gravação liga depois que o writer existe)."""
        self.events = []
        self.live = False

    def add(self, kind, **data):
        """Acrescenta um evento (só depois que a gravação foi ligada)."""
        if self.live:
            self.events.append(dict(data, kind=kind))


def make_exception(spec):
    """Transforma "NomeDaClasse: mensagem" em uma exceção embutida do Python."""
    name, _, message = spec.partition(": ")
    return getattr(_builtins, name)(message)


def map_drive(path, drive_map):
    """Troca a unidade roteirizada ("Y:") pela pasta temporária; outros caminhos ficam como estão."""
    text = _os.fspath(path)
    drive, rest = _ntpath.splitdrive(text)
    for key, root in drive_map.items():
        if drive and key.upper() == drive.upper():
            rest = rest.replace("\\", "/")
            if rest and not rest.startswith("/"):
                rest = "/" + rest
            return root.rstrip("/\\") + rest
    return text


def same_place(left, right):
    """Diz se dois caminhos locais apontam para o mesmo lugar (sem tocar o disco)."""
    return _os.path.normcase(_os.path.normpath(left)) == _os.path.normcase(_os.path.normpath(right))


class BrokenPool:
    """Pool de threads que falha conforme o roteiro: ao ser criado ou no meio do map."""

    def __init__(self, mode):
        """Guarda em que ponto o pool deve falhar."""
        self.mode = mode

    def __enter__(self):
        """Entra no bloco with como o pool de verdade."""
        return self

    def __exit__(self, *exc):
        """Sai do bloco with sem engolir a exceção."""
        return False

    def map(self, fn, items):
        """Mede a primeira pasta e falha, para provar que tudo é medido de novo em sequência."""
        for item in list(items)[:1]:
            fn(item)
        raise RuntimeError(POOL_ERROR)


class ScanWorld:
    """Tudo o que um cenário da varredura precisa: gravador, mapa de unidade, falhas e respostas do P5."""

    def __init__(self, scenario, real_pool):
        """Monta os dublês para um cenário."""
        self.scenario = scenario
        self.rec = Recorder()
        self.drive_map = dict(scenario.get("drive_map", {}))
        self.fs_fail = scenario.get("fs_fail", {})
        self.responses = list(scenario.get("responses", []))
        self.used = 0
        self.real_pool = real_pool

    def fail_for(self, op, local_path):
        """Levanta a exceção do roteiro quando a operação é pedida para um caminho marcado para falhar."""
        for win_path, spec in self.fs_fail.get(op, {}).items():
            if same_place(local_path, map_drive(win_path, self.drive_map)):
                raise make_exception(spec)

    def scandir(self, local_path):
        """Equivale a os.scandir no caminho local, com as falhas do roteiro."""
        self.fail_for("scandir", local_path)
        return _os.scandir(local_path)

    def run_commands(self, commands):
        """Substitui writer.run_commands: grava o lote e devolve a próxima resposta do roteiro."""
        self.rec.add("run_commands", commands=list(commands), hex=[c.encode("utf-8").hex() for c in commands])
        response = self.responses[self.used]
        self.used += 1
        return response.get("success", True), response.get("stdout", "")

    def progress(self, *args):
        """Grava cada aviso de progresso (pct, máximo, mensagem) na ordem."""
        self.rec.add("progress", args=list(args))

    def pool(self, max_workers=None):
        """Substitui ThreadPoolExecutor: grava quantas threads foram pedidas e segue o roteiro."""
        mode = self.scenario.get("pool", "ok")
        self.rec.add("pool", max_workers=max_workers, mode=mode)
        if mode == "raise_on_create":
            raise RuntimeError(POOL_ERROR)
        if mode == "raise_on_map":
            return BrokenPool(mode)
        return self.real_pool(max_workers=max_workers)


class LegacyWinPath(_pathlib.WindowsPath):
    """WindowsPath de verdade para o legado; só o acesso ao disco vai para a pasta temporária."""

    __slots__ = ()
    world = None

    def __new__(cls, *args, **kwargs):
        """Libera a criação fora do Windows (lá o pathlib.WindowsPath recusa ser instanciado)."""
        return object.__new__(cls)

    def _local(self):
        """Devolve o caminho local equivalente (unidade roteirizada trocada pela pasta temporária)."""
        return map_drive(str(self), self.world.drive_map)

    def exists(self, **kwargs):
        """Consulta o caminho local com o Path nativo do sistema."""
        self.world.fail_for("exists", self._local())
        return _pathlib.Path(self._local()).exists()

    def is_dir(self):
        """Consulta o caminho local com o Path nativo do sistema."""
        self.world.fail_for("is_dir", self._local())
        return _pathlib.Path(self._local()).is_dir()

    def iterdir(self):
        """Lista a pasta local e monta cada filho como o pathlib do Windows monta."""
        self.world.fail_for("iterdir", self._local())
        for name in _os.listdir(self._local()):
            yield self._make_child_relpath(name)


class LegacyOsPath:
    """`os.path` do legado no sandbox: basename do Windows e isdir redirecionado."""

    basename = staticmethod(_ntpath.basename)

    def __init__(self, world):
        """Liga o procurador ao cenário."""
        self._world = world

    def isdir(self, path):
        """Equivale a os.path.isdir no caminho local."""
        return _os.path.isdir(map_drive(path, self._world.drive_map))

    def __getattr__(self, name):
        """O resto de os.path é o de verdade."""
        return getattr(_os.path, name)


class LegacyOs:
    """`os` do legado no sandbox: scandir redirecionado e o os.path acima."""

    def __init__(self, world):
        """Liga o procurador ao cenário."""
        self._world = world
        self.path = LegacyOsPath(world)

    def scandir(self, path):
        """Equivale a os.scandir no caminho local (as subpastas já chegam como caminho local)."""
        return self._world.scandir(map_drive(path, self._world.drive_map))

    def __getattr__(self, name):
        """O resto de os é o de verdade."""
        return getattr(_os, name)


def make_frame(pandas, spec):
    """Monta o DataFrame da planilha a partir do JSON do cenário ("@nan" vira NaN de verdade)."""
    if spec is None:
        return None
    if "records" in spec:
        return pandas.DataFrame(spec["records"])
    rows = [[float("nan") if cell == NAN_MARK else cell for cell in row] for row in spec.get("rows", [])]
    return pandas.DataFrame(rows, columns=spec.get("columns"))


def run_scan_step(step, subject, world):
    """Executa um passo (chamada de método do scanner) e devolve o retorno ou a exceção levantada."""
    name = step["call"]
    args = list(step.get("args", []))
    kwargs = dict(step.get("kwargs", {}))
    if "sheet" in step:
        kwargs["df_sheet"] = make_frame(subject["pandas"], step["sheet"])
    if step.get("callback"):
        kwargs["progress_callback"] = world.progress
    world.rec.add("step", call=name)
    out = {"call": name}
    try:
        result = getattr(subject["scanner"], name)(*args, **kwargs)
        out["result"] = result
        if isinstance(result, list) and all(isinstance(item, dict) for item in result):
            out["keys"] = [list(item) for item in result]
    except Exception as exc:
        out["raised"] = type(exc).__name__ + ": " + str(exc)
    out["action"] = subject["action"]()
    return out


def play_scan(scenario, build, real_pool):
    """Roda um cenário contra o scanner criado por `build` e devolve o relato completo."""
    world = ScanWorld(scenario, real_pool)
    subject = build(scenario, world)
    world.rec.live = True
    steps = [run_scan_step(step, subject, world) for step in scenario.get("steps", [])]
    return {
        "events": world.rec.events,
        "steps": steps,
        "responses_used": world.used,
        "snapshot": subject["snapshot"](),
    }


# === DUBLES: fim ===
# isort: on

MARK_START = "# === DUBLES: início"
MARK_END = "# === DUBLES: fim ==="
SCENARIOS_FILE = "_scan_cenarios.json"
DRIVE = "Y:"
VOLUME = "/Volumes/acervo"
P5_PASSWORD = "senha-p5-sintetica"
SNAPSHOT_KEYS = ("current_action", "last_commands", "last_output", "last_status")

# As 14 chaves que a tela do legado monta para a varredura (gui.py:706-721), com valores sintéticos.
P5_CONFIG: dict[str, Any] = {
    "ip": "203.0.113.9",
    "user": "operador",
    "password": P5_PASSWORD,
    "volume": VOLUME,
    "nsdchat_path": "",
    "use_ssh": False,
    "ssh_host": "203.0.113.20",
    "ssh_port": 22,
    "ssh_user": "suporte",
    "ssh_password": "senha-ssh-sintetica",
    "ssh_key_path": "",
    "ssh_use_sudo": False,
    "ssh_use_awsock": True,
    "ssh_nsdchat_path": "/usr/local/aw/bin/nsdchat",
}

# Driver do legado: importa o scanner de verdade, instala os dublês e roda cada cenário.
LEGACY_DRIVER = """
import concurrent.futures as _real_futures
import copy as _copy
import json as _json_file
import types as _types

import pandas as _pandas

import logger as _legacy_logger
import lto_writer as _lto
import scanner as _scanner

_T = _lto.P5Tracker
_FIELDS = ("current_action", "active_job_id", "active_job_info", "last_commands", "last_command_time",
           "last_output", "last_status", "history")
_PRISTINE = {name: _copy.deepcopy(getattr(_T, name)) for name in _FIELDS}
_REAL_PATH, _REAL_OS = _scanner.Path, _scanner.os
_SNAPSHOT_KEYS = __SNAPSHOT_KEYS__


def _capture_log(world, simple_msg, complex_msg="", level="INFO"):
    world.rec.add("log", level=level.upper(), msg=simple_msg, dev=complex_msg)
    return ""


def _legacy_writer(scenario):
    mode = scenario.get("writer", "none")
    if mode == "none":
        return None
    return _lto.LTOWriter(_copy.deepcopy(scenario["config"]), dry_run=(mode == "dry_writer"))


def _legacy_snapshot():
    snap = _T.get_snapshot()
    return dict({key: snap[key] for key in _SNAPSHOT_KEYS}, history=len(snap["history"]))


def _legacy_build(scenario, world):
    for name in _FIELDS:
        setattr(_T, name, _copy.deepcopy(_PRISTINE[name]))
    _legacy_logger.logger.log = lambda *args, **kwargs: _capture_log(world, *args, **kwargs)
    native = scenario.get("native", False)
    _scanner.Path = _REAL_PATH if native else type("ScenarioWinPath", (LegacyWinPath,), {"world": world})
    _scanner.os = _REAL_OS if native else LegacyOs(world)
    _futures = _types.SimpleNamespace(ThreadPoolExecutor=world.pool)
    _scanner.concurrent = _types.SimpleNamespace(futures=_futures)
    _scanner.config.P5_VOLUME = scenario.get("volume", "/Volumes/volume_ocf")
    writer = _legacy_writer(scenario)
    if scenario.get("writer") == "scripted":
        writer.run_commands = world.run_commands
    scan = _scanner.FolderScanner(writer=writer, dry_run=scenario.get("dry_run", False))
    return {"scanner": scan, "pandas": _pandas, "action": lambda: _T.current_action,
            "snapshot": _legacy_snapshot}


with open(__SCENARIOS__, encoding="utf-8") as _handle:
    _scenarios = _json_file.load(_handle)
golden_emit({n: play_scan(s, _legacy_build, _real_futures.ThreadPoolExecutor) for n, s in _scenarios.items()})
"""


def doubles_source() -> str:
    """Devolve o texto do trecho de dublês deste arquivo (o mesmo código que roda aqui em processo)."""
    text = Path(__file__).read_text(encoding="utf-8")
    start = text.index(MARK_START)
    end = text.index(MARK_END, start)
    return text[start:end].replace("  # noqa: E402", "")


def timezone_env() -> dict[str, str]:
    """Repassa o fuso do processo de teste ao legado (a data do archive usa a hora local nos dois lados)."""
    return {"TZ": os.environ["TZ"]} if "TZ" in os.environ else {}


def make_sandbox(base: Path) -> LegacySandbox:
    """Cria o sandbox do legado com um config.ini sintético."""
    return create_sandbox(base, config_ini=f"[P5]\nip = 203.0.113.9\nvolume = {VOLUME}\n")


def run_legacy_scan(sandbox: LegacySandbox, scenarios: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Roda todos os cenários no scanner do legado, em UM subprocesso isolado."""
    scenarios_file = sandbox.root / SCENARIOS_FILE
    scenarios_file.write_text(json.dumps(scenarios, ensure_ascii=True), encoding="utf-8")
    driver = LEGACY_DRIVER.replace("__SCENARIOS__", json.dumps(str(scenarios_file)))
    driver = driver.replace("__SNAPSHOT_KEYS__", repr(SNAPSHOT_KEYS))
    return sandbox.run(doubles_source() + driver, env=timezone_env(), timeout=300.0).value


class _ScriptedPath(type(Path())):  # type: ignore[misc]
    """Path nativo do app novo com as mesmas falhas roteirizadas que o dublê do legado aplica."""

    __slots__ = ()
    world: ScanWorld | None = None

    def exists(self, **kwargs: Any) -> bool:
        """Falha se o roteiro mandar; senão consulta o disco de verdade."""
        self.world.fail_for("exists", str(self))  # type: ignore[union-attr]
        return super().exists(**kwargs)

    def is_dir(self) -> bool:
        """Falha se o roteiro mandar; senão consulta o disco de verdade."""
        self.world.fail_for("is_dir", str(self))  # type: ignore[union-attr]
        return super().is_dir()

    def iterdir(self) -> Any:
        """Falha se o roteiro mandar; senão lista a pasta de verdade."""
        self.world.fail_for("iterdir", str(self))  # type: ignore[union-attr]
        return super().iterdir()


def _new_writer(scenario: dict[str, Any], world: ScanWorld) -> P5Client | None:
    """Cria o P5Client do cenário (ou None) com o lote interceptado quando o cenário pede."""
    mode = scenario.get("writer", "none")
    if mode == "none":
        return None
    deps = P5Deps(env={}, exists=lambda path: False, os_name="nt", encoding="cp1252")
    client = P5Client(copy.deepcopy(scenario["config"]), dry_run=(mode == "dry_writer"), deps=deps)
    if mode == "scripted":
        client.run_commands = world.run_commands  # type: ignore[method-assign]
    return client


def new_deps(scenario: dict[str, Any], world: ScanWorld) -> ScanDeps:
    """Monta as dependências do scanner novo: mapa de unidade, falhas roteirizadas e pool gravado."""
    if scenario.get("native", False):
        return ScanDeps(executor_factory=world.pool, volume=scenario.get("volume", "/Volumes/volume_ocf"))
    return ScanDeps(
        path_map=world.drive_map,
        # "posix" de propósito, inclusive no Windows: é o modo em que o mapa de unidades é aplicado.
        os_name="posix",
        volume=scenario.get("volume", "/Volumes/volume_ocf"),
        path_factory=type("ScenarioPath", (_ScriptedPath,), {"world": world}),
        scandir=world.scandir,
        executor_factory=world.pool,
    )


def _snapshot(tracker: P5Tracker) -> dict[str, Any]:
    """Resume o rastreador sem os campos de hora (a hora real difere entre os dois processos)."""
    snap = tracker.get_snapshot()
    return dict({key: snap[key] for key in SNAPSHOT_KEYS}, history=len(snap["history"]))


def _new_build(scenario: dict[str, Any], world: ScanWorld, capture: LogCapture, holder: dict) -> dict:
    """Cria o FolderScanner novo com os mesmos dublês do legado."""
    capture.rec = world.rec  # type: ignore[assignment]
    writer = _new_writer(scenario, world)
    deps = new_deps(scenario, world)
    scan = FolderScanner(writer=writer, dry_run=scenario.get("dry_run", False), deps=deps)
    holder.update(scanner=scan, writer=writer, deps=deps)
    tracker = scan.tracker
    return {
        "scanner": scan,
        "pandas": pd,
        "action": lambda: tracker.current_action,
        "snapshot": lambda: _snapshot(tracker),
    }


class NewScan:
    """Resultado de um cenário no app novo: o relato (em JSON), o scanner e todos os registros de log."""

    def __init__(self, result: dict[str, Any], holder: dict[str, Any], records: list[dict[str, Any]]) -> None:
        """Guarda as três partes."""
        self.result = result
        self.scanner: FolderScanner = holder["scanner"]
        self.writer: P5Client | None = holder["writer"]
        self.deps: ScanDeps = holder["deps"]
        self.records = records

    def by_code(self, code: str) -> list[dict[str, Any]]:
        """Devolve os registros de log com o código dado."""
        return [record for record in self.records if record["code"] == code]


def run_new_scan(scenario: dict[str, Any]) -> NewScan:
    """Roda um cenário no FolderScanner novo, em processo, com os mesmos dublês do legado."""
    capture = LogCapture()
    holder: dict[str, Any] = {}
    build = functools.partial(_new_build, capture=capture, holder=holder)
    with capturing(capture):
        raw = play_scan(scenario, build, concurrent.futures.ThreadPoolExecutor)
    # Mesmo caminho do legado (golden_emit): JSON com chaves ordenadas e str() para o que não é JSON.
    result = json.loads(json.dumps(raw, ensure_ascii=True, sort_keys=True, default=str))
    return NewScan(result, holder, capture.records)


def compare_scan(legacy_all: dict[str, Any], name: str, scenario: dict[str, Any]) -> NewScan:
    """Compara o relato do legado com o do app novo para um cenário e devolve a execução nova."""
    run = run_new_scan(scenario)
    difference = first_difference(legacy_all[name], run.result)
    assert not difference, f"cenário {name!r}: legado e novo divergem em {difference}"
    return run


# --- Montagem de cenários e da árvore de pastas ---------------------------------------------------------


def step(call: str, *args: Any, callback: bool = False, **extra: Any) -> dict[str, Any]:
    """Monta um passo: chamada de um método público do scanner com os argumentos dados."""
    built: dict[str, Any] = {"call": call, "args": list(args)}
    if callback:
        built["callback"] = True
    built.update(extra)
    return built


def scan_step(text: str, sheet: Any = None, expand: bool = True, callback: bool = True) -> dict[str, Any]:
    """Monta o passo scan_and_compare com a planilha (JSON), a opção de expandir e o progresso gravado."""
    return step("scan_and_compare", text, callback=callback, sheet=sheet, kwargs={"expand_subdirs": expand})


def scenario(steps: list[dict[str, Any]], tree: Path | None = None, **extra: Any) -> dict[str, Any]:
    """Monta um cenário: passos, a unidade "Y:" apontada para a árvore e os extras (writer, respostas...)."""
    built: dict[str, Any] = {"steps": list(steps), "volume": VOLUME, "config": dict(P5_CONFIG)}
    built["drive_map"] = {DRIVE: str(tree)} if tree is not None else {}
    built.update(extra)
    return built


def sheet(rows: list[list[Any]], columns: list[Any] | None = None) -> dict[str, Any]:
    """Monta a planilha do cenário (colunas A a E por padrão)."""
    names = columns if columns is not None else ["Caminho", "Status", "Job ID", "Data", "Tamanho"]
    return {"columns": names, "rows": rows}


def p5(win_path: str) -> str:
    """Devolve o caminho P5 de um caminho "Y:\\..." com o volume sintético dos cenários."""
    return VOLUME + win_path[2:].replace("\\", "/")


def result_line(
    win_path: str, status: str = "indexed", vol: str = "", btime: str = "", size: str = "0"
) -> str:
    """Monta a linha "RESULT|..." que a proc check_entry devolve para um caminho."""
    return f"RESULT|{p5(win_path)}|{status}|{vol}|{btime}|{size}\n"


def write_file(path: Path, size: int) -> None:
    """Cria um arquivo com o tamanho pedido (e as pastas acima dele)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)


def try_symlink(link: Path, target: Path, is_dir: bool) -> bool:
    """Cria um link simbólico quando o sistema permite (no Windows pode faltar o privilégio)."""
    try:
        os.symlink(target, link, target_is_directory=is_dir)
    except (OSError, NotImplementedError):
        return False
    return True


PROJECT = "Y:\\00_NOVOS_NEGOCIOS\\250315_PROGRAMA_Z_MARCO"
PROJECT_FILES = 5  # a.mov, vazio.txt, sub/b.wav, n1/f1.bin e n1/n2/n3/n4/f4.bin (o 4º nível é o último lido)
PROJECT_BYTES = 1000 + 0 + 2500 + 100 + 4000


def _build_project(project: Path) -> None:
    """Cria o projeto principal: arquivos contados, pastas ignoradas, ocultos, 6 níveis e links."""
    write_file(project / "a.mov", 1000)
    write_file(project / "vazio.txt", 0)
    write_file(project / "sub" / "b.wav", 2500)
    write_file(project / "sub" / "CACHE" / "d.bin", 300)
    for ignored in (".DS_Store", ".oculto/x.bin", "Cache/c.tmp", "Render Files/r.mov", "Peak Files/p.pk"):
        write_file(project / ignored, 77)
    for ignored in (".git/config", ".tmp/t", ".Trash/lixo"):
        write_file(project / ignored, 33)
    deep = project / "n1" / "n2" / "n3" / "n4"
    write_file(project / "n1" / "f1.bin", 100)
    write_file(deep / "f4.bin", 4000)
    write_file(deep / "n5" / "f5.bin", 50000)
    write_file(deep / "n5" / "n6" / "f6.bin", 600000)
    (project / "pasta_vazia").mkdir()
    try_symlink(project / "link_arquivo", project / "a.mov", is_dir=False)
    try_symlink(project / "link_pasta", project / "sub", is_dir=True)


def build_tree(root: Path) -> Path:
    """Cria a árvore de pastas dos cenários (raiz -> categorias -> projetos) com tamanhos conhecidos."""
    _build_project(root / "00_NOVOS_NEGOCIOS" / "250315_PROGRAMA_Z_MARCO")
    write_file(root / "00_NOVOS_NEGOCIOS" / "260101_Produção_Ação" / "video.mov", 1234)
    write_file(root / "00_NOVOS_NEGOCIOS" / "sem_data" / "x.bin", 1)
    write_file(root / "00_NOVOS_NEGOCIOS" / ".oculto_proj" / "x", 1)
    write_file(root / "00_NOVOS_NEGOCIOS" / "$lixo" / "x", 1)
    write_file(root / "00_NOVOS_NEGOCIOS" / "solto.txt", 5)
    write_file(root / "01_CLIENTE_A" / "260922_CLIENTE_A_CAMPANHA" / "m.mov", 2048)
    write_file(root / "01_CLIENTE_A" / "260922_CLIENTE_A_CAMPANHA" / "sub" / "n.mov", 1024)
    write_file(root / "01_CLIENTE_A" / "260923_cliente_b_teste" / "a", 10)
    for name in ("b_minusculo", "B_MAIUSCULO", "a_item"):
        (root / "01_CLIENTE_A" / name).mkdir(parents=True)
    (root / "02_VAZIA").mkdir()
    write_file(root / "03_SO_ARQUIVOS" / "arquivo.txt", 9)
    write_file(root / "za_minuscula" / "proj1" / "f", 3)
    write_file(root / "Zb_MAIUSCULA" / "proj2" / "f", 4)
    for hidden in (".oculta/x/f", "$RECYCLE.BIN/y/f", "System Volume Information/z/f", "$outra/w/f"):
        write_file(root / hidden, 2)
    write_file(root / "raiz_solto.txt", 8)
    return root


# Prelúdio dos drivers que importam a TELA do legado: tkinter falso (não há display), gui.py de verdade,
# widgets falsos e um app criado sem rodar o __init__ (que montaria a janela). Troque __NOW__ pela data fixa.
GUI_PRELUDE = """
import ast as _ast
import copy as _copy
import datetime as _datetime
import json as _json_file
import os as _os_mod
import sys as _sys_mod
import types as _types


class _Anything:
    def __init__(self, *args, **kwargs):
        pass

    def __call__(self, *args, **kwargs):
        return _Anything()

    def __getattr__(self, name):
        return _Anything()


class _FakeTk(_types.ModuleType):
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return _Anything


_sys_mod.modules["tkinter"] = _FakeTk("tkinter")
import gui as _gui


class _Widget:
    def __init__(self):
        self.options = {}

    def configure(self, **kwargs):
        self.options.update(kwargs)

    def __setitem__(self, key, value):
        self.options[key] = value

    def insert(self, *args):
        self.options.setdefault("inserted", []).append(list(args[1:]))

    def see(self, *args):
        pass


class _Tree:
    def __init__(self, headings):
        self.headings = dict(headings)
        self.rows = {}

    def heading(self, column, text=None, **kwargs):
        self.headings[column] = text

    def get_children(self):
        return list(self.rows)

    def delete(self, item):
        del self.rows[item]

    def insert(self, parent, index, iid=None, values=(), tags=()):
        self.rows[iid] = {"values": list(values), "tags": list(tags)}

    def item(self, iid, values=(), tags=()):
        self.rows[iid] = {"values": list(values), "tags": list(tags)}

    def yview(self):
        return (0.0, 1.0)

    def yview_moveto(self, fraction):
        pass


class _Root:
    def __init__(self):
        self.clipboard = None

    def clipboard_clear(self):
        self.clipboard = ""

    def clipboard_append(self, text):
        self.clipboard = (self.clipboard or "") + text


class _Dialogs:
    def __init__(self):
        self.calls = []
        self.save_as = ""
        self.asked = None

    def _note(self, kind, *args, **kwargs):
        self.calls.append([kind, *[str(arg) for arg in args]])

    def showinfo(self, *args, **kwargs):
        self._note("info", *args)

    def showwarning(self, *args, **kwargs):
        self._note("warning", *args)

    def showerror(self, *args, **kwargs):
        self._note("error", *args)

    def asksaveasfilename(self, **kwargs):
        self.asked = {"title": kwargs.get("title"), "initialfile": kwargs.get("initialfile"),
                      "defaultextension": kwargs.get("defaultextension")}
        return self.save_as


class _FixedDatetime(_datetime.datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(*__NOW__)


def _headings():
    tree = _ast.parse(open(_os_mod.path.join(_SRC, "gui.py"), encoding="utf-8").read())
    for node in _ast.walk(tree):
        if isinstance(node, _ast.Assign) and isinstance(node.value, _ast.Dict):
            if getattr(node.targets[0], "attr", "") == "tree_headings":
                return _ast.literal_eval(node.value)
    raise RuntimeError("tree_headings não encontrado em gui.py")


def _new_app(dialogs):
    app = object.__new__(_gui.BufalosLTOApp)
    app.scan_results = []
    app.sort_column = None
    app.sort_descending = False
    app.tree_headings = _headings()
    app.tree_scan = _Tree(app.tree_headings)
    app.root = _Root()
    for name in ("lbl_selection_summary", "btn_add_to_sheet", "btn_scan", "scan_progress_bar",
                 "lbl_scan_status", "log_area"):
        setattr(app, name, _Widget())
    _gui.messagebox = dialogs
    _gui.filedialog = dialogs
    _gui.datetime = _FixedDatetime
    return app
"""

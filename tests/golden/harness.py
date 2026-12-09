"""Harness golden: executa o código do legado isolado, sem rede e sem tocar em legado/.

Uso (reutilizável por qualquer área, ex.: config e P5):

    sandbox = create_sandbox(tmp_path, config_ini="[P5]\\nip = 203.0.113.9\\n")
    result = sandbox.run("import config\\ngolden_emit({'ip': config.P5_IP})")
    assert result.value == {"ip": "203.0.113.9"}

O que o harness garante:

- só `legado/Bufalos/src/*.py` é copiado para a pasta temporária (nunca config.ini, .json nem .env);
- o trecho roda em subprocesso (`python -I -X utf8 -B`), com diretório atual na pasta temporária e
  ambiente mínimo (`LegacySandbox.env`), a partir de um arquivo de script (como `python src/main.py`);
- rede bloqueada: `socket.socket.connect`, `connect_ex` e `socket.create_connection` levantam erro, assim
  como envio sem conexão (UDP) e consulta de nome (DNS; IP literal, `localhost` e o nome desta máquina
  passam); qualquer tentativa derruba o teste mesmo que o legado engula a exceção;
- processo filho bloqueado (ele escaparia dos bloqueios): só com `run(..., allow_subprocess=True)`;
- gravação dentro de `legado/` (criar, alterar, apagar, mover, ligar) é bloqueada no subprocesso e
  conferida depois de cada execução;
- o valor devolvido é o JSON impresso na última linha da saída (use `golden_emit(valor)` no trecho).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
LEGACY_ROOT = REPO_ROOT / "legado"
LEGACY_SRC = LEGACY_ROOT / "Bufalos" / "src"
RUNNER_NAME = "_golden_run.py"
BLOCK_LOG_NAME = "_golden_bloqueios.log"
PASSTHROUGH_ENV = ("SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT")

PREAMBLE = '''\
import ipaddress as _ipaddress
import json as _json
import os as _os
import socket as _socket
import sys as _sys

_SRC = {src}
_FORBIDDEN = {forbidden}
_BLOCK_LOG = {block_log}
_ALLOW_SPAWN = {allow_spawn}
_LOCAL_NAMES = ("", "localhost", _socket.gethostname())
_SEND_EVENTS = ("socket.connect", "socket.sendto", "socket.sendmsg")
_DNS_EVENTS = ("socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr")
_SPAWN_EVENTS = ("subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.fork",
                 "os.forkpty", "os.startfile")
_TWO_PATH_EVENTS = ("os.rename", "os.link", "os.symlink")
_WRITE_EVENTS = _TWO_PATH_EVENTS + ("os.mkdir", "os.remove", "os.rmdir", "os.truncate", "os.chmod",
                                    "os.chown", "os.utime", "shutil.rmtree")
_WRITE_FLAGS = _os.O_WRONLY | _os.O_RDWR | _os.O_CREAT | _os.O_TRUNC | _os.O_APPEND


class GoldenBlocked(RuntimeError):
    """Operação proibida pelo harness golden (rede, processo filho ou gravação em legado/)."""


def _golden_note(kind, detail):
    with open(_BLOCK_LOG, "a", encoding="utf-8") as handle:
        handle.write(kind + " " + detail + "\\n")


def _golden_no_network(*args, **kwargs):
    _golden_note("rede", repr(args[-1:]))
    raise GoldenBlocked("REDE BLOQUEADA pelo harness golden")


def _golden_is_local(host):
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    if host is None or host in _LOCAL_NAMES:
        return True
    try:
        _ipaddress.ip_address(str(host).split("%")[0])
    except ValueError:
        return False
    return True


def _golden_is_write(event, args):
    if event in _WRITE_EVENTS:
        return True
    if event != "open":
        return False
    mode, flags = args[1], args[2]
    by_mode = isinstance(mode, str) and any(char in mode for char in "wax+")
    return by_mode or bool(isinstance(flags, int) and flags & _WRITE_FLAGS)


def _golden_in_legacy(value):
    if not isinstance(value, (str, bytes, _os.PathLike)):
        return None
    target = _os.path.realpath(_os.fsdecode(value))
    return target if target == _FORBIDDEN or target.startswith(_FORBIDDEN + _os.sep) else None


def _golden_audit_path(event, args):
    for value in args[: 2 if event in _TWO_PATH_EVENTS else 1]:
        target = _golden_in_legacy(value)
        # Abrir uma pasta de legado/ também é barrado: com dir_fd dá para gravar sem passar o caminho.
        if target and (_golden_is_write(event, args) or (event == "open" and _os.path.isdir(target))):
            _golden_note("gravacao", target)
            raise GoldenBlocked("GRAVAÇÃO EM legado/ BLOQUEADA pelo harness golden: " + target)


def _golden_audit(event, args):
    if event in _SEND_EVENTS and (event == "socket.connect" or args[-1] is not None):
        _golden_no_network(*args)
    if event in _DNS_EVENTS and not _golden_is_local(args[0]):
        _golden_note("rede", "dns " + repr(args[0]))
        raise GoldenBlocked("CONSULTA DE NOME (DNS) BLOQUEADA pelo harness golden")
    if event in _SPAWN_EVENTS and not _ALLOW_SPAWN:
        _golden_note("processo", event + " " + repr(args[:1]))
        raise GoldenBlocked("PROCESSO FILHO BLOQUEADO pelo harness golden (use allow_subprocess=True)")
    if args and (event == "open" or event in _WRITE_EVENTS):
        _golden_audit_path(event, args)


def golden_emit(value):
    """Imprime o resultado do trecho como JSON na última linha da saída."""
    print(_json.dumps(value, ensure_ascii=True, sort_keys=True, default=str))


_socket.socket.connect = _golden_no_network
_socket.socket.connect_ex = _golden_no_network
_socket.create_connection = _golden_no_network
_sys.addaudithook(_golden_audit)
_sys.path.insert(0, _SRC)
# ---- fim do preâmbulo do harness; abaixo, o trecho do teste ----
'''


class LegacyRunError(AssertionError):
    """O subprocesso do legado falhou, tentou usar a rede, criar processo ou alterar legado/."""


@dataclass(frozen=True)
class LegacyResult:
    """Resultado de uma execução do legado no subprocesso."""

    value: Any
    stdout: str
    stderr: str
    returncode: int
    blocked: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class LegacySandbox:
    """Pasta temporária com a cópia de src/*.py do legado e um config.ini sintético."""

    root: Path

    @property
    def src_dir(self) -> Path:
        """Devolve a pasta com a cópia dos módulos do legado."""
        return self.root / "src"

    @property
    def config_file(self) -> Path:
        """Devolve o caminho do config.ini que o legado vai ler (pasta acima de src/)."""
        return self.root / "config.ini"

    @property
    def dotenv_file(self) -> Path:
        """Devolve o caminho do .env que o legado encontra (sempre existe, para isolar a busca)."""
        return self.root / ".env"

    def env(self, extra: Mapping[str, str] | None = None) -> dict[str, str]:
        """Monta o ambiente mínimo do subprocesso, mais as variáveis pedidas pelo teste."""
        temp = str(self.root / "_tmp")
        home = str(self.root / "_home")
        base = {"PATH": os.defpath, "HOME": home, "USERPROFILE": home, "LANG": "C.UTF-8"}
        base.update({"TMPDIR": temp, "TEMP": temp, "TMP": temp})
        # No Windows o gspread lê APPDATA ao ser importado (e o main.py do legado importa o gspread).
        base.update({"APPDATA": home, "LOCALAPPDATA": home})
        base.update({name: os.environ[name] for name in PASSTHROUGH_ENV if name in os.environ})
        base.update(extra or {})
        return base

    def run(
        self,
        snippet: str,
        env: Mapping[str, str] | None = None,
        timeout: float = 60.0,
        check: bool = True,
        allow_blocked: bool = False,
        allow_subprocess: bool = False,
    ) -> LegacyResult:
        """Executa o trecho no subprocesso isolado e devolve o JSON da última linha da saída."""
        runner = self.root / RUNNER_NAME
        runner.write_text(_preamble(self, allow_subprocess) + snippet + "\n", encoding="utf-8")
        block_log = self.root / BLOCK_LOG_NAME
        block_log.unlink(missing_ok=True)
        before = legacy_fingerprint()
        done = subprocess.run(
            [legacy_python(), "-I", "-X", "utf8", "-B", str(runner)],
            cwd=self.root,
            env=self.env(env),
            capture_output=True,
            timeout=timeout,
            check=False,
        )
        assert_legacy_untouched(before)
        stdout = done.stdout.decode("utf-8", "replace")
        stderr = done.stderr.decode("utf-8", "replace")
        blocked = block_log.read_text(encoding="utf-8").splitlines() if block_log.exists() else []
        if blocked and not allow_blocked:
            raise LegacyRunError(f"O legado tentou uma operação bloqueada: {blocked}\n{stderr[-2000:]}")
        if check and done.returncode != 0:
            raise LegacyRunError(f"O legado terminou com código {done.returncode}:\n{stderr[-4000:]}")
        value = _last_json(stdout) if done.returncode == 0 else None
        return LegacyResult(value, stdout, stderr, done.returncode, blocked)


def create_sandbox(base: Path, config_ini: str | bytes | None = None, dotenv: str = "") -> LegacySandbox:
    """Cria a pasta isolada: copia só src/*.py do legado e grava o config.ini e o .env sintéticos."""
    root = (base / "legado_isolado").resolve()
    sandbox = LegacySandbox(root)
    sandbox.src_dir.mkdir(parents=True)
    for name in ("_tmp", "_home"):
        (root / name).mkdir()
    for source in sorted(LEGACY_SRC.glob("*.py")):
        shutil.copyfile(source, sandbox.src_dir / source.name)
    if isinstance(config_ini, bytes):
        sandbox.config_file.write_bytes(config_ini)
    elif config_ini is not None:
        sandbox.config_file.write_bytes(config_ini.encode("utf-8"))
    sandbox.dotenv_file.write_bytes(dotenv.encode("utf-8"))
    return sandbox


def legacy_python() -> str:
    """Devolve o Python do ambiente virtual do repositório (ou o atual, se ele não existir)."""
    for candidate in (REPO_ROOT / ".venv" / "bin" / "python", REPO_ROOT / ".venv" / "Scripts" / "python.exe"):
        if candidate.exists():
            return str(candidate)
    return sys.executable


def legacy_fingerprint() -> dict[str, tuple[int, int]]:
    """Fotografa legado/ (tamanho e data de cada arquivo, fora __pycache__) para provar que nada mudou."""
    snapshot: dict[str, tuple[int, int]] = {}
    for folder, dirs, files in os.walk(LEGACY_ROOT):
        dirs[:] = sorted(name for name in dirs if name != "__pycache__")
        for name in files:
            path = Path(folder) / name
            info = path.stat()
            snapshot[str(path.relative_to(LEGACY_ROOT))] = (info.st_size, info.st_mtime_ns)
    return snapshot


def assert_legacy_untouched(before: Mapping[str, tuple[int, int]]) -> None:
    """Falha se algum arquivo de legado/ foi criado, apagado ou alterado desde a fotografia."""
    after = legacy_fingerprint()
    changed = sorted(name for name in set(before) | set(after) if before.get(name) != after.get(name))
    if changed:
        raise LegacyRunError(f"Arquivos de legado/ foram alterados durante o teste: {changed}")


def _preamble(sandbox: LegacySandbox, allow_subprocess: bool = False) -> str:
    """Monta o preâmbulo do script com os caminhos desta pasta isolada."""
    return PREAMBLE.format(
        allow_spawn=repr(bool(allow_subprocess)),
        src=json.dumps(str(sandbox.src_dir)),
        forbidden=json.dumps(os.path.realpath(LEGACY_ROOT)),
        block_log=json.dumps(str(sandbox.root / BLOCK_LOG_NAME)),
    )


def _last_json(stdout: str) -> Any:
    """Lê o JSON da última linha não vazia da saída do subprocesso."""
    lines = [line for line in stdout.splitlines() if line.strip()]
    if not lines:
        raise LegacyRunError("O legado não imprimiu nenhum resultado (use golden_emit no trecho).")
    try:
        return json.loads(lines[-1])
    except json.JSONDecodeError as exc:
        raise LegacyRunError(f"A última linha da saída não é JSON: {lines[-1][:200]!r}") from exc

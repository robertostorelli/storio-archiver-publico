"""Unidade: transportes (local, SSH, descoberta do nsdchat), P5Deps e P5Client, sem rede."""

from __future__ import annotations

import ast
import locale
import subprocess
import sys
from pathlib import Path
from typing import Any

import paramiko
import pytest

from storio_archiver.core.clock import FakeClock, SystemClock
from storio_archiver.logs import codes
from storio_archiver.logs.context import current_context
from storio_archiver.p5 import client as client_module
from storio_archiver.p5.client import MOCK_OUTPUT, P5Client, P5Deps
from storio_archiver.p5.states import LTOJobState, SSHState
from storio_archiver.p5.tracker import P5Tracker
from storio_archiver.p5.transport import local as local_module
from storio_archiver.p5.transport.base import Exchange, build_stdin, encoded_size, safe_exchange
from storio_archiver.p5.transport.detect import UNIX_PATHS, WINDOWS_PATHS, detect_nsdchat
from storio_archiver.p5.transport.local import LocalTransport
from storio_archiver.p5.transport.ssh import SshTransport

SECRET = "senha-sintetica"
P5_PACKAGE = Path(client_module.__file__).parent
NOWHERE = lambda path: False  # noqa: E731


def test_build_stdin() -> None:
    """O stdin é cada comando em uma linha e "exit" no fim, como o legado monta."""
    assert build_stdin([]) == "\nexit\n"
    assert build_stdin(["a"]) == "a\nexit\n"
    assert build_stdin(["a", "b\nc", ""]) == "a\nb\nc\n\nexit\n"
    with pytest.raises(TypeError):
        build_stdin(["a", 7])  # type: ignore[list-item]


def test_encoded_size_e_safe_exchange() -> None:
    """O registro da troca nunca levanta: texto que não cabe no encoding conta -1 e dado ruim vira None."""
    assert encoded_size("ação", "utf-8") == 6 and encoded_size("ação", "cp1252") == 4
    assert encoded_size("a\u0301", "cp1252") == -1 and encoded_size("a", "encoding-que-nao-existe") == -1
    made = safe_exchange(
        transport="local",
        target="nsdchat",
        stdin_text="a\n",
        stdin_bytes=2,
        success=False,
        output=None,
        stderr=7,
    )
    assert isinstance(made, Exchange) and made.output == "" and made.stderr == "7"
    assert safe_exchange(transport="local") is None


class Probe:
    """Substitui os.path.exists: responde pela lista dada e guarda os caminhos consultados."""

    def __init__(self, *existing: str) -> None:
        """Guarda os caminhos que existem."""
        self.existing = existing
        self.asked: list[str] = []

    def __call__(self, path: str) -> bool:
        """Registra a consulta e responde."""
        self.asked.append(path)
        return path in self.existing


def test_detect_nsdchat_ordem_de_busca() -> None:
    """Config, depois ambiente, depois os caminhos padrão do sistema e, por fim, "nsdchat" no PATH."""
    env = {"NSDCHAT_PATH": "/env/nsdchat"}
    probe = Probe("/cfg/nsdchat", "/env/nsdchat", UNIX_PATHS[0])
    assert detect_nsdchat({"nsdchat_path": "/cfg/nsdchat"}, env, probe, "posix") == "/cfg/nsdchat"
    assert probe.asked == ["/cfg/nsdchat"]
    probe = Probe("/env/nsdchat", UNIX_PATHS[0])
    assert detect_nsdchat({"nsdchat_path": "/cfg/nsdchat"}, env, probe, "posix") == "/env/nsdchat"
    assert probe.asked == ["/cfg/nsdchat", "/env/nsdchat"]
    probe = Probe(UNIX_PATHS[1], WINDOWS_PATHS[0])
    assert detect_nsdchat({"nsdchat_path": ""}, {}, probe, "posix") == UNIX_PATHS[1]
    assert probe.asked == list(UNIX_PATHS)
    probe = Probe(WINDOWS_PATHS[2], UNIX_PATHS[0])
    assert detect_nsdchat({}, {"NSDCHAT_PATH": ""}, probe, "nt") == WINDOWS_PATHS[2]
    assert probe.asked == list(WINDOWS_PATHS)
    probe = Probe(UNIX_PATHS[0])
    assert detect_nsdchat({}, {}, probe, "nt") == "nsdchat"
    assert detect_nsdchat({}, {}, Probe(), "java") == "nsdchat"


def test_detect_nsdchat_caminhos_padrao_do_legado() -> None:
    """As listas de caminhos padrão são as do legado, na mesma ordem."""
    assert WINDOWS_PATHS == (
        r"C:\Program Files\ARCHIWARE\Data_Lifecycle_Management_Suite\bin\nsdchat.exe",
        r"C:\Program Files\ARCHIWARE\P5\bin\nsdchat.exe",
        r"C:\Program Files\ARCHIWARE\P5\bin\nsdchat-64.exe",
    )
    assert UNIX_PATHS == ("/usr/local/aw/bin/nsdchat", "/usr/local/bin/nsdchat")


class Runner:
    """Substitui subprocess.run: guarda cada chamada e devolve (ou levanta) o que foi roteirizado."""

    def __init__(self, *outcomes: Any) -> None:
        """Guarda a fila de resultados."""
        self.outcomes = list(outcomes)
        self.calls: list[tuple[list[str], dict[str, Any]]] = []

    def __call__(self, args: list[str], **kwargs: Any) -> Any:
        """Registra a chamada e responde com o próximo resultado."""
        self.calls.append((list(args), kwargs))
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return subprocess.CompletedProcess(args, 0, outcome, "")


def test_local_transport_argv_e_kwargs() -> None:
    """argv com awsock só fora do localhost; kwargs do legado mais encoding e, no Windows, a flag."""
    config = {"ip": "203.0.113.9", "user": "operador", "password": SECRET}
    runner = Runner("saída\n", "saída\n")
    transport = LocalTransport(config, runner, nsdchat_path="nsdchat.exe", encoding="cp850", os_name="nt")
    assert transport.run(["a", "b"]) == (True, "saída\n")
    args, kwargs = runner.calls[0]
    assert args == ["nsdchat.exe", "-s", f"awsock://operador:{SECRET}@203.0.113.9"]
    assert kwargs == {
        "input": "a\nb\nexit\n",
        "capture_output": True,
        "text": True,
        "check": True,
        "encoding": "cp850",
        "creationflags": 0x08000000,
    }
    posix = LocalTransport({"ip": "localhost", "user": "u", "password": SECRET}, runner, os_name="posix")
    assert posix.run(["a"]) == (True, "saída\n")
    args, kwargs = runner.calls[1]
    assert args == ["nsdchat"] and "creationflags" not in kwargs
    assert kwargs["encoding"] == posix.text_encoding()
    assert local_module.default_text_encoding(False) == locale.getencoding()
    assert local_module.default_text_encoding(True) == "utf-8"
    assert local_module.CREATE_NO_WINDOW == 0x08000000


def test_local_transport_le_a_configuracao_a_cada_lote() -> None:
    """A configuração é lida a cada lote, como no legado (mudar o dicionário muda o próximo argv)."""
    config = {"ip": "localhost", "user": "operador", "password": SECRET}
    runner = Runner("", "")
    transport = LocalTransport(config, runner, encoding="utf-8", os_name="posix")
    transport.run([])
    config["ip"] = "203.0.113.9"
    transport.nsdchat_path = "/outro/nsdchat"
    transport.run([])
    assert runner.calls[0][0] == ["nsdchat"]
    assert runner.calls[1][0] == ["/outro/nsdchat", "-s", f"awsock://operador:{SECRET}@203.0.113.9"]


def test_local_transport_falhas() -> None:
    """Saída diferente de zero devolve stderr (ou stdout); qualquer outra exceção devolve o texto dela."""
    failed = subprocess.CalledProcessError(2, ["nsdchat"], output="no stdout", stderr="no stderr")
    only_stdout = subprocess.CalledProcessError(1, ["nsdchat"], output="só stdout", stderr="")
    nothing = subprocess.CalledProcessError(1, ["nsdchat"], output=None, stderr=None)
    runner = Runner(failed, only_stdout, nothing, FileNotFoundError("nsdchat não existe"))
    transport = LocalTransport({}, runner, encoding="utf-8", os_name="posix")
    assert transport.run(["a"]) == (False, "no stderr")
    assert transport.last_exchange is not None and transport.last_exchange.exit_code == 2
    assert transport.run(["a"]) == (False, "só stdout")
    assert transport.run(["a"]) == (False, None)
    assert transport.run(["a"]) == (False, "nsdchat não existe")
    assert transport.last_exchange.error == "FileNotFoundError: nsdchat não existe"
    assert transport.run(["a", 7]) == (False, "sequence item 1: expected str instance, int found")  # type: ignore[list-item]
    assert len(runner.calls) == 4


def test_local_transport_registro_da_troca_sem_senha() -> None:
    """O registro da troca (log e transcrição) guarda o argv com a senha mascarada."""
    config = {"ip": "203.0.113.9", "user": "operador", "password": SECRET}
    transport = LocalTransport(config, Runner("ok\n"), encoding="utf-8", os_name="posix")
    transport.run(["ação"])
    exchange = transport.last_exchange
    assert exchange is not None and SECRET not in exchange.target
    assert exchange.target == "['nsdchat', '-s', 'awsock://operador:***@203.0.113.9']"
    assert exchange.stdin_text == "ação\nexit\n" and exchange.stdin_bytes == len("ação\nexit\n".encode())
    assert exchange.transport == "local" and exchange.success and exchange.exit_code == 0
    assert transport.close() is None


def test_local_transport_conta_os_bytes_como_saem_no_pipe() -> None:
    """A contagem de bytes da transcrição considera que o modo texto do Windows envia "\\r\\n"."""
    windows = LocalTransport({}, Runner("ok"), encoding="cp1252", os_name="nt")
    windows.run(["ação", "b"])
    assert windows.wire_text("a\nb\r\n") == "a\r\nb\r\r\n"
    assert windows.last_exchange is not None and windows.last_exchange.stdin_bytes == len(
        b"a\xe7\xe3o\r\nb\r\nexit\r\n"
    )
    assert windows.last_exchange.stdin_text == "ação\nb\nexit\n"
    unix = LocalTransport({}, Runner("ok"), encoding="utf-8", os_name="posix")
    unix.run(["ação", "b"])
    assert unix.last_exchange is not None and unix.last_exchange.stdin_bytes == len(
        "ação\nb\nexit\n".encode()
    )


def test_local_transport_com_processo_de_verdade() -> None:
    """Os kwargs servem ao subprocess.run real deste sistema (o Python faz o papel do nsdchat)."""
    transport = LocalTransport({"ip": "localhost"}, nsdchat_path=sys.executable)
    assert transport.run(["print(6 * 7)"]) == (True, "42\n")
    failed = transport.run(["import sys", "sys.stderr.write('falhou')", "sys.exit(3)"])
    assert failed == (False, "falhou")
    assert transport.last_exchange is not None and transport.last_exchange.exit_code == 3
    missing = LocalTransport({}, nsdchat_path=str(Path(sys.executable).with_name("nsdchat-que-nao-existe")))
    success, message = missing.run(["a"])
    assert success is False and message


def test_cliente_com_dependencias_padrao_e_processo_de_verdade() -> None:
    """P5Deps() usa os reais: relógio do sistema, subprocess.run, os.path.exists e rastreador próprio."""
    deps = P5Deps()
    assert isinstance(deps.clock, SystemClock) and deps.runner is subprocess.run
    assert isinstance(deps.tracker, P5Tracker) and deps.ssh_module is None and deps.encoding is None
    client = P5Client({"nsdchat_path": sys.executable, "ip": "localhost"}, deps=deps)
    assert client.nsdchat_path == sys.executable
    assert client.run_commands(["print('% 203.0.113.9')", "print('%')"]) == (True, "203.0.113.9")
    assert deps.tracker.get_snapshot()["last_status"] == "Sucesso"
    client.close()


class Stream:
    """stdin, stdout ou stderr de um exec_command falso."""

    def __init__(self, data: bytes = b"", exit_status: int = 0) -> None:
        """Guarda os bytes a devolver e o código de saída do canal."""
        self.data = data
        self.exit_status = exit_status
        self.channel = self
        self.written: list[str] = []
        self.timeouts: list[int] = []

    def write(self, text: str) -> None:
        """Guarda o que foi escrito."""
        self.written.append(text)

    def flush(self) -> None:
        """Nada a fazer."""

    def settimeout(self, timeout: int) -> None:
        """Guarda o timeout pedido."""
        self.timeouts.append(timeout)

    def read(self) -> bytes:
        """Devolve os bytes roteirizados."""
        return self.data

    def recv_exit_status(self) -> int:
        """Devolve o código de saída roteirizado."""
        return self.exit_status


class Client:
    """Cliente SSH falso: guarda connect e exec_command e responde pela fila do módulo."""

    def __init__(self, module: Module) -> None:
        """Liga o cliente ao módulo falso."""
        self.module = module
        self.closed = False

    def set_missing_host_key_policy(self, policy: Any) -> None:
        """Guarda a política recebida."""
        self.module.log.append(("policy", type(policy).__name__))

    def connect(self, **kwargs: Any) -> None:
        """Guarda os argumentos do connect."""
        self.module.log.append(("connect", kwargs))

    def get_transport(self) -> Any:
        """Devolve este objeto como transporte ativo enquanto não for fechado."""
        return None if self.closed else self

    def is_active(self) -> bool:
        """O transporte fica ativo até o close."""
        return not self.closed

    def exec_command(self, command: str, **kwargs: Any) -> tuple[Stream, Stream, Stream]:
        """Guarda o comando e devolve os três fluxos da próxima resposta."""
        self.module.log.append(("exec", command, kwargs))
        if command == "id -u":
            return Stream(), Stream(self.module.uid), Stream()
        outcome = self.module.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        stdout, stderr, status = outcome
        self.module.stdin = Stream()
        return self.module.stdin, Stream(stdout, status), Stream(stderr)

    def close(self) -> None:
        """Marca o cliente como fechado."""
        self.closed = True
        self.module.log.append(("close",))


class Module:
    """Módulo paramiko falso, só com SSHClient e AutoAddPolicy (sem nenhuma classe de chave)."""

    def __init__(self, *outcomes: Any, uid: bytes = b"501\n") -> None:
        """Guarda a fila de respostas dos lotes e o UID devolvido pelo "id -u"."""
        self.outcomes = list(outcomes)
        self.uid = uid
        self.log: list[tuple[Any, ...]] = []
        self.stdin = Stream()

    def SSHClient(self) -> Client:  # noqa: N802 - mesmo nome do paramiko
        """Cria um cliente falso."""
        self.log.append(("new",))
        return Client(self)

    def AutoAddPolicy(self) -> object:  # noqa: N802 - mesmo nome do paramiko
        """Cria uma política falsa."""
        return self


SSH_CONFIG = {"ssh_host": "203.0.113.20", "ssh_user": "suporte", "ssh_password": "x", "user": "operador"}


def test_ssh_transport_estados_e_comando() -> None:
    """Conecta, descobre que não é root, envia o lote e avisa cada troca de estado ao dono."""
    module = Module((b"% ok\n", b"", 0), (b"", b" falhou \n", 4), OSError("caiu"), (b"de novo\n", b"", 0))
    states: list[SSHState] = []
    config = {**SSH_CONFIG, "password": SECRET}
    transport = SshTransport(config, module, states.append, exists=NOWHERE)
    assert transport.state is SSHState.DISCONNECTED and not module.log
    assert transport.run(["a", "b"]) == (True, "% ok\n")
    assert module.stdin.written == ["a\nb\nexit\n"]
    command = f"/usr/local/aw/bin/nsdchat -s awsock://operador:{SECRET}@127.0.0.1"
    assert module.log == [
        ("new",),
        ("policy", "Module"),
        (
            "connect",
            {
                "hostname": "203.0.113.20",
                "port": 22,
                "username": "suporte",
                "password": "x",
                "pkey": None,
                "timeout": 15,
            },
        ),
        ("exec", "id -u", {}),
        ("exec", command, {"timeout": 30}),
    ]
    assert states == [SSHState.CONNECTING, SSHState.CONNECTED_USER]
    assert transport.run(["a"]) == (False, "falhou")
    assert transport.last_exchange is not None and transport.last_exchange.exit_code == 4
    assert SECRET not in transport.last_exchange.target
    assert transport.run(["a"]) == (False, "Erro SSH: caiu")
    assert transport.state is SSHState.DISCONNECTED and module.log[-1] == ("close",)
    assert transport.run(["a"]) == (True, "de novo\n")
    assert [entry[0] for entry in module.log].count("connect") == 2
    assert [entry for entry in module.log if entry[:2] == ("exec", "id -u")] == [("exec", "id -u", {})] * 2
    transport.close()
    transport.close()
    assert transport.state is SSHState.DISCONNECTED
    assert [entry[0] for entry in module.log].count("close") == 2


def test_ssh_transport_root_pelo_uid_e_sem_callback() -> None:
    """UID 0 no "id -u" vale como root; o transporte funciona sem ninguém ouvindo os estados."""
    module = Module((b"ok", b"", 0), uid=b"0\n")
    transport = SshTransport(SSH_CONFIG, module, exists=NOWHERE)
    assert transport.run([]) == (True, "ok")
    assert transport.state is SSHState.CONNECTED_ROOT
    assert transport.remote_command() == ("/usr/local/aw/bin/nsdchat", "/usr/local/aw/bin/nsdchat")
    masked = SshTransport({**SSH_CONFIG, "password": SECRET, "ssh_nsdchat_path": ""}, module).remote_command()
    assert masked == (f" -s awsock://operador:{SECRET}@127.0.0.1", " -s awsock://operador:***@127.0.0.1")


def test_ssh_transport_chave_com_o_paramiko_instalado(tmp_path: Path) -> None:
    """Com o paramiko real: arquivo que não é chave falha em todos os tipos existentes, sem abrir conexão."""
    key_file = tmp_path / "id_sintetica"
    key_file.write_text("isto não é uma chave privada\n", encoding="utf-8")
    config = {**SSH_CONFIG, "ssh_key_path": str(key_file)}
    states: list[SSHState] = []
    transport = SshTransport(config, paramiko, states.append)
    success, message = transport.run(["a"])
    assert success is False
    assert message == f"Erro SSH: Não foi possível carregar a chave privada de {key_file}"
    assert states == [SSHState.CONNECTING, SSHState.DISCONNECTED, SSHState.DISCONNECTED]
    missing = {**SSH_CONFIG, "ssh_key_path": str(tmp_path / "nao-existe")}
    assert SshTransport(missing, Module((b"ok", b"", 0))).run([]) == (True, "ok")


def test_ssh_transport_importa_o_paramiko_so_ao_conectar(monkeypatch: pytest.MonkeyPatch) -> None:
    """Sem módulo injetado, o paramiko é importado na hora de conectar; falha de import vira "Erro SSH"."""
    transport = SshTransport(SSH_CONFIG)
    monkeypatch.setitem(sys.modules, "paramiko", None)
    success, message = transport.run(["a"])
    assert success is False and message.startswith("Erro SSH: ") and "paramiko" in message
    assert transport.state is SSHState.DISCONNECTED


def _client(runner: Runner, clock: FakeClock, **config: Any) -> P5Client:
    """Cria um cliente em modo local com o executor e o relógio falsos."""
    deps = P5Deps(clock=clock, runner=runner, exists=NOWHERE, env={}, os_name="posix", encoding="utf-8")
    return P5Client({"ip": "localhost", **config}, deps=deps)


def test_cliente_estado_inicial_e_atributos_do_legado() -> None:
    """O cliente nasce desconectado e ocioso, com config, dry_run e nsdchat_path como o LTOWriter."""
    config = {"ip": "localhost"}
    client = _client(Runner(), FakeClock())
    assert client.config == config and client.dry_run is False
    assert client.ssh_state is SSHState.DISCONNECTED and client.job_state is LTOJobState.IDLE
    assert client.nsdchat_path == "nsdchat" and client.last_job_id_inferred is False
    client.nsdchat_path = "/outro/nsdchat"
    client.job_state = LTOJobState.ERROR
    assert client.nsdchat_path == "/outro/nsdchat" and client.job_state is LTOJobState.ERROR
    assert client.deps.tracker.get_snapshot()["history_count"] == 0


def test_cliente_monitor_espera_pelo_relogio_injetado() -> None:
    """As esperas do monitor (5 s) e as leituras de hora passam pelo relógio injetado, sem dormir."""
    clock = FakeClock()
    runner = Runner(
        "P5_MON|waiting|0|0|\n", "P5_MON|running|1024|1|\n", "P5_MON|completed|2048|2|\n", "success\n"
    )
    client = _client(runner, clock)
    seen: list[dict[str, Any]] = []
    result = client.monitor_job(
        job_id="12345",
        total_bytes=4096 * 1024,
        file_count=2,
        write_speed_mb=120.0,
        overhead_per_file=0.05,
        progress_callback=seen.append,
    )
    assert result == (True, "Concluido")
    assert clock.sleeps == [5, 5]
    assert [payload["status"] for payload in seen] == ["waiting", "running", "completed"]
    assert [payload["elapsed"] for payload in seen] == [0, 5, 10]
    assert seen[1]["pct"] == 25 and seen[1]["speed"] == pytest.approx(1 / 5)
    assert client.job_state is LTOJobState.COMPLETED
    assert client.deps.tracker.get_snapshot()["active_job_info"]["updated_at"] == "12:00:10"


def test_cliente_monitor_poe_o_job_no_contexto_do_log() -> None:
    """Durante o monitor, o Job ID fica no contexto do log (vai para o JSONL) e sai ao terminar."""
    seen: list[dict[str, Any]] = []
    client = _client(Runner("P5_MON|completed|1|1|\n", "success\n"), FakeClock())
    assert current_context().get("job_id") is None
    result = client.monitor_job("12345", 1024, 1, 120.0, 0.05, lambda payload: seen.append(current_context()))
    assert result == (True, "Concluido")
    assert seen == [{"job_id": "12345"}] and current_context().get("job_id") is None


def test_cliente_simulacao_espera_meio_segundo_onze_vezes() -> None:
    """Em simulação nada chega ao executor e o monitor pede 11 esperas de 0,5 s ao relógio."""
    clock = FakeClock()
    runner = Runner()
    deps = P5Deps(clock=clock, runner=runner, exists=NOWHERE, env={})
    client = P5Client({"use_ssh": True}, dry_run=True, deps=deps)
    assert client.check_connection() is True
    assert client.check_tape_space("10002", 1024**3) == (True, "Fita online e espaço suficiente (Simulado).")
    assert client.archive_folder("10002", "localhost", "/Volumes/acervo/a") == (True, "99999")
    assert client.run_commands(["x"]) == (True, MOCK_OUTPUT) == (True, "Mock output for dry run")
    assert client.monitor_job("99999", 1024**3, 10, 120.0, 0.05) == (True, "Concluido")
    assert clock.sleeps == [0.5] * 11 and not runner.calls
    assert client.ssh_state is SSHState.DISCONNECTED


def test_cliente_escolhe_o_transporte_pelo_use_ssh() -> None:
    """use_ssh verdadeiro usa o SSH; falso, vazio ou ausente usa o nsdchat local (lido a cada lote)."""
    module = Module((b"por ssh\n", b"", 0))
    runner = Runner("local\n")
    deps = P5Deps(clock=FakeClock(), runner=runner, ssh_module=module, exists=NOWHERE, env={})
    config: dict[str, Any] = {**SSH_CONFIG, "use_ssh": ""}
    client = P5Client(config, deps=deps)
    assert client.run_commands(["a"]) == (True, "local")
    config["use_ssh"] = True
    assert client.run_commands(["a"]) == (True, "por ssh")
    assert client.ssh_state is SSHState.CONNECTED_USER
    client.close()
    assert client.ssh_state is SSHState.DISCONNECTED and module.log[-1] == ("close",)


def test_cliente_converte_caminho_com_o_volume_da_configuracao() -> None:
    """convert_path usa a chave "volume" (ou o padrão do legado quando ela não existe)."""
    client = _client(Runner(), FakeClock(), volume="/Volumes/acervo/")
    assert client.convert_path("Y:\\a\\b") == "/Volumes/acervo/a/b"
    assert client.convert_path("\\\\srv\\a") == "//srv/a"
    assert _client(Runner(), FakeClock()).convert_path("Y:\\a") == "/Volumes/volume_ocf/a"


def _codes_in_source() -> dict[str, set[str]]:
    """Lê (com ast) todo code="..." usado em p5/ e os níveis com que cada código é registrado."""
    found: dict[str, set[str]] = {}
    for path in sorted(P5_PACKAGE.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            for keyword in node.keywords:
                if keyword.arg == "code" and isinstance(keyword.value, ast.Constant):
                    found.setdefault(str(keyword.value.value), set()).add(_level_of(node))
    return found


def _level_of(node: ast.Call) -> str:
    """Descobre o nível de uma chamada de log: inherited/extra(nível, ...), debug(...), timed(...)."""
    name = node.func.attr if isinstance(node.func, ast.Attribute) else ""
    if name in ("inherited", "extra") and node.args and isinstance(node.args[0], ast.Constant):
        return str(node.args[0].value).upper()
    return "DEBUG" if name == "timed" else name.upper()


def test_todo_codigo_do_p5_esta_no_catalogo_com_o_mesmo_nivel() -> None:
    """Cada código usado em p5/ existe em logs/codes.py, com o nível com que é registrado."""
    used = _codes_in_source()
    assert len(used) >= 70
    missing = sorted(code for code in used if not codes.is_known(code))
    assert not missing, f"códigos de p5/ fora do catálogo: {missing}"
    wrong = {
        code: (levels, codes.level_of(code))
        for code, levels in used.items()
        if levels != {codes.level_of(code)}
    }
    assert not wrong, f"nível do catálogo diferente do uso: {wrong}"
    assert codes.level_of("P5-SUBMIT-JOBID-FALLBACK") == "WARNING"
    catalogued = {code for code in codes.CODES if code.startswith(("P5-", "SSH-"))}
    assert catalogued == set(used), sorted(catalogued ^ set(used))

"""Transporte SSH: cliente paramiko reusado entre lotes e um nsdchat remoto por lote (lto_writer.py:225)."""

from __future__ import annotations

import importlib
import os
from collections.abc import Callable, Mapping
from time import perf_counter
from typing import Any

from storio_archiver.p5.journal import LOOPBACK, P5Log, awsock_url, masked_awsock_url
from storio_archiver.p5.states import SSHState
from storio_archiver.p5.transport.base import Exchange, build_stdin, encoded_size, safe_exchange

NAME = "ssh"
DEFAULT_HOST = "192.168.1.11"
DEFAULT_PORT = 22
DEFAULT_USER = "administrador"
DEFAULT_NSDCHAT = "/usr/local/aw/bin/nsdchat"
CONNECT_TIMEOUT = 15
EXEC_TIMEOUT = 30
ROOT_CHECK_COMMAND = "id -u"
STDERR_SAMPLE = 200
# Ordem de tentativa do legado (lto_writer.py:259). Classe que o paramiko não tem mais é pulada.
KEY_CLASSES: tuple[str, ...] = ("RSAKey", "Ed25519Key", "ECDSAKey", "DSSKey")
_SUDO_IGNORED = (
    "Utilitário nsdchat conecta diretamente ao daemon P5 sem requerer sudo "
    "(sudo desativado para garantir integridade do canal stdin)."
)


class SshKeyError(Exception):
    """Nenhum tipo de chave conseguiu ler o arquivo de chave privada."""


class SshTransport:
    """Mantém um cliente SSH enquanto o transporte está ativo e reconecta depois de qualquer exceção."""

    def __init__(
        self,
        config: Mapping[str, Any],
        ssh_module: Any = None,
        on_state: Callable[[SSHState], None] | None = None,
        *,
        exists: Callable[[str], bool] = os.path.exists,
    ) -> None:
        """Guarda a configuração (lida a cada lote) e começa desconectado; nada é aberto aqui."""
        self.config = config
        self.state = SSHState.DISCONNECTED
        self.last_exchange: Exchange | None = None
        self._module = ssh_module
        self._on_state = on_state
        self._exists = exists
        self._client: Any = None
        self._log = P5Log(config, "ssh")

    def remote_command(self) -> tuple[str, str]:
        """Monta o comando remoto real e o de log (senha mascarada); awsock sempre em 127.0.0.1."""
        nsdchat_cmd = self.config.get("ssh_nsdchat_path", DEFAULT_NSDCHAT)
        shown = nsdchat_cmd
        p5_user = self.config.get("user")
        p5_password = self.config.get("password")
        use_awsock = self.config.get("ssh_use_awsock", True)
        if p5_user and p5_password and use_awsock:
            nsdchat_cmd += " -s " + awsock_url(p5_user, p5_password, LOOPBACK)
            shown += " -s " + masked_awsock_url(p5_user, LOOPBACK)
        return nsdchat_cmd, shown

    def run(self, commands: list[str]) -> tuple[bool, str]:
        """Executa um lote no nsdchat remoto; exceção fecha o cliente e devolve "Erro SSH: ..."."""
        started = perf_counter()
        shown, commands_input = "", ""
        try:
            client = self._get_client()
            nsdchat_cmd, shown = self.remote_command()
            commands_input = build_stdin(commands)
            self._log.inherited(
                "debug",
                "Executando nsdchat diretamente sem sudo (canal stdin íntegro).",
                f"cmd={shown}",
                code="SSH-RUN-DIRECT",
            )
            dev = f"nsdchat_cmd={shown}, commands_count={len(commands)}"
            self._log.inherited("debug", "Enviando comandos Tcl via SSH.", dev, code="SSH-RUN-SEND")
            return self._exec(client, nsdchat_cmd, shown, commands_input, started)
        except Exception as exc:
            return self._fail(exc, shown, commands_input, started)

    def close(self) -> None:
        """Fecha a conexão SSH, se houver, e volta ao estado desconectado."""
        if self._client is None:
            return
        try:
            self._client.close()
            dev = f"previous_state={self.state.value}"
            self._log.inherited("info", "Conexão SSH encerrada.", dev, code="SSH-CLOSED")
        except Exception:
            pass
        self._client = None
        self._set_state(SSHState.DISCONNECTED)

    def _exec(
        self, client: Any, nsdchat_cmd: str, shown: str, commands_input: str, started: float
    ) -> tuple[bool, str]:
        """Abre o canal, envia o stdin e lê stdout, stderr e o código de saída, nesta ordem."""
        stdin, stdout, stderr = client.exec_command(nsdchat_cmd, timeout=EXEC_TIMEOUT)
        stdin.write(commands_input)
        stdin.flush()
        stdout.channel.settimeout(EXEC_TIMEOUT)
        stderr.channel.settimeout(EXEC_TIMEOUT)
        stdout_str = stdout.read().decode("utf-8", errors="replace")
        stderr_str = stderr.read().decode("utf-8", errors="replace")
        exit_status = stdout.channel.recv_exit_status()
        stderr_sample = stderr_str.strip()[:STDERR_SAMPLE] if stderr_str.strip() else ""
        dev = (
            f"exit_status={exit_status}, stdout_len={len(stdout_str)}, "
            f"stderr_len={len(stderr_str)}, stderr={stderr_sample!r}"
        )
        self._log.inherited("debug", "Retorno do comando SSH nsdchat.", dev, code="SSH-RETURN")
        failed = exit_status != 0
        self._remember(shown, commands_input, started, not failed, stdout_str, stderr_str, exit_status)
        if failed:
            return False, stderr_str.strip() or stdout_str.strip()
        return True, stdout_str

    def _fail(self, exc: Exception, shown: str, commands_input: str, started: float) -> tuple[bool, str]:
        """Registra a exceção, derruba o cliente (a próxima chamada reconecta) e devolve o erro."""
        self._log.inherited(
            "error", "Exceção na execução de comandos SSH.", f"error={exc!s}", code="SSH-EXCEPTION"
        )
        if self._client is not None:
            try:
                self._client.close()
            except Exception:
                pass
        self._client = None
        self._set_state(SSHState.DISCONNECTED)
        error = f"{type(exc).__name__}: {exc}"
        self._remember(shown, commands_input, started, False, "", error=error)
        return False, f"Erro SSH: {exc!s}"

    def _get_client(self) -> Any:
        """Devolve o cliente ativo ou abre uma conexão nova e descobre se a sessão é root."""
        if self._client is not None:
            if self._is_alive():
                self._log.extra("trace", "Conexão SSH reaproveitada.", code="SSH-REUSE")
                return self._client
            self._drop()
        module = self._module if self._module is not None else importlib.import_module("paramiko")
        host, port, username, password, key_path = self._target()
        self._set_state(SSHState.CONNECTING)
        dev = f"host={host}:{port}, user={username}, key={key_path}"
        self._log.inherited(
            "info", "Estabelecendo conexão SSH com servidor remoto...", dev, code="SSH-CONNECTING"
        )
        client = module.SSHClient()
        client.set_missing_host_key_policy(module.AutoAddPolicy())
        key = self._load_key(module, key_path, password)
        started = perf_counter()
        client.connect(
            hostname=host, port=port, username=username, password=password, pkey=key, timeout=CONNECT_TIMEOUT
        )
        self._client = client
        self._note_connected(key, password, started)
        self._announce(host, username, self._is_root(client, username))
        return client

    def _is_alive(self) -> bool:
        """Diz se o cliente guardado ainda tem transporte ativo (qualquer erro conta como inativo)."""
        try:
            transport = self._client.get_transport()
            if transport and transport.is_active():
                return True
        except Exception:
            pass
        return False

    def _drop(self) -> None:
        """Fecha o cliente que caiu e volta ao estado desconectado, antes de reconectar."""
        try:
            self._client.close()
        except Exception:
            pass
        self._client = None
        self._set_state(SSHState.DISCONNECTED)
        self._log.extra("debug", "Conexão SSH inativa descartada; reconectando.", code="SSH-DROP")

    def _target(self) -> tuple[Any, int, Any, Any, Any]:
        """Lê servidor, porta, usuário, senha e chave com os mesmos padrões encadeados do legado."""
        host = self.config.get("ssh_host") or self.config.get("ip") or DEFAULT_HOST
        port = int(self.config.get("ssh_port") or DEFAULT_PORT)
        username = self.config.get("ssh_user") or self.config.get("user") or DEFAULT_USER
        password = self.config.get("ssh_password") or self.config.get("password") or ""
        key_path = self.config.get("ssh_key_path")
        return host, port, username, password, key_path

    def _load_key(self, module: Any, key_path: Any, password: Any) -> Any:
        """Tenta ler a chave privada como RSA, Ed25519, ECDSA e DSS; sem arquivo de chave devolve None."""
        if not (key_path and self._exists(key_path)):
            return None
        key = None
        for name in KEY_CLASSES:
            key_class = getattr(module, name, None)
            if key_class is None:
                dev = f"classe={name}"
                self._log.extra("debug", "Tipo de chave sem suporte no paramiko.", dev, code="SSH-KEY-SKIP")
                continue
            try:
                key = key_class.from_private_key_file(key_path, password=password)
                self._log.extra("debug", "Chave privada lida.", f"classe={name}", code="SSH-KEY-TRY", ok=True)
                break
            except Exception as exc:
                dev = f"classe={name}, erro={type(exc).__name__}: {exc}"
                self._log.extra("debug", "Tipo de chave não serviu.", dev, code="SSH-KEY-TRY", ok=False)
                continue
        if not key:
            self._set_state(SSHState.DISCONNECTED)
            raise SshKeyError(f"Não foi possível carregar a chave privada de {key_path}")
        return key

    def _note_connected(self, key: Any, password: Any, started: float) -> None:
        """Registra como a conexão autenticou e quanto tempo o connect levou."""
        method = f"chave {type(key).__name__}" if key is not None else "sem chave"
        method += " + senha" if password else " (senha vazia)"
        duration_ms = round((perf_counter() - started) * 1000, 3)
        dev = f"autenticacao={method}, timeout={CONNECT_TIMEOUT}s"
        self._log.extra("debug", "Conexão SSH aberta.", dev, code="SSH-CONNECT-OK", duration_ms=duration_ms)

    def _is_root(self, client: Any, username: Any) -> bool:
        """Diz se a sessão é root: pelo nome do usuário ou pelo "id -u" executado no servidor."""
        if username.strip().lower() == "root":
            self._log.extra("debug", "Sessão root pelo nome do usuário.", code="SSH-ROOT-CHECK", root=True)
            return True
        is_root = False
        try:
            _stdin, stdout, _stderr = client.exec_command(ROOT_CHECK_COMMAND)
            uid = stdout.read().decode("utf-8", errors="replace").strip()
            if uid == "0":
                is_root = True
            dev = f"comando={ROOT_CHECK_COMMAND}, uid={uid!r}"
            self._log.extra("debug", "Verificação de root feita.", dev, code="SSH-ROOT-CHECK", root=is_root)
        except Exception as check_err:
            dev = f"error={check_err}"
            self._log.inherited(
                "debug", "Não foi possível verificar UID do usuário SSH via id -u.", dev, code="SSH-UID-FAIL"
            )
        return is_root

    def _announce(self, host: Any, username: Any, is_root: bool) -> None:
        """Troca o estado para ROOT ou Usuário Comum e registra as mensagens do legado."""
        nsdchat_bin = self.config.get("ssh_nsdchat_path", DEFAULT_NSDCHAT)
        if is_root:
            self._set_state(SSHState.CONNECTED_ROOT)
            msg = "Conexão SSH estabelecida com sucesso. Estado: ROOT (Sudo desnecessário)."
            dev = f"host={host}, user={username}, state={self.state.value}"
            self._log.inherited("success", msg, dev, code="SSH-CONNECTED-ROOT")
            return
        self._set_state(SSHState.CONNECTED_USER)
        if self.config.get("ssh_use_sudo", False):
            dev = f"user={username}, nsdchat={nsdchat_bin}"
            self._log.inherited("info", _SUDO_IGNORED, dev, code="SSH-SUDO-IGNORED")
        msg = "Conexão SSH estabelecida com sucesso. Estado: Usuário Comum."
        dev = f"host={host}, user={username}, state={self.state.value}"
        self._log.inherited("success", msg, dev, code="SSH-CONNECTED-USER")

    def _set_state(self, state: SSHState) -> None:
        """Troca o estado, avisa o dono do transporte e registra a mudança."""
        previous = self.state
        self.state = state
        if self._on_state is not None:
            self._on_state(state)
        if previous is not state:
            dev = f"{previous.value} -> {state.value}"
            self._log.extra("debug", "Estado do SSH mudou.", dev, code="SSH-STATE", ssh_state=state.value)

    def _remember(
        self,
        shown: str,
        commands_input: str,
        started: float,
        success: bool,
        output: str,
        stderr: str = "",
        exit_code: int | None = None,
        error: str = "",
    ) -> None:
        """Guarda a troca deste lote para o log e a transcrição (nunca com a senha)."""
        self.last_exchange = safe_exchange(
            transport=NAME,
            target=self._log.mask(shown),
            stdin_text=commands_input,
            stdin_bytes=encoded_size(commands_input, "utf-8"),
            success=success,
            output=output,
            stderr=stderr,
            exit_code=exit_code,
            duration_ms=round((perf_counter() - started) * 1000, 3),
            error=error,
        )

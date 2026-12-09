"""Transporte local: um processo nsdchat por lote, com os comandos pelo stdin (lto_writer.py:197)."""

from __future__ import annotations

import locale
import os
import subprocess
import sys
from collections.abc import Callable, Mapping
from time import perf_counter
from typing import Any

from storio_archiver.p5.journal import P5Log, awsock_url, masked_awsock_url
from storio_archiver.p5.transport.base import Exchange, build_stdin, encoded_size, safe_exchange
from storio_archiver.p5.transport.detect import FALLBACK

NAME = "local"
LOCAL_HOSTS: tuple[str, ...] = ("localhost", "127.0.0.1")
# No Windows o nsdchat abriria uma janela de console a cada lote; a flag não muda argv nem bytes.
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)


def default_text_encoding(utf8_mode: bool) -> str:
    """Devolve o encoding que o subprocess em modo texto usa sem declarar: UTF-8 no modo UTF-8 do Python."""
    return "utf-8" if utf8_mode else locale.getencoding()


class LocalTransport:
    """Executa o nsdchat desta máquina com subprocess.run, como o legado."""

    def __init__(
        self,
        config: Mapping[str, Any],
        runner: Callable[..., Any] = subprocess.run,
        *,
        nsdchat_path: str = FALLBACK,
        encoding: str | None = None,
        os_name: str = os.name,
    ) -> None:
        """Guarda a configuração (lida a cada lote), o executável e o encoding do texto."""
        self.config = config
        self.nsdchat_path = nsdchat_path
        self.last_exchange: Exchange | None = None
        self._runner = runner
        self._encoding = encoding
        self._os_name = os_name
        self._log = P5Log(config)

    def text_encoding(self) -> str:
        """Devolve o encoding do stdin/stdout: o injetado ou o padrão do Python (o que o legado usava)."""
        return self._encoding or default_text_encoding(bool(sys.flags.utf8_mode))

    def wire_text(self, commands_input: str) -> str:
        """Devolve o texto como ele sai no pipe: no Windows o modo texto troca cada "\\n" por "\\r\\n"."""
        return commands_input.replace("\n", "\r\n") if self._os_name == "nt" else commands_input

    def build_args(self) -> tuple[list[str], list[str]]:
        """Monta o argv real e o argv para log (senha mascarada); "-s awsock" só fora do localhost."""
        cmd_args = [self.nsdchat_path]
        shown = [self.nsdchat_path]
        ip = self.config.get("ip")
        user = self.config.get("user")
        password = self.config.get("password")
        if ip and user and password and ip not in LOCAL_HOSTS:
            cmd_args.extend(["-s", awsock_url(user, password, ip)])
            shown.extend(["-s", masked_awsock_url(user, ip)])
        return cmd_args, shown

    def run_kwargs(self, commands_input: str) -> dict[str, Any]:
        """Monta os argumentos do subprocess.run: os do legado, mais o encoding e a flag do Windows."""
        kwargs: dict[str, Any] = {
            "input": commands_input,
            "capture_output": True,
            "text": True,
            "check": True,
            "encoding": self.text_encoding(),
        }
        if self._os_name == "nt":
            kwargs["creationflags"] = CREATE_NO_WINDOW
        return kwargs

    def run(self, commands: list[str]) -> tuple[bool, str]:
        """Executa um lote e devolve (True, stdout) ou (False, erro), com os mesmos textos do legado."""
        cmd_args, shown = self.build_args()
        started = perf_counter()
        commands_input = ""
        try:
            commands_input = build_stdin(commands)
            dev = f"cmd_args={shown}, input_length={len(commands_input)}"
            self._log.inherited("debug", "Executando nsdchat localmente.", dev, code="P5-LOCAL-RUN")
            result = self._runner(cmd_args, **self.run_kwargs(commands_input))
            self._remember(shown, commands_input, started, True, result.stdout, exit_code=0)
            return True, result.stdout
        except subprocess.CalledProcessError as exc:
            error_msg = exc.stderr or exc.stdout
            dev = f"returncode={exc.returncode}, error={error_msg}"
            self._log.inherited(
                "error", "Erro na execução do nsdchat local.", dev, code="P5-LOCAL-EXIT-ERROR"
            )
            self._remember(shown, commands_input, started, False, exc.stdout, exc.stderr, exc.returncode)
            return False, error_msg
        except Exception as exc:
            dev = f"exception={exc!s}"
            self._log.inherited("error", "Exceção ao executar nsdchat local.", dev, code="P5-LOCAL-EXCEPTION")
            self._remember(shown, commands_input, started, False, "", error=f"{type(exc).__name__}: {exc}")
            return False, str(exc)

    def close(self) -> None:
        """Não há nada aberto entre um lote e outro no transporte local."""

    def _remember(
        self,
        shown: list[str],
        commands_input: str,
        started: float,
        success: bool,
        output: Any,
        stderr: Any = "",
        exit_code: int | None = None,
        error: str = "",
    ) -> None:
        """Guarda a troca deste lote para o log e a transcrição (nunca com a senha)."""
        self.last_exchange = safe_exchange(
            transport=NAME,
            target=self._log.mask(shown),
            stdin_text=commands_input,
            stdin_bytes=encoded_size(self.wire_text(commands_input), self.text_encoding()),
            success=success,
            output=output,
            stderr=stderr,
            exit_code=exit_code,
            duration_ms=round((perf_counter() - started) * 1000, 3),
            error=error,
        )

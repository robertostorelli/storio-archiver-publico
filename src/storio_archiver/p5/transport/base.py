"""Contrato dos transportes do nsdchat e o registro de cada troca (para log e transcrição)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

EXIT_LINE = "exit"


def build_stdin(commands: list[str]) -> str:
    """Monta o texto enviado ao nsdchat: os comandos, um por linha, e "exit" no fim (como o legado)."""
    return "\n".join(commands) + "\n" + EXIT_LINE + "\n"


@dataclass(frozen=True)
class Exchange:
    """O que aconteceu em um lote: destino (sem senha), entrada, resposta crua, saída e duração."""

    transport: str
    target: str
    stdin_text: str
    stdin_bytes: int
    success: bool
    output: str
    stderr: str = ""
    exit_code: int | None = None
    duration_ms: float = 0.0
    error: str = ""


class Transport(Protocol):
    """Um jeito de entregar um lote de comandos Tcl a um processo nsdchat."""

    last_exchange: Exchange | None

    def run(self, commands: list[str]) -> tuple[bool, str]:
        """Executa um lote (um processo nsdchat) e devolve (sucesso, saída crua ou erro)."""
        ...

    def close(self) -> None:
        """Libera o que o transporte mantém aberto."""
        ...


def encoded_size(text: str, encoding: str) -> int:
    """Conta os bytes do texto no encoding dado; -1 quando o texto não cabe nesse encoding."""
    try:
        return len(text.encode(encoding))
    except (UnicodeError, LookupError):
        return -1


def safe_exchange(**values: Any) -> Exchange | None:
    """Monta o registro da troca sem nunca levantar (o registro não pode mudar o resultado do lote)."""
    try:
        for name in ("output", "stderr"):
            values[name] = "" if values.get(name) is None else str(values[name])
        return Exchange(**values)
    except Exception:
        return None

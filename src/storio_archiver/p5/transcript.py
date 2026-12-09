"""Transcrição do P5: cada lote enviado ao nsdchat e a resposta crua, no logger p5.transcript."""

from __future__ import annotations

from collections.abc import Callable

from storio_archiver.logs.api import AppLogger, get_logger
from storio_archiver.p5.tcl.scripts import is_monitor_batch
from storio_archiver.p5.transport.base import Exchange

AREA = "p5.transcript"
SENT_MARK = ">>> "
RECEIVED_MARK = "<<< "
ERROR_MARK = "!!! "


class Transcript:
    """Numera os lotes do cliente e grava entrada e resposta; no monitor, resume os ciclos iguais."""

    def __init__(self, logger: AppLogger | None = None, mask: Callable[[str], str] | None = None) -> None:
        """Começa a contagem em zero; `mask` tira a senha do awsock do que o nsdchat devolver."""
        self._logger = logger if logger is not None else get_logger(AREA)
        self._mask: Callable[[str], str] = mask if mask is not None else str
        self._batch = 0
        self._last_monitor: tuple[tuple[str, ...], bool, str, str] | None = None

    @property
    def batch(self) -> int:
        """Devolve o número do último lote registrado (0 antes do primeiro)."""
        return self._batch

    def next_batch(self) -> int:
        """Avança e devolve o número do próximo lote."""
        self._batch += 1
        return self._batch

    def record_simulated(self, batch: int, commands: list[str]) -> None:
        """Registra, em uma linha, um lote que não foi enviado por estar em simulação."""
        self._logger.debug(
            f"Lote {batch} não enviado (simulação).",
            code="P5-TRANSCRIPT-SIMULATED",
            batch=batch,
            transport="simulação",
            commands=len(commands),
        )

    def record(self, batch: int, commands: list[str], exchange: Exchange | None) -> None:
        """Grava o lote completo; lote do monitor igual ao anterior vira uma linha de resumo."""
        if exchange is None:
            self._logger.debug(
                f"Lote {batch} sem registro de troca.", code="P5-TRANSCRIPT-BATCH", batch=batch
            )
            return
        fields = {
            "batch": batch,
            "transport": exchange.transport,
            "commands": len(commands),
            "bytes_in": exchange.stdin_bytes,
            "chars_out": len(exchange.output),
            "duration_ms": exchange.duration_ms,
            "exit_code": exchange.exit_code,
            "success": exchange.success,
        }
        if self._is_repeated_monitor(commands, exchange):
            msg = f"Lote {batch} do monitor: mesma consulta e mesma resposta do ciclo anterior."
            self._logger.debug(msg, code="P5-TRANSCRIPT-SAME", **fields)
            return
        msg = f"Lote {batch} enviado ao nsdchat ({exchange.transport})."
        self._logger.debug(msg, self._body(exchange), code="P5-TRANSCRIPT-BATCH", **fields)

    def _is_repeated_monitor(self, commands: list[str], exchange: Exchange) -> bool:
        """Diz se este é um lote do monitor idêntico (comandos, sucesso, resposta, erro) ao último."""
        if not is_monitor_batch(commands):
            return False
        signature = (tuple(commands), exchange.success, exchange.output, exchange.stderr + exchange.error)
        repeated = signature == self._last_monitor
        self._last_monitor = signature
        return repeated

    def _body(self, exchange: Exchange) -> str:
        """Monta o corpo (sem senha): destino, o stdin enviado, a resposta crua, o stderr e o erro."""
        lines = [f"destino: {exchange.target}"]
        lines += [SENT_MARK + line for line in exchange.stdin_text.splitlines()]
        lines += [RECEIVED_MARK + line for line in exchange.output.splitlines()]
        lines += [ERROR_MARK + "stderr: " + line for line in exchange.stderr.splitlines()]
        if exchange.error:
            lines.append(ERROR_MARK + "exceção: " + exchange.error)
        return self._mask("\n".join(lines))

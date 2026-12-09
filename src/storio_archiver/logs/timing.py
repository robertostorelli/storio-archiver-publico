"""Medição de etapas: registra início, fim e duração em milissegundos."""

from __future__ import annotations

from contextlib import AbstractContextManager
from time import perf_counter
from types import TracebackType
from typing import Any

from storio_archiver.logs.api import AppLogger
from storio_archiver.logs.levels import level_from_name

PHASE_START = "start"
PHASE_END = "end"
PHASE_ERROR = "error"


class Timed(AbstractContextManager[None]):
    """Bloco `with` que registra o início e o fim de uma etapa, com a duração."""

    def __init__(self, logger: AppLogger, msg: str, code: str, level: str, fields: dict[str, Any]) -> None:
        """Guarda o que será registrado; nada é gravado antes de entrar no bloco."""
        self._logger = logger
        self._msg = msg
        self._code = code
        self._level = level_from_name(level)
        self._fields = fields
        self._started = 0.0
        self.duration_ms = 0.0

    def __enter__(self) -> None:
        """Registra o início da etapa e liga o cronômetro."""
        fields = {**self._fields, "phase": PHASE_START}
        self._logger.emit(self._level, f"{self._msg} (início)", "", self._code, fields, caller_depth=2)
        self._started = perf_counter()

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        """Registra o fim (ou a falha) com `duration_ms`; a exceção, se houver, segue adiante."""
        self.duration_ms = round((perf_counter() - self._started) * 1000, 3)
        fields = {**self._fields, "duration_ms": self.duration_ms}
        if exc_type is None:
            fields["phase"] = PHASE_END
            self._logger.emit(self._level, f"{self._msg} (fim)", "", self._code, fields, caller_depth=2)
            return
        fields.update(phase=PHASE_ERROR, error=exc_type.__name__)
        dev = f"{exc_type.__name__}: {exc}"
        self._logger.emit(self._level, f"{self._msg} (falhou)", dev, self._code, fields, caller_depth=2)


def timed(
    logger: AppLogger, msg: str, *, code: str = "", level: str = "debug", **fields: Any
) -> AbstractContextManager[None]:
    """Devolve o bloco `with` que registra início, fim e duration_ms da etapa `msg`."""
    return Timed(logger, msg, code, level, fields)

"""Interface de log usada pelos outros módulos: mensagem simples, detalhe técnico, código e campos."""

from __future__ import annotations

import logging
import sys
from typing import Any

from storio_archiver.logs.context import current_context
from storio_archiver.logs.levels import SUCCESS, TRACE, level_from_name

ROOT_LOGGER = "storio.archiver"
TRANSCRIPT_LOGGER = "storio.archiver.p5.transcript"


def as_text(value: object) -> str:
    """Converte para texto sem levantar: objeto cujo __str__ falha vira um marcador com o tipo."""
    try:
        return str(value)
    except Exception:
        return f"<{type(value).__name__}: texto indisponível>"


class AppLogger:
    """Invólucro fino sobre o logging do Python; nunca formata a mensagem com "%"."""

    __slots__ = ("_area", "_logger")

    def __init__(self, area: str, logger: logging.Logger | None = None) -> None:
        """Liga o invólucro ao logger "storio.archiver.<area>" (ou ao logger informado)."""
        self._area = area.strip(". ")
        name = f"{ROOT_LOGGER}.{self._area}" if self._area else ROOT_LOGGER
        self._logger = logger if logger is not None else logging.getLogger(name)

    @property
    def area(self) -> str:
        """Devolve a área dona deste logger (ex.: "p5")."""
        return self._area

    @property
    def name(self) -> str:
        """Devolve o nome completo do logger (ex.: "storio.archiver.p5")."""
        return self._logger.name

    def is_enabled(self, level: str | int) -> bool:
        """Diz se um registro neste nível seria aceito (para evitar montar texto caro à toa)."""
        number = level if isinstance(level, int) else level_from_name(level)
        return self._logger.isEnabledFor(number)

    def emit(
        self,
        level: int,
        msg: str,
        dev: str,
        code: str,
        fields: dict[str, Any],
        *,
        exc_info: Any = None,
        caller_depth: int = 1,
    ) -> None:
        """Cria o registro; `caller_depth` conta os quadros entre esta chamada e a origem real."""
        if not self._logger.isEnabledFor(level):
            return
        extra = {
            "area": self._area.split(".")[0] or "app",
            "dev": "" if dev is None else as_text(dev),
            "code": "" if code is None else as_text(code),
            "fields": dict(fields),
            "context": current_context(),
        }
        self._logger.log(level, as_text(msg), exc_info=exc_info, stacklevel=1 + caller_depth, extra=extra)

    def log(self, level: str | int, msg: str, dev: str = "", *, code: str = "", **fields: Any) -> None:
        """Registra no nível informado por nome ("debug") ou número."""
        number = level if isinstance(level, int) else level_from_name(level)
        self.emit(number, msg, dev, code, fields, caller_depth=2)

    def trace(self, msg: str, dev: str = "", *, code: str = "", **fields: Any) -> None:
        """Registra um detalhe muito fino (nível TRACE)."""
        self.emit(TRACE, msg, dev, code, fields, caller_depth=2)

    def debug(self, msg: str, dev: str = "", *, code: str = "", **fields: Any) -> None:
        """Registra um detalhe de diagnóstico (nível DEBUG)."""
        self.emit(logging.DEBUG, msg, dev, code, fields, caller_depth=2)

    def info(self, msg: str, dev: str = "", *, code: str = "", **fields: Any) -> None:
        """Registra uma informação (nível INFO)."""
        self.emit(logging.INFO, msg, dev, code, fields, caller_depth=2)

    def success(self, msg: str, dev: str = "", *, code: str = "", **fields: Any) -> None:
        """Registra algo que deu certo (nível SUCCESS)."""
        self.emit(SUCCESS, msg, dev, code, fields, caller_depth=2)

    def warning(self, msg: str, dev: str = "", *, code: str = "", **fields: Any) -> None:
        """Registra um aviso (nível WARNING)."""
        self.emit(logging.WARNING, msg, dev, code, fields, caller_depth=2)

    def error(self, msg: str, dev: str = "", *, code: str = "", **fields: Any) -> None:
        """Registra um erro (nível ERROR)."""
        self.emit(logging.ERROR, msg, dev, code, fields, caller_depth=2)

    def critical(self, msg: str, dev: str = "", *, code: str = "", **fields: Any) -> None:
        """Registra um erro que impede o app de continuar (nível CRITICAL)."""
        self.emit(logging.CRITICAL, msg, dev, code, fields, caller_depth=2)

    def exception(self, msg: str, dev: str = "", *, code: str = "", **fields: Any) -> None:
        """Registra um erro (nível ERROR) com o traceback da exceção que está sendo tratada."""
        current = sys.exc_info()
        exc_info = current if current[0] is not None else None
        self.emit(logging.ERROR, msg, dev, code, fields, exc_info=exc_info, caller_depth=2)


def get_logger(area: str) -> AppLogger:
    """Devolve o logger da área ("p5", "ssh", "sheets", "scanner", "flow", "web", "config", "app"...)."""
    return AppLogger(area)

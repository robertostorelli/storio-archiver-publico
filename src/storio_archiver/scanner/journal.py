"""Diário da varredura: mensagens herdadas do legado e mensagens novas, sempre sem senha de awsock."""

from __future__ import annotations

from collections.abc import Mapping
from contextlib import AbstractContextManager
from typing import Any

from storio_archiver.config.redaction import Redactor
from storio_archiver.logs.api import AppLogger, as_text
from storio_archiver.logs.levels import level_from_name
from storio_archiver.logs.timing import timed
from storio_archiver.p5.journal import LEGACY_FIELD, mask_awsock

AREA = "scanner"
STEP_CODE = "SCAN-STEP"


class MaskedScanLogger(AppLogger):
    """Logger da varredura que mascara a senha do awsock em todo registro (mensagem e detalhe)."""

    __slots__ = ("_config", "_redactor")

    def __init__(self, config: Mapping[str, Any]) -> None:
        """Liga o logger à área "scanner" e à configuração do P5 de onde sai a senha."""
        super().__init__(AREA)
        self._config = config
        self._redactor = Redactor()

    def mask(self, text: object) -> str:
        """Tira a senha do awsock: a da configuração (texto exato) e qualquer "awsock://u:senha@"."""
        exact = mask_awsock(as_text(text), self._config.get("user"), self._config.get("password"))
        return self._redactor.redact(exact)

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
        """Mascara e cria o registro (vale também para o bloco de duração)."""
        safe_dev = "" if dev is None else self.mask(dev)
        super().emit(
            level, self.mask(msg), safe_dev, code, fields, exc_info=exc_info, caller_depth=caller_depth + 1
        )


class ScanLog:
    """Registra as mensagens da varredura; as herdadas do legado levam o campo "legacy"."""

    __slots__ = ("_logger",)

    def __init__(self, config: Mapping[str, Any] | None = None) -> None:
        """Cria o diário; `config` é a configuração do P5 (do writer), usada só para mascarar a senha."""
        self._logger = MaskedScanLogger(config if config is not None else {})

    def mask(self, text: object) -> str:
        """Devolve o texto sem a senha do awsock."""
        return self._logger.mask(text)

    def inherited(self, level: str, msg: str, dev: str = "", *, code: str = "", **fields: Any) -> None:
        """Registra uma mensagem que o legado já gravava: mesmo texto, mesmo detalhe e mesmo nível."""
        fields[LEGACY_FIELD] = True
        self._logger.emit(level_from_name(level), msg, dev, code, fields, caller_depth=2)

    def extra(self, level: str, msg: str, dev: str = "", *, code: str = "", **fields: Any) -> None:
        """Registra uma mensagem nova (que o legado não tinha), sempre com código estável."""
        self._logger.emit(level_from_name(level), msg, dev, code, fields, caller_depth=2)

    def timed(self, msg: str, **fields: Any) -> AbstractContextManager[None]:
        """Devolve o bloco que registra início, fim e duração de uma etapa da varredura (nível DEBUG)."""
        return timed(self._logger, msg, code=STEP_CODE, level="debug", **fields)

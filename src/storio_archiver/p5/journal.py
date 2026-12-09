"""Diário do P5: mensagens herdadas do legado (mesmo texto e nível) e mensagens novas, sem senha."""

from __future__ import annotations

from collections.abc import Mapping
from contextlib import AbstractContextManager
from typing import Any

from storio_archiver.logs.api import AppLogger, as_text
from storio_archiver.logs.levels import level_from_name
from storio_archiver.logs.timing import timed

MASK = "***"
# Campo que marca, no JSONL, as linhas que o legado já gravava (os testes golden comparam só essas).
LEGACY_FIELD = "legacy"
LOOPBACK = "127.0.0.1"


def awsock_url(user: Any, password: Any, host: Any) -> str:
    """Monta a URL awsock exatamente como o legado (lto_writer.py:204 e 319)."""
    return f"awsock://{user}:{password}@{host}"


def masked_awsock_url(user: Any, host: Any) -> str:
    """Monta a mesma URL awsock com a senha trocada por "***", para log e transcrição."""
    return f"awsock://{user}:{MASK}@{host}"


def mask_awsock(text: str, user: Any, password: Any) -> str:
    """Troca "awsock://usuário:senha@" por "awsock://usuário:***@" no texto (cru ou dentro de um repr)."""
    if not password:
        return text
    secret = f"awsock://{user}:{password}@"
    safe = f"awsock://{user}:{MASK}@"
    for form in (secret, repr(secret)[1:-1]):
        text = text.replace(form, safe)
    return text


class MaskedLogger(AppLogger):
    """Logger da área que mascara a senha do awsock em TODO registro (mensagem e detalhe), no único funil."""

    __slots__ = ("_config",)

    def __init__(self, area: str, config: Mapping[str, Any]) -> None:
        """Liga o logger à área e à configuração de onde sai a senha (lida a cada registro)."""
        super().__init__(area)
        self._config = config

    def mask(self, text: object) -> str:
        """Devolve o texto sem a senha do awsock (lida da configuração na hora)."""
        return mask_awsock(as_text(text), self._config.get("user"), self._config.get("password"))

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
        """Mascara e cria o registro; vale também para o bloco de duração (texto da exceção incluso)."""
        safe_dev = "" if dev is None else self.mask(dev)
        super().emit(
            level, self.mask(msg), safe_dev, code, fields, exc_info=exc_info, caller_depth=caller_depth + 1
        )


class P5Log:
    """Registra as mensagens do P5 mascarando a senha do awsock antes de qualquer destino."""

    __slots__ = ("_logger",)

    def __init__(self, config: Mapping[str, Any], area: str = "p5") -> None:
        """Liga o diário à área de log ("p5" ou "ssh") e à configuração de onde sai a senha."""
        self._logger = MaskedLogger(area, config)

    def mask(self, text: object) -> str:
        """Devolve o texto sem a senha do awsock (lida da configuração na hora)."""
        return self._logger.mask(text)

    def inherited(self, level: str, msg: str, dev: str = "", *, code: str = "", **fields: Any) -> None:
        """Registra uma mensagem que o legado já gravava: mesmo texto, mesmo detalhe e mesmo nível."""
        fields[LEGACY_FIELD] = True
        self._emit(level, msg, dev, code, fields)

    def extra(self, level: str, msg: str, dev: str = "", *, code: str = "", **fields: Any) -> None:
        """Registra uma mensagem nova (que o legado não tinha), sempre com código estável."""
        self._emit(level, msg, dev, code, fields)

    def timed(self, msg: str, *, code: str, **fields: Any) -> AbstractContextManager[None]:
        """Devolve o bloco que registra início, fim e duração de uma etapa (nível DEBUG)."""
        return timed(self._logger, msg, code=code, level="debug", **fields)

    def _emit(self, level: str, msg: str, dev: str, code: str, fields: dict[str, Any]) -> None:
        """Entrega ao logger (que mascara); a origem registrada é quem chamou inherited() ou extra()."""
        self._logger.emit(level_from_name(level), msg, dev, code, fields, caller_depth=3)

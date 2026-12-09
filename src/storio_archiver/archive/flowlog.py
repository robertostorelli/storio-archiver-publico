"""Diário do fluxo: mensagens herdadas do legado (log + evento LOG) e mensagens novas, sempre sem senha."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from contextlib import AbstractContextManager
from typing import Any

from storio_archiver.archive.events import LOG, EventCallback, log_payload
from storio_archiver.config.redaction import Redactor
from storio_archiver.config.store import ConfigStore
from storio_archiver.logs.api import AppLogger, as_text
from storio_archiver.logs.levels import level_from_name
from storio_archiver.logs.timing import timed
from storio_archiver.p5.journal import mask_awsock

MASK = "***"
# Campo que marca, no JSONL, as linhas que o legado já gravava (os testes golden comparam só essas).
LEGACY_FIELD = "legacy"
FLOW_AREA = "flow"
SCHEDULER_AREA = "scheduler"
SCHEDULER_PREFIX = "SCHED-"
SECRET_KEYS: tuple[str, ...] = ("password", "ssh_password")
RESULT_LIMIT = 200
CODE_CALL = "FLOW-CALL"
CODE_CALL_RESULT = "FLOW-CALL-RESULT"


def inherited(
    logger: AppLogger, level: str, msg: str, dev: str = "", *, code: str = "", **fields: Any
) -> None:
    """Registra uma linha que o legado já gravava: mesmo texto, mesmo detalhe e mesmo nível."""
    fields[LEGACY_FIELD] = True
    logger.emit(level_from_name(level), msg, dev, code, fields, caller_depth=2)


def describe(value: object) -> str:
    """Resume um retorno para o log: tabela vira contagem; o resto vira repr curto (nunca levanta)."""
    try:
        text = _table_summary(value) or repr(value)
    except Exception:
        # O resumo é só log: um retorno estranho (sem tamanho, repr que falha) não pode derrubar o fluxo.
        text = as_text(value)
    return text if len(text) <= RESULT_LIMIT else text[:RESULT_LIMIT] + "..."


def _table_summary(value: object) -> str:
    """Devolve "tabela com N linhas e M colunas" para um DataFrame; texto vazio se não for tabela."""
    if not (hasattr(value, "columns") and hasattr(value, "shape")):
        return ""
    try:
        return f"tabela com {len(value)} linhas e {len(value.columns)} colunas"  # type: ignore[arg-type, attr-defined]
    except TypeError:
        return ""  # tem colunas e forma mas não tem tamanho: não é tabela, segue para o repr


def payload_keys(payload: object) -> str:
    """Descreve as chaves de um payload para o rastro; o que não é dicionário vira o nome do tipo."""
    return str(list(payload)) if isinstance(payload, dict) else type(payload).__name__


class FlowMasker:
    """Tira as senhas do P5 e do SSH de qualquer texto do fluxo, lendo a configuração na hora."""

    def __init__(self, store: ConfigStore) -> None:
        """Guarda a configuração viva de onde saem as senhas."""
        self._store = store
        self._key: tuple[str, str] | None = None
        self._redactor = Redactor()

    def text(self, value: object) -> str:
        """Devolve o texto sem senha: URL awsock, senha solta e chave privada viram "***"."""
        settings = self._store.current()
        key = (settings.p5_password, settings.ssh_password)
        if key != self._key:
            self._key, self._redactor = key, Redactor(key)
        text = mask_awsock(as_text(value), settings.p5_user, settings.p5_password)
        return self._redactor.redact(text)

    def p5_config(self, config: Mapping[str, Any]) -> dict[str, Any]:
        """Devolve uma cópia do p5_config com as senhas trocadas por "***" (senha vazia segue vazia)."""
        safe = dict(config)
        for key in SECRET_KEYS:
            if safe.get(key):
                safe[key] = MASK
        return safe


class MaskedFlowLogger(AppLogger):
    """Logger da área que mascara mensagem e detalhe de TODO registro (inclusive os blocos de duração)."""

    __slots__ = ("_masker",)

    def __init__(self, area: str, masker: FlowMasker) -> None:
        """Liga o logger à área ("flow" ou "scheduler") e ao mascarador do fluxo."""
        super().__init__(area)
        self._masker = masker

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
        """Mascara e cria o registro; a origem registrada continua sendo quem chamou."""
        safe_dev = "" if dev is None else self._masker.text(dev)
        super().emit(
            level,
            self._masker.text(msg),
            safe_dev,
            code,
            fields,
            exc_info=exc_info,
            caller_depth=caller_depth + 1,
        )


class FlowLog:
    """Equivale ao log() de run_backup_flow: grava no log e emite o evento LOG; o resto é só log novo."""

    def __init__(self, event_callback: EventCallback, masker: FlowMasker) -> None:
        """Liga o diário ao callback de eventos e ao mascarador."""
        self._event_callback = event_callback
        self.masker = masker
        self._flow = MaskedFlowLogger(FLOW_AREA, masker)
        self._scheduler = MaskedFlowLogger(SCHEDULER_AREA, masker)

    def legacy(
        self, msg: str, complex_msg: str = "", level: str = "info", *, code: str = "", **fields: Any
    ) -> None:
        """Registra uma mensagem do legado (mesmo texto e nível) e emite o evento LOG, nessa ordem."""
        fields[LEGACY_FIELD] = True
        self._publish(msg, complex_msg, level, code, fields)

    def notice(
        self, msg: str, complex_msg: str = "", level: str = "info", *, code: str, **fields: Any
    ) -> None:
        """Registra uma mensagem NOVA que a tela precisa ver: log e evento LOG, sem a marca do legado."""
        self._publish(msg, complex_msg, level, code, fields)

    def _publish(self, msg: str, complex_msg: str, level: str, code: str, fields: dict[str, Any]) -> None:
        """Mascara, grava no log da área do código e entrega o evento LOG ao callback."""
        safe_msg, safe_dev = self.masker.text(msg), self.masker.text(complex_msg)
        self._logger(code).emit(level_from_name(level), safe_msg, safe_dev, code, fields, caller_depth=3)
        self._event_callback(LOG, log_payload(safe_msg, level, safe_dev))

    def extra(self, level: str, msg: str, dev: str = "", *, code: str, **fields: Any) -> None:
        """Registra uma mensagem nova (que o legado não tinha): só no log, sem evento, com código estável."""
        self._logger(code).emit(level_from_name(level), msg, dev, code, fields, caller_depth=2)

    def enabled(self, level: str) -> bool:
        """Diz se o nível está ligado (para não montar texto caro à toa)."""
        return self._flow.is_enabled(level)

    def timed(self, msg: str, *, code: str, **fields: Any) -> AbstractContextManager[None]:
        """Devolve o bloco que registra início, fim e duração de uma etapa (nível DEBUG)."""
        return timed(self._logger(code), msg, code=code, level="debug", **fields)

    def call[T](self, label: str, func: Callable[..., T], *args: Any, **kwargs: Any) -> T:
        """Faz uma chamada externa (planilha, P5, disco) registrando método, duração e resultado."""
        with self.timed(f"Chamada externa: {label}", code=CODE_CALL, call=label):
            result = func(*args, **kwargs)
        dev = f"resultado={describe(result)}"
        self.extra("debug", f"Retorno de {label}.", dev, code=CODE_CALL_RESULT, call=label)
        return result

    def _logger(self, code: str) -> AppLogger:
        """Escolhe a área do registro pelo prefixo do código ("SCHED-" vai para o agendador)."""
        return self._scheduler if code.startswith(SCHEDULER_PREFIX) else self._flow

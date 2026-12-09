"""Contexto do log (execução, ciclo, item, job...) guardado por contextvars e copiado para o JSONL."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from types import MappingProxyType
from typing import Any

CONTEXT_KEYS: tuple[str, ...] = (
    "run_id",
    "cycle",
    "item",
    "row",
    "path",
    "job_id",
    "ssh_state",
    "job_state",
)

# Uma ContextVar precisa nascer no módulo; o valor é sempre um mapa imutável, trocado por inteiro.
_CONTEXT: ContextVar[Mapping[str, Any]] = ContextVar(
    "storio_archiver_log_context", default=MappingProxyType({})
)


@contextmanager
def log_context(**fields: Any) -> Iterator[None]:
    """Acrescenta campos ao contexto do log dentro do bloco `with`; valor None retira o campo."""
    merged = dict(_CONTEXT.get())
    for key, value in fields.items():
        if value is None:
            merged.pop(key, None)
        else:
            merged[key] = value
    token = _CONTEXT.set(MappingProxyType(merged))
    try:
        yield
    finally:
        _CONTEXT.reset(token)


def current_context() -> dict[str, Any]:
    """Devolve uma cópia do contexto do log que vale neste ponto (thread ou tarefa atual)."""
    return dict(_CONTEXT.get())

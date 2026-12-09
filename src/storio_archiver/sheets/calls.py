"""Chamada externa instrumentada: cada uso do gspread, das credenciais ou do CSV vai ao log em DEBUG."""

from __future__ import annotations

from collections.abc import Callable
from time import perf_counter
from typing import Any

from storio_archiver.sheets.state import SheetState

MAX_TEXT = 200


def api_call(state: SheetState, method: str, func: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Executa `func(*args, **kwargs)` sem mudar nada e registra método, argumentos, duração e resultado."""
    started = perf_counter()
    try:
        result = func(*args, **kwargs)
    except Exception as exc:
        log_failure(state, method, args, kwargs, elapsed_ms(started), exc)
        raise
    log_success(state, method, args, kwargs, elapsed_ms(started), result)
    return result


def elapsed_ms(started: float) -> float:
    """Devolve os milissegundos passados desde `started` (perf_counter)."""
    return round((perf_counter() - started) * 1000, 3)


def log_success(
    state: SheetState, method: str, args: tuple[Any, ...], kwargs: dict[str, Any], ms: float, result: Any
) -> None:
    """Registra uma chamada que deu certo (DEBUG, SHEETS-API-OK)."""
    summary = describe(result)
    dev = state.mask.text(f"{describe_args(args, kwargs)}, duration_ms={ms}, result={summary}")
    state.log.debug(
        f"Chamada à planilha: {method}",
        dev,
        code="SHEETS-API-OK",
        method=method,
        duration_ms=ms,
        result=state.mask.text(summary),
    )


def log_failure(
    state: SheetState, method: str, args: tuple[Any, ...], kwargs: dict[str, Any], ms: float, exc: Exception
) -> None:
    """Registra uma chamada que levantou exceção (DEBUG, SHEETS-API-FAIL); quem chamou decide o resto."""
    error = state.mask.text(f"{type(exc).__name__}: {safe_str(exc)}")
    dev = state.mask.text(f"{describe_args(args, kwargs)}, duration_ms={ms}, error={error}")
    state.log.debug(
        f"Chamada à planilha falhou: {method}",
        dev,
        code="SHEETS-API-FAIL",
        method=method,
        duration_ms=ms,
        error=error,
    )


def describe_args(args: tuple[Any, ...], kwargs: dict[str, Any]) -> str:
    """Resume os argumentos de uma chamada, na ordem em que foram passados."""
    parts = [describe(value) for value in args]
    parts += [f"{name}={describe(value)}" for name, value in kwargs.items()]
    return f"args=({', '.join(parts)})"


def describe(value: Any) -> str:
    """Resume um valor para o log: texto e número aparecem; lista vira o tamanho; objeto vira o tipo."""
    if value is None or isinstance(value, bool | int | float):
        return repr(value)
    if isinstance(value, str):
        return repr(value if len(value) <= MAX_TEXT else value[:MAX_TEXT] + "…")
    if isinstance(value, list | tuple):
        if all(isinstance(item, str) for item in value) and len(value) <= 3:
            return repr(list(value))
        return f"lista[{len(value)}]"
    return f"<{type(value).__name__}>"


def safe_str(value: object) -> str:
    """Converte para texto sem levantar (o log nunca pode derrubar a chamada)."""
    try:
        return str(value)
    except Exception:
        return f"<{type(value).__name__}: texto indisponível>"

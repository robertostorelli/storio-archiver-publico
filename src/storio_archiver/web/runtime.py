"""Contrato do que a web precisa do app (app/bootstrap.Runtime atende; os testes usam um dublê)."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol


class SettingsLike(Protocol):
    """Chaves da configuração que a web consulta a cada requisição."""

    web_port: int
    web_lan_access: bool
    web_lan_allow_control: bool
    web_password_hash: str
    web_https: bool
    web_language: str
    web_ui_scale: int
    debug: bool


class StoreLike(Protocol):
    """Configuração viva: devolve sempre o instantâneo atual."""

    def current(self) -> SettingsLike:
        """Devolve o instantâneo atual da configuração."""
        ...


class PathsLike(Protocol):
    """Caminhos usados pela web (core.paths.AppPaths atende)."""

    data_dir: Path
    logs_dir: Path
    resource_dir: Path
    config_file: Path


class EventLike(Protocol):
    """Um evento do barramento (core.events.Event atende)."""

    seq: int
    topic: str
    type: str
    data: dict[str, Any]
    ts: float

    def to_dict(self) -> dict[str, Any]:
        """Converte o evento para um dicionário simples (JSON)."""
        ...


class BusLike(Protocol):
    """Barramento de eventos (core.events.EventBus atende)."""

    boot_id: str

    def subscribe(self, callback: Callable[[Any], None]) -> Callable[[], None]:
        """Registra um assinante e devolve a função que cancela a assinatura."""
        ...

    def cursor(self) -> str:
        """Devolve o cursor atual, no formato "<boot_id>:<seq>"."""
        ...

    def since(
        self, cursor: str | None, topics: Iterable[str] | None = None, limit: int = 500
    ) -> tuple[list[Any], str, bool]:
        """Devolve os eventos depois do cursor: (eventos, novo cursor, reset)."""
        ...


class ClockLike(Protocol):
    """Relógio injetável (core.clock.Clock atende)."""

    def now(self) -> datetime:
        """Devolve a hora local atual."""
        ...

    def time(self) -> float:
        """Devolve os segundos desde a época."""
        ...


class RedactorLike(Protocol):
    """Mascarador de segredos (config.redaction.Redactor atende)."""

    def redact(self, text: str) -> str:
        """Devolve o texto com os segredos trocados por "***"."""
        ...


class LoggingLike(Protocol):
    """Estado do log em execução (logs.setup.LoggingRuntime atende)."""

    def levels(self) -> dict[str, str]:
        """Devolve o nível atual de cada destino do log."""
        ...


class RuntimeLike(Protocol):
    """Tudo o que create_app recebe do app, já montado."""

    version: str
    paths: PathsLike
    store: StoreLike
    bus: BusLike
    clock: ClockLike
    redactor: RedactorLike
    logging: LoggingLike
    local_token: str
    mode: str
    services: Any

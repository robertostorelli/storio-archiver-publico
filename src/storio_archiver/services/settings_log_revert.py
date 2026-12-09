"""Nível do log que volta ao padrão sozinho: o prazo de cada destino e a assinatura do TICK."""

from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from storio_archiver.config.model import Settings
from storio_archiver.logs.api import get_logger
from storio_archiver.logs.setup import DEFAULT_LEVEL, SCREEN_LEVEL
from storio_archiver.services.settings_support import (
    INVALID,
    LOG_DESTINATIONS,
    NO_CONFIG,
    SAVED,
    UNCHANGED,
    ClockLike,
    ServiceRuntime,
    level_key,
)

TICK_EVENT = "TICK"  # o evento de 1 s do app.heartbeat (a camada app fica acima: só o nome)
LOG_AREA = "services"
TIME_SPEC = "seconds"


def default_level(settings: Settings, destination: str) -> str:
    """Devolve o nível padrão do destino: o do config.ini ou, sem chave, o padrão de logs/setup.py."""
    key = level_key(destination)
    if not key:
        return SCREEN_LEVEL
    return str(getattr(settings, key, DEFAULT_LEVEL) or DEFAULT_LEVEL)


class LogRevert:
    """Guarda o prazo de cada destino que vai voltar ao padrão; não lê nem grava nada fora dele."""

    def __init__(self, clock: ClockLike) -> None:
        """Começa sem prazo nenhum."""
        self._clock = clock
        self._lock = threading.Lock()
        self._due: dict[str, tuple[datetime, str]] = {}

    def schedule(self, destination: str, default: str, minutes: int) -> None:
        """Marca a volta do destino ao nível `default` daqui a `minutes` minutos."""
        when = self._clock.now() + timedelta(minutes=minutes)
        with self._lock:
            self._due[destination] = (when, default)

    def cancel(self, destination: str) -> None:
        """Esquece o prazo do destino (se houver)."""
        with self._lock:
            self._due.pop(destination, None)

    def due(self, now: datetime) -> list[tuple[str, str]]:
        """Tira e devolve os destinos vencidos, com o nível padrão de cada um."""
        with self._lock:
            ready = [name for name, (when, _level) in self._due.items() if when <= now]
            return [(name, self._due.pop(name)[1]) for name in sorted(ready)]

    def snapshot(self) -> dict[str, str]:
        """Devolve {destino: hora ISO do prazo}."""
        with self._lock:
            return {name: when.isoformat(timespec=TIME_SPEC) for name, (when, _l) in self._due.items()}


class LogReverter:
    """Liga o LogRevert ao barramento: a cada TICK, volta os destinos vencidos e publica."""

    def __init__(self, runtime: ServiceRuntime, publish: Callable[[], None]) -> None:
        """Guarda o runtime e como publicar o retrato; não assina nada ainda."""
        self._runtime = runtime
        self._publish = publish
        self.revert = LogRevert(runtime.clock)
        self._unsubscribe: Callable[[], None] | None = None
        self._lock = threading.Lock()

    def attach(self) -> None:
        """Assina o barramento (uma vez)."""
        with self._lock:
            if self._unsubscribe is None:
                self._unsubscribe = self._runtime.bus.subscribe(self._on_event)

    def detach(self) -> None:
        """Solta a assinatura do barramento; pode ser chamado mais de uma vez."""
        with self._lock:
            unsubscribe, self._unsubscribe = self._unsubscribe, None
        if unsubscribe is not None:
            unsubscribe()

    def _on_event(self, event: Any) -> None:
        """Assinante do barramento: só o TICK interessa."""
        if getattr(event, "type", "") == TICK_EVENT:
            self.revert_due()

    def follow(self, destination: str, code: str, minutes: int, settings: Settings) -> str:
        """Depois de trocar o nível: marca ou esquece o prazo de volta e devolve o mesmo código."""
        if code in (INVALID, NO_CONFIG):
            return code
        wait = max(0, int(minutes or 0))
        before = self.revert.snapshot()
        if wait:
            self.revert.schedule(destination, default_level(settings, destination), wait)
        else:
            self.revert.cancel(destination)
        if code == UNCHANGED and self.revert.snapshot() != before:  # o nível não mudou, o prazo sim
            self._publish()
        return code

    def reset(self, destination: str, settings: Settings, origin: str = "") -> str:
        """Volta agora o destino ao padrão: saved, unchanged ou invalid (destino desconhecido)."""
        live = self._runtime.logging.levels()
        if destination not in LOG_DESTINATIONS or destination not in live:
            return INVALID
        self.revert.cancel(destination)
        default = default_level(settings, destination)
        code = UNCHANGED
        if live[destination] != default:
            self._runtime.logging.set_level(destination, default)
            dev = f"destino={destination} nivel={default} origem='{origin}'"
            get_logger(LOG_AREA).info("Configuração alterada pela tela.", dev, code="SVC-CONFIG-SET")
            code = SAVED
        self._publish()
        return code

    def revert_due(self) -> int:
        """Volta ao padrão cada destino vencido, registra e publica; devolve quantos voltaram."""
        done = 0
        for destination, level in self.revert.due(self._runtime.clock.now()):
            try:
                self._runtime.logging.set_level(destination, level)
            except ValueError:
                continue
            dev = f"destino={destination} nivel={level}"
            get_logger(LOG_AREA).info("O nível do log voltou ao padrão.", dev, code="SVC-CONFIG-LOG-REVERT")
            done += 1
        if done:
            self._publish()
        return done

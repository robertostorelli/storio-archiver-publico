"""Limite de tentativas de senha: depois de alguns erros, a espera cresce a cada novo erro."""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass

from storio_archiver.web.runtime import ClockLike

GLOBAL_KEY = "*"
FREE_ATTEMPTS = 3
GLOBAL_FREE_ATTEMPTS = 20
BASE_DELAY = 2.0
MAX_DELAY = 300.0
FORGET_AFTER = 900.0
MAX_KEYS = 1024


@dataclass
class Attempts:
    """Histórico de erros de uma origem."""

    failures: int = 0
    blocked_until: float = 0.0
    last: float = 0.0


class LoginThrottle:
    """Conta os erros por endereço e no total, e diz quanto falta para tentar de novo."""

    def __init__(
        self, clock: ClockLike, free_attempts: int = FREE_ATTEMPTS, max_delay: float = MAX_DELAY
    ) -> None:
        """Cria o limitador; os `free_attempts` primeiros erros não geram espera."""
        self._clock = clock
        self._free = max(1, free_attempts)
        self._max_delay = max_delay
        self._lock = threading.Lock()
        self._gate = threading.Lock()
        self._attempts: dict[str, Attempts] = {}

    def attempt(self, client: str, check: Callable[[], bool]) -> tuple[bool, float]:
        """Faz uma tentativa por vez e devolve (entrou, espera); com espera pendente, nem confere a senha."""
        with self._gate:
            wait = self.retry_after(client)
            if wait > 0:
                return False, wait
            if check():
                self.success(client)
                return True, 0.0
            self.failure(client)
            return False, 0.0

    def retry_after(self, client: str) -> float:
        """Devolve quantos segundos faltam para este endereço poder tentar (0 = pode agora)."""
        now = self._clock.time()
        with self._lock:
            self._forget(now)
            waits = [
                self._attempts[key].blocked_until - now
                for key in (client, GLOBAL_KEY)
                if key in self._attempts
            ]
        return max(0.0, *waits) if waits else 0.0

    def failure(self, client: str) -> float:
        """Registra um erro e devolve a espera imposta a partir de agora."""
        now = self._clock.time()
        with self._lock:
            self._forget(now)
            if len(self._attempts) >= MAX_KEYS and client not in self._attempts:
                client = GLOBAL_KEY
            delay = self._count(client, self._free, now)
            if client != GLOBAL_KEY:
                delay = max(delay, self._count(GLOBAL_KEY, GLOBAL_FREE_ATTEMPTS, now))
        return delay

    def success(self, client: str) -> None:
        """Zera os erros do endereço depois de uma entrada correta."""
        with self._lock:
            self._attempts.pop(client, None)

    def _count(self, key: str, free: int, now: float) -> float:
        """Soma um erro à chave e calcula a espera: 2 s, 4 s, 8 s... até o teto."""
        entry = self._attempts.setdefault(key, Attempts())
        entry.failures += 1
        entry.last = now
        over = entry.failures - free
        delay = 0.0 if over < 0 else min(BASE_DELAY * (2 ** min(over, 30)), self._max_delay)
        entry.blocked_until = max(entry.blocked_until, now + delay)
        return delay

    def _forget(self, now: float) -> None:
        """Esquece quem não erra há um bom tempo e já cumpriu a espera."""
        old = [k for k, e in self._attempts.items() if now - e.last > FORGET_AFTER and e.blocked_until <= now]
        for key in old:
            del self._attempts[key]

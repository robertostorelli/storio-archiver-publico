"""Formulários: token de uso único (o "não repetir" de cada POST) e mensagens de retorno por sessão."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
from collections import OrderedDict

from storio_archiver.web.runtime import ClockLike

FORM_FIELD = "form_token"
TOKEN_TTL = 43200.0
SPENT_PER_SESSION = 4096
MAX_SESSIONS = 1024
MAX_FLASHES = 20
MAX_TOKEN_CHARS = 200
LEVELS = ("ok", "info", "atencao", "erro")


class FormTokens:
    """Emite tokens assinados e lembra só os já gastos (por sessão, com prazo e teto)."""

    def __init__(
        self, clock: ClockLike, ttl: float = TOKEN_TTL, per_session: int = SPENT_PER_SESSION
    ) -> None:
        """Sorteia a chave da assinatura (só em memória) e guarda o prazo e o teto dos gastos."""
        self._clock = clock
        self._ttl = ttl
        self._per_session = max(1, per_session)
        self._key = secrets.token_bytes(32)
        self._lock = threading.Lock()
        self._spent: OrderedDict[str, OrderedDict[str, float]] = OrderedDict()

    def issue(self, session_id: str) -> str:
        """Devolve um token novo "<aleatório>.<assinatura>" para a sessão; não guarda nada."""
        value = secrets.token_urlsafe(18)
        return f"{value}.{self._sign(session_id, value)}"

    def consume(self, session_id: str, token: str | None) -> bool:
        """Gasta o token: True só na primeira vez, com assinatura e sessão certas."""
        if not session_id or not token or len(token) > MAX_TOKEN_CHARS:
            return False
        value, dot, signature = token.partition(".")
        if not value or not dot or not hmac.compare_digest(signature, self._sign(session_id, value)):
            return False
        now = self._clock.time()
        with self._lock:
            spent = self._spent.setdefault(session_id, OrderedDict())
            self._spent.move_to_end(session_id)
            self._forget_old(spent, now)
            if value in spent:
                return False
            spent[value] = now
            while len(spent) > self._per_session:
                spent.popitem(last=False)
            while len(self._spent) > MAX_SESSIONS:
                self._spent.popitem(last=False)
        return True

    def spent_count(self, session_id: str) -> int:
        """Conta os tokens gastos lembrados para a sessão (para os testes e o diagnóstico)."""
        with self._lock:
            return len(self._spent.get(session_id, ()))

    def _forget_old(self, spent: OrderedDict[str, float], now: float) -> None:
        """Esquece os gastos mais velhos que o prazo (chamado com a trava presa)."""
        while spent:
            value, when = next(iter(spent.items()))
            if now - when <= self._ttl:
                return
            del spent[value]

    def _sign(self, session_id: str, value: str) -> str:
        """Assina o valor junto com a sessão (HMAC-SHA256, em hexadecimal)."""
        message = f"{session_id}\n{value}".encode()
        return hmac.new(self._key, message, hashlib.sha256).hexdigest()


class Flashes:
    """Mensagens de retorno das ações: ficam na memória até a próxima página da mesma sessão."""

    def __init__(self, per_session: int = MAX_FLASHES) -> None:
        """Começa sem mensagens; cada sessão guarda no máximo `per_session`."""
        self._per_session = max(1, per_session)
        self._lock = threading.Lock()
        self._items: OrderedDict[str, list[dict[str, str]]] = OrderedDict()

    def push(self, session_id: str, level: str, text: str, title: str = "", detail: str = "") -> None:
        """Guarda uma mensagem (texto e título em português: são chaves de tradução)."""
        if not session_id or not (text or title):
            return
        item = {
            "level": level if level in LEVELS else "info",
            "title": title,
            "text": text,
            "detail": detail,
        }
        with self._lock:
            items = self._items.setdefault(session_id, [])
            self._items.move_to_end(session_id)
            items.append(item)
            del items[: -self._per_session]
            while len(self._items) > MAX_SESSIONS:
                self._items.popitem(last=False)

    def pop_all(self, session_id: str) -> list[dict[str, str]]:
        """Devolve e apaga as mensagens da sessão, da mais antiga para a mais nova."""
        with self._lock:
            return self._items.pop(session_id, [])

"""Sessões em memória: token aleatório, expiração por inatividade e absoluta."""

from __future__ import annotations

import secrets
import threading
from dataclasses import dataclass

from storio_archiver.web.runtime import ClockLike

KIND_ANON = "anon"
KIND_LOCAL = "local"
KIND_REMOTE = "remote"

MINUTE = 60.0
HOUR = 3600.0
DAY = 86400.0
# (inatividade, absoluta), em segundos, por tipo de sessão.
LIMITS = {
    KIND_ANON: (2 * HOUR, 12 * HOUR),
    KIND_REMOTE: (30 * MINUTE, 12 * HOUR),
    KIND_LOCAL: (7 * DAY, 30 * DAY),
}
MAX_SESSIONS = 512


@dataclass
class Session:
    """Uma sessão do navegador ou da janela."""

    id: str
    kind: str
    csrf: str
    created: float
    seen: float
    client: str = ""
    stamp: str = ""


class SessionStore:
    """Guarda as sessões vivas; nada vai para o disco e tudo some ao fechar o app."""

    def __init__(
        self,
        clock: ClockLike,
        limits: dict[str, tuple[float, float]] | None = None,
        max_sessions: int = MAX_SESSIONS,
    ) -> None:
        """Cria o guarda-sessões com os prazos por tipo e o teto de sessões."""
        self._clock = clock
        self._limits = dict(limits or LIMITS)
        self._max = max_sessions
        self._lock = threading.Lock()
        self._sessions: dict[str, Session] = {}

    def create(self, kind: str, client: str = "", stamp: str = "") -> Session:
        """Abre uma sessão nova; `stamp` guarda o hash da senha com que a pessoa entrou."""
        now = self._clock.time()
        session = Session(secrets.token_urlsafe(32), kind, secrets.token_urlsafe(32), now, now, client, stamp)
        with self._lock:
            self._purge(now)
            self._make_room()
            self._sessions[session.id] = session
        return session

    def get(self, session_id: str | None, touch: bool = True) -> Session | None:
        """Devolve a sessão viva e, se `touch`, marca que ela foi usada agora."""
        if not session_id:
            return None
        now = self._clock.time()
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                return None
            if self._expired(session, now):
                del self._sessions[session_id]
                return None
            if touch:
                session.seen = now
            return session

    def alive(self, session_id: str | None) -> bool:
        """Diz se a sessão ainda vale, sem contar como uso."""
        return self.get(session_id, touch=False) is not None

    def destroy(self, session_id: str | None) -> None:
        """Encerra uma sessão (sair ou troca de sessão ao entrar)."""
        with self._lock:
            self._sessions.pop(session_id or "", None)

    def count(self, kind: str | None = None) -> int:
        """Conta as sessões guardadas (de um tipo ou todas)."""
        with self._lock:
            return sum(1 for s in self._sessions.values() if kind is None or s.kind == kind)

    def _expired(self, session: Session, now: float) -> bool:
        """Diz se a sessão passou do prazo de inatividade ou do prazo absoluto."""
        idle, absolute = self._limits.get(session.kind, (0.0, 0.0))
        return now - session.seen > idle or now - session.created > absolute

    def _purge(self, now: float) -> None:
        """Remove as sessões vencidas (chamado com a trava presa)."""
        for key in [key for key, session in self._sessions.items() if self._expired(session, now)]:
            del self._sessions[key]

    def _make_room(self) -> None:
        """Garante espaço: descarta primeiro as anônimas mais antigas, depois as demais."""
        while len(self._sessions) >= self._max:
            ordered = sorted(self._sessions.values(), key=lambda s: (s.kind != KIND_ANON, s.seen))
            del self._sessions[ordered[0].id]

"""Pedido de parada cooperativa, compartilhado entre a tela e o fluxo."""

from __future__ import annotations

import threading


class StopToken:
    """Sinal de parada que o fluxo consulta nos pontos seguros."""

    def __init__(self) -> None:
        """Cria o sinal no estado "sem pedido de parada"."""
        self._event = threading.Event()
        self._reason = ""
        self._lock = threading.Lock()

    def request(self, reason: str = "") -> None:
        """Pede a parada e guarda o motivo."""
        with self._lock:
            self._reason = reason
            self._event.set()

    def clear(self) -> None:
        """Limpa o pedido de parada para um novo início."""
        with self._lock:
            self._reason = ""
            self._event.clear()

    @property
    def requested(self) -> bool:
        """Diz se a parada foi pedida."""
        return self._event.is_set()

    @property
    def reason(self) -> str:
        """Devolve o motivo do último pedido de parada."""
        with self._lock:
            return self._reason

    def wait(self, timeout: float) -> bool:
        """Espera até `timeout` segundos e devolve True se a parada foi pedida."""
        return self._event.wait(max(0.0, timeout))

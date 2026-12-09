"""O que as configurações sabem da rede: endereços desta máquina e o certificado do HTTPS guardado."""

from __future__ import annotations

import socket
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Protocol

from storio_archiver.services import tls
from storio_archiver.services.tls import TlsFiles


class PathsLike(Protocol):
    """Os caminhos do app como este módulo os enxerga (core.paths.AppPaths atende)."""

    data_dir: Path


class ClockLike(Protocol):
    """O relógio do app (core.clock.Clock atende)."""

    def now(self) -> datetime:
        """Devolve a hora local atual."""
        ...


class NetworkView:
    """Guarda o último valor visto dos endereços e do certificado (o retrato nunca consulta o sistema)."""

    def __init__(self, paths: PathsLike, clock: ClockLike, addresses: Callable[[], list[str]]) -> None:
        """Começa sem endereço e sem certificado; nada é consultado aqui."""
        self._paths = paths
        self._clock = clock
        self._addresses = addresses
        self.lan_addresses: list[str] = []
        self.certificate: TlsFiles | None = None

    def refresh(self) -> None:
        """Recalcula os endereços da rede local e relê o certificado guardado, sem gerar; nunca levanta."""
        try:
            self.lan_addresses = [str(item) for item in self._addresses()]
        except Exception:
            self.lan_addresses = []
        self.certificate = tls.peek_certificate(tls.tls_dir(self._paths), self._clock.now())

    def ensure(self) -> bool:
        """Garante o certificado (gera se preciso; pode levantar) e diz se ele mudou desde a última vez."""
        self.lan_addresses = [str(item) for item in self._addresses()]
        names = tls.local_names(socket.gethostname(), self.lan_addresses)
        files = tls.ensure_certificate(tls.tls_dir(self._paths), names, self._clock.now())
        changed, self.certificate = self.certificate != files, files
        return changed

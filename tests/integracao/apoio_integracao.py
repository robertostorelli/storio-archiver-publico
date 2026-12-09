"""Apoio da integração do M2: monta o app real com as fábricas falsas do e2e (sem rede) e espera estados."""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fabricas_falsas import FabricasFalsas, PlanilhaFalsa
from servidor_m2 import CONFIG

from storio_archiver.app.bootstrap import build_runtime, shutdown_runtime
from storio_archiver.app.wiring import build_services
from storio_archiver.web.server import create_app

SUBPASTAS = ("260101_ALFA", "260102_BETA", "260103_GAMA")
ESPERA_MAXIMA = 90.0


def preparar(pasta: Path, extra: str = "") -> tuple[Path, Path]:
    """Cria a pasta de dados com o config.ini sintético (mais `extra`) e o acervo com 3 subpastas."""
    dados = pasta / "dados"
    dados.mkdir(parents=True)
    (dados / "config.ini").write_text(CONFIG + extra, encoding="utf-8")
    acervo = pasta / "ACERVO"
    for nome in SUBPASTAS:
        (acervo / nome).mkdir(parents=True)
        (acervo / nome / "video.mov").write_bytes(b"0" * 4096)
    return dados, acervo


def montar(pasta: Path, extra: str = "", mode: str = "server") -> SimpleNamespace:
    """Monta runtime, serviços reais (fábricas falsas) e app; a planilha tem as 2 primeiras subpastas."""
    dados, acervo = preparar(pasta, extra)
    runtime = build_runtime(mode, str(dados), env={})
    planilha = PlanilhaFalsa([str(acervo / SUBPASTAS[0]), str(acervo / SUBPASTAS[1])])
    services = build_services(runtime, factories=FabricasFalsas(runtime, planilha))
    app = create_app(runtime)
    return SimpleNamespace(
        runtime=runtime, services=services, planilha=planilha, acervo=acervo, dados=dados, app=app
    )


def desmontar(montado: SimpleNamespace) -> None:
    """Encerra os serviços e o runtime (threads, log e trava)."""
    montado.services.shutdown(timeout=10.0)
    shutdown_runtime(montado.runtime)


class Montador:
    """Monta o app real uma ou mais vezes no mesmo teste e desmonta tudo em `fechar`."""

    def __init__(self, pasta: Path) -> None:
        """Guarda a pasta temporária do teste."""
        self.pasta = pasta
        self.feitos: list[SimpleNamespace] = []

    def __call__(self, extra: str = "", mode: str = "server") -> SimpleNamespace:
        """Monta um app novo em uma subpasta própria."""
        feito = montar(self.pasta / f"m{len(self.feitos)}", extra, mode)
        self.feitos.append(feito)
        return feito

    def fechar(self) -> None:
        """Desmonta todos os apps montados."""
        for feito in self.feitos:
            desmontar(feito)


def esperar(condicao: Callable[[], Any], prazo: float = ESPERA_MAXIMA) -> Any:
    """Repete `condicao` até ela devolver algo verdadeiro; falha o teste no fim do prazo."""
    limite = time.monotonic() + prazo
    while time.monotonic() < limite:
        valor = condicao()
        if valor:
            return valor
        time.sleep(0.05)
    pytest.fail(f"a condição não se cumpriu em {prazo:.0f} s")

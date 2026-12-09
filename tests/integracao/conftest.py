"""Fixtures da integração do M2: o app real montado por build_services com as fábricas falsas do e2e."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _extra in (ROOT / "tests" / "integracao", ROOT / "tests" / "web", ROOT / "scripts" / "e2e"):
    if str(_extra) not in sys.path:
        sys.path.insert(0, str(_extra))

from apoio_integracao import Montador  # noqa: E402


@pytest.fixture
def montador(tmp_path: Path) -> Iterator[Montador]:
    """Monta o app real quantas vezes o teste pedir e desmonta tudo no fim."""
    feito = Montador(tmp_path)
    yield feito
    feito.fechar()


@pytest.fixture
def real(montador: Montador) -> SimpleNamespace:
    """O app real montado com a configuração sintética padrão."""
    return montador()

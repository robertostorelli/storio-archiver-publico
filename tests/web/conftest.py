"""Fixtures dos testes da web: runtime de mentira, app e clientes local e de rede."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from apoio_web import client_for, make_runtime
from fastapi import FastAPI
from fastapi.testclient import TestClient

from storio_archiver.web.server import create_app


@pytest.fixture
def runtime(tmp_path: Path) -> SimpleNamespace:
    """Runtime de mentira com pasta de dados temporária e sem acesso pela rede."""
    return make_runtime(tmp_path)


@pytest.fixture
def app(runtime: SimpleNamespace) -> FastAPI:
    """App montado sobre o runtime de mentira."""
    return create_app(runtime)


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    """Cliente desta máquina (loopback), ainda sem sessão."""
    return client_for(app)

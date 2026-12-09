"""Dependências injetáveis da planilha: gspread, credenciais, leitor de CSV, ambiente e relógio."""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from storio_archiver.core.clock import Clock, SystemClock


def real_gspread() -> Any:
    """Devolve o módulo gspread real (importado só quando alguém pede o padrão)."""
    import gspread

    return gspread


def real_credentials_cls() -> Any:
    """Devolve a classe Credentials da conta de serviço do Google (importada só quando preciso)."""
    from google.oauth2.service_account import Credentials

    return Credentials


def real_read_csv() -> Callable[..., Any]:
    """Devolve o pandas.read_csv real, usado na leitura pública da planilha."""
    import pandas as pd

    return pd.read_csv


def real_env() -> Mapping[str, str]:
    """Devolve o ambiente do processo (consultado ao vivo, como o os.getenv do legado)."""
    return os.environ


@dataclass
class SheetDeps:
    """Tudo o que a planilha usa de fora; os padrões são os reais e os testes trocam por falsos."""

    gspread: Any = field(default_factory=real_gspread)
    credentials_cls: Any = field(default_factory=real_credentials_cls)
    read_csv: Callable[..., Any] = field(default_factory=real_read_csv)
    env: Mapping[str, str] = field(default_factory=real_env)
    clock: Clock = field(default_factory=SystemClock)
    exists: Callable[[str], bool] = os.path.exists
    allow_interactive: bool = True  # False: a via que abre o navegador não é tentada (modo servidor)

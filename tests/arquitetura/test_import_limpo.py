"""Regra 4: importar um módulo não faz nada (não lê nem grava arquivo, não abre conexão, não cria thread)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from ._comum import ARQUIVOS, PACKAGE, module_name

SONDA = Path(__file__).with_name("_sonda_import.py")
PRAZO_SEGUNDOS = 300

# Módulos que não entram: nome -> motivo.
EXCLUIDOS: dict[str, str] = {
    "storio_archiver.app.desktop": "depende do pywebview, que só existe onde há janela",
}
MODULOS = [nome for nome in map(module_name, ARQUIVOS) if nome not in EXCLUIDOS]

COMO_CORRIGIR = (
    "nada pode acontecer no import: leve a leitura/gravação de arquivo, a conexão, a thread ou o processo "
    "para dentro de uma função chamada por app/bootstrap.py (ou por quem usa o módulo), nunca no nível do "
    "módulo. O que uma biblioteca de terceiros faz ao ser importada não conta; conexão de rede conta sempre."
)


@pytest.fixture(scope="module")
def relato(tmp_path_factory: pytest.TempPathFactory) -> dict[str, dict[str, Any]]:
    """Roda a sonda em um subprocesso, em pasta de trabalho temporária, e devolve o relato por módulo."""
    cwd = tmp_path_factory.mktemp("import-limpo-cwd")
    saida = tmp_path_factory.mktemp("import-limpo-saida") / "relato.json"
    env = {**os.environ, "PYTHONPATH": str(PACKAGE.parent), "PYTHONDONTWRITEBYTECODE": "1"}
    comando = [sys.executable, "-B", str(SONDA), str(saida), str(PACKAGE), *MODULOS]
    feito = subprocess.run(  # noqa: S603 - comando fixo, montado aqui
        comando, cwd=cwd, env=env, capture_output=True, text=True, timeout=PRAZO_SEGUNDOS, check=False
    )
    assert saida.is_file(), f"A sonda de import não terminou.\nSaída:\n{feito.stdout}\nErro:\n{feito.stderr}"
    return json.loads(saida.read_text(encoding="utf-8"))


def problemas(modulo: str, achado: dict[str, Any]) -> list[str]:
    """Transforma o relato de um módulo em frases de problema."""
    itens: list[str] = []
    if achado["erro"]:
        itens.append(f"o import falhou:\n{achado['erro']}")
    itens += [f"mexeu em arquivo ao ser importado ({texto})" for texto in achado["arquivos"]]
    itens += [f"tentou abrir conexão ao ser importado ({texto})" for texto in achado["sockets"]]
    itens += [f"iniciou thread ao ser importado ({texto})" for texto in achado["threads"]]
    itens += [f"iniciou outro processo ao ser importado ({texto})" for texto in achado["processos"]]
    return [f"{modulo}: {item}" for item in itens]


@pytest.mark.parametrize("modulo", MODULOS)
def test_importar_nao_faz_nada(modulo: str, relato: dict[str, dict[str, Any]]) -> None:
    """Falha se o import ler ou gravar arquivo, abrir socket, iniciar thread ou processo, ou der erro."""
    itens = problemas(modulo, relato[modulo])
    cabecalho = f"Import com efeito colateral ({len(itens)}):\n  - "
    assert not itens, cabecalho + "\n  - ".join(itens) + f"\nComo corrigir: {COMO_CORRIGIR}"

"""Nenhuma chave privada em arquivo versionado (ou prestes a ser) fora de legado/."""

from __future__ import annotations

import re
import subprocess

import pytest

from ._comum import ROOT, relatorio

FORA_DO_TESTE = "legado/"
# Os padrões são montados em pedaços para este arquivo não conter o texto que ele mesmo procura.
MARCA_PEM = re.compile(rb"BEGIN [A-Z0-9 ]*PRIV" + rb"ATE KEY")
CAMPO_JSON = b'"private' + b'_key"'

# Exceções justificadas: caminho a partir da raiz -> por que o arquivo pode conter o padrão.
EXCECOES: dict[str, str] = {}

COMO_CORRIGIR = (
    "tire a chave do repositório (ela fica na pasta de dados, fora do git) e troque a chave no serviço se "
    "ela chegou a ser enviada. Em teste, use valor sintético montado em pedaços. Exceção justificada entra "
    "em EXCECOES, em tests/arquitetura/test_segredos.py."
)


def arquivos_do_git() -> list[str]:
    """Lista os arquivos versionados e os novos ainda não ignorados (o que um commit levaria)."""
    comando = ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"]
    try:
        feito = subprocess.run(comando, cwd=ROOT, capture_output=True, timeout=60, check=False)  # noqa: S603
    except (OSError, subprocess.SubprocessError):
        pytest.skip("git não está disponível")
    if feito.returncode != 0:
        pytest.skip("a pasta não é um repositório git")
    nomes = [nome.decode("utf-8", "surrogateescape") for nome in feito.stdout.split(b"\0") if nome]
    return sorted(nome for nome in nomes if not nome.startswith(FORA_DO_TESTE))


def achados_no_conteudo(nome: str, dados: bytes) -> list[str]:
    """Lista onde o conteúdo tem cara de chave privada ("arquivo:linha: motivo"); nunca mostra o conteúdo."""
    achados: list[str] = []
    for numero, texto in enumerate(dados.split(b"\n"), start=1):
        if MARCA_PEM.search(texto):
            achados.append(f"{nome}:{numero}: tem o cabeçalho de uma chave privada")
        if CAMPO_JSON in texto:
            achados.append(f"{nome}:{numero}: tem o campo de chave privada de uma conta de serviço")
    return achados


def achados_no_arquivo(nome: str) -> list[str]:
    """Aplica achados_no_conteudo a um arquivo do repositório (arquivo apagado não conta)."""
    path = ROOT / nome
    return achados_no_conteudo(nome, path.read_bytes()) if path.is_file() else []


def test_nenhuma_chave_privada_fora_do_legado() -> None:
    """Falha se um arquivo que vai para o git (fora de legado/) contiver chave privada."""
    itens: list[str] = []
    for nome in arquivos_do_git():
        if nome not in EXCECOES:
            itens.extend(achados_no_arquivo(nome))
    assert not itens, relatorio("Possível chave privada no repositório", itens, COMO_CORRIGIR)


def test_excecoes_tem_justificativa() -> None:
    """Falha se uma exceção estiver sem justificativa."""
    itens = [f"{nome}: justificativa vazia" for nome, motivo in EXCECOES.items() if not motivo.strip()]
    assert not itens, relatorio(
        "Exceção de segredo sem justificativa", itens, "escreva o motivo ou apague a entrada."
    )

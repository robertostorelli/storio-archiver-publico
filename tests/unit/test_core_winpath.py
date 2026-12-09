"""Caminhos com a semântica do Windows em qualquer sistema (core/winpath.py)."""

from __future__ import annotations

import ntpath
import os
import unicodedata
from pathlib import Path, PureWindowsPath

import pytest

from storio_archiver.core.winpath import (
    to_local,
    win_basename,
    win_child,
    win_folder_key,
    win_has_tail,
    win_name,
    win_normkey,
    win_parts,
    win_sort_key,
    win_str,
)

CAMINHOS = [
    "Y:\\",
    "Y:/",
    "Y:",
    "Y:\\01_X",
    "Y:/01_X/",
    "Y:\\01_X\\250315_Y",
    "Y:01_X",
    "\\\\srv\\share\\a\\b",
    "/Volumes/x/y",
    "a\\b/c",
    "",
    ".",
    "só nome",
]


@pytest.mark.parametrize("caminho", CAMINHOS)
def test_nome_partes_e_texto_sao_os_do_pathlib_no_windows(caminho: str) -> None:
    """win_name, win_parts e win_str repetem PureWindowsPath; no Windows, o próprio pathlib.Path."""
    pure = PureWindowsPath(caminho)
    assert win_name(caminho) == pure.name
    assert win_parts(caminho) == pure.parts
    assert win_str(caminho) == str(pure)
    assert win_basename(caminho) == ntpath.basename(caminho)
    if os.name == "nt":
        assert (win_name(caminho), win_parts(caminho), win_str(caminho)) == (
            Path(caminho).name,
            Path(caminho).parts,
            str(Path(caminho)),
        )
        assert win_basename(caminho) == os.path.basename(caminho)


def test_exemplos_do_contrato() -> None:
    """Os exemplos do legado: 3 partes para um projeto, nome da pasta e raiz sem nome."""
    assert win_parts("Y:\\00_NOVOS_NEGOCIOS\\PROJETO") == ("Y:\\", "00_NOVOS_NEGOCIOS", "PROJETO")
    assert win_name("Y:\\01_X\\250315_Y") == "250315_Y"
    assert win_name("Y:\\") == "" and win_name("Y:") == ""
    assert win_basename("Y:\\01_X\\250315_Y\\") == "" and win_basename("Y:/a/b") == "b"


def test_chaves_de_casamento_com_a_planilha() -> None:
    """Barra invertida, sem barra final, minúsculas e NFC, por caminho e por nome de pasta."""
    nfd = unicodedata.normalize("NFD", "Y:/01_X/Ação/")
    assert win_normkey(nfd) == "y:\\01_x\\ação" == win_normkey("y:\\01_X\\AÇÃO\\\\")
    assert win_folder_key(nfd) == "ação" == win_folder_key("Z:\\outra\\AÇÃO")
    assert win_folder_key("Y:\\") == "" and win_normkey("Y:\\") == "y:"
    assert win_normkey("") == "" and win_folder_key("") == ""


@pytest.mark.parametrize(
    ("pai", "esperado"),
    [
        ("Y:\\", "Y:\\filho"),
        ("Y:/", "Y:\\filho"),
        ("Y:", "Y:filho"),
        ("Y:\\01_X", "Y:\\01_X\\filho"),
        ("Y:/01_X/", "Y:\\01_X\\filho"),
        ("Y:01_X", "Y:01_X\\filho"),
        ("\\", "\\filho"),
        (".", "filho"),
        ("", "filho"),
        ("rel", "rel\\filho"),
        ("\\\\srv\\share", "\\\\srv\\share\\filho"),
    ],
)
def test_filho_como_o_iterdir_do_windows(pai: str, esperado: str) -> None:
    """win_child monta o filho como Path(pai).iterdir() no Windows (inclusive "Y:" + nome)."""
    assert win_child(pai, "filho") == esperado
    assert win_has_tail(pai) == (len(PureWindowsPath(pai).parts) > (1 if PureWindowsPath(pai).anchor else 0))


def test_ordem_de_windowspath_ignora_maiusculas() -> None:
    """win_sort_key ordena como WindowsPath (sem diferenciar maiúsculas), diferente da ordem de texto."""
    nomes = ["Y:\\Zb", "Y:\\za", "Y:\\01", "Y:\\B\\x", "Y:\\b"]
    por_chave = sorted(nomes, key=win_sort_key)
    assert por_chave == [str(p) for p in sorted(PureWindowsPath(n) for n in nomes)]
    assert por_chave == ["Y:\\01", "Y:\\b", "Y:\\B\\x", "Y:\\za", "Y:\\Zb"] != sorted(nomes)


def test_caminho_local_no_windows_e_o_proprio() -> None:
    """No Windows o caminho não muda, com ou sem mapa de unidades."""
    assert to_local("Y:\\01_X\\a", {"Y:": "/Volumes/x"}, "nt") == "Y:\\01_X\\a"
    assert to_local("Y:/01_X", None, "nt") == "Y:/01_X"


@pytest.mark.parametrize(
    ("caminho", "esperado"),
    [
        ("Y:\\01_X\\250315_Y", "/Volumes/x/01_X/250315_Y"),
        ("y:/01_X/", "/Volumes/x/01_X/"),
        ("Y:", "/Volumes/x"),
        ("Y:\\", "/Volumes/x/"),
        ("Y:pasta", "/Volumes/x/pasta"),
        ("Z:\\a\\b", "/mnt/z/a/b"),
        ("Q:\\sem\\mapa", "Q:/sem/mapa"),
        ("/Volumes/x/direto", "/Volumes/x/direto"),
        ("relativo\\a", "relativo/a"),
        ("", ""),
    ],
)
def test_caminho_local_fora_do_windows_usa_o_mapa(caminho: str, esperado: str) -> None:
    """Fora do Windows a unidade mapeada vira a pasta do mapa; sem mapa, só as barras mudam."""
    mapa = {"Y:": "/Volumes/x/", "z:\\": "/mnt/z"}
    assert to_local(caminho, mapa, "posix") == esperado


def test_caminho_local_com_mapa_na_raiz_e_sem_mapa() -> None:
    """Mapa apontando para "/" continua absoluto; mapa vazio ou None não muda a regra."""
    assert to_local("Y:\\a", {"Y:": "/"}, "posix") == "/a"
    assert to_local("Y:", {"Y:": "/"}, "posix") == "/"
    assert to_local("Y:\\a", {}, "posix") == "Y:/a" == to_local("Y:\\a", None, "posix")
    assert to_local("\\\\srv\\share\\a", {"Y:": "/v"}, "posix") == "//srv/share/a"


@pytest.mark.parametrize("chave", ["\\\\srv\\share", "//srv/share", "\\\\SRV\\SHARE\\", " //Srv/Share/ "])
@pytest.mark.parametrize(
    ("caminho", "esperado"),
    [
        ("\\\\srv\\share\\a\\b", "/Volumes/rede/a/b"),
        ("//SRV/share/a/b/", "/Volumes/rede/a/b/"),
        ("\\\\srv\\share", "/Volumes/rede"),
        ("\\\\srv\\share\\", "/Volumes/rede/"),
        ("\\\\srv\\outro\\a", "//srv/outro/a"),
        ("\\\\outro\\share\\a", "//outro/share/a"),
    ],
)
def test_compartilhamento_no_mapa_casa_com_qualquer_barra(chave: str, caminho: str, esperado: str) -> None:
    """A chave do mapa e o caminho digitado casam sem diferenciar "\\" de "/" nem maiúsculas (revisão)."""
    assert to_local(caminho, {chave: "/Volumes/rede/"}, "posix") == esperado
    assert to_local(caminho, {chave: "/Volumes/rede/"}, "nt") == caminho


def test_unidade_no_mapa_aceita_barra_final_e_espacos() -> None:
    """A letra da unidade casa com "Y:", "y:\\", "Y:/" e com espaços em volta; letra sem ":" não é unidade."""
    for chave in ("Y:", "y:\\", "Y:/", " y: "):
        assert to_local("Y:\\a", {chave: "/v"}, "posix") == "/v/a" == to_local("y:/a", {chave: "/v"}, "posix")
    assert to_local("Y:\\a", {"Y": "/v"}, "posix") == "Y:/a"
    assert to_local("Y:\\a", {"": "/v", "/": "/w"}, "posix") == "Y:/a"

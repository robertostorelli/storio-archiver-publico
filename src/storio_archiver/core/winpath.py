"""Caminhos com a semântica do Windows em qualquer sistema: nome, partes, chaves e caminho local.

Os caminhos da planilha e os digitados são de Windows ("Y:\\01_X\\250315_Y"). O legado usava `pathlib.Path`
e `os.path`, que só dão esse resultado quando o app roda no Windows; aqui a conta é sempre a do Windows
(`PureWindowsPath`/`ntpath`). Nenhuma função deste módulo toca o disco.
"""

from __future__ import annotations

import ntpath
import os
import unicodedata
from collections.abc import Mapping
from pathlib import PureWindowsPath

SEP = "\\"
POSIX_SEP = "/"
WINDOWS_OS_NAME = "nt"


def win_str(path: str) -> str:
    """Devolve o texto que str(pathlib.Path(path)) daria no Windows (barras trocadas, sem a barra final)."""
    return str(PureWindowsPath(path))


def win_name(path: str) -> str:
    """Devolve o último componente do caminho, como pathlib.Path(path).name no Windows."""
    return PureWindowsPath(path).name


def win_parts(path: str) -> tuple[str, ...]:
    """Devolve as partes do caminho, como pathlib.Path(path).parts no Windows."""
    return PureWindowsPath(path).parts


def win_basename(path: str) -> str:
    """Devolve o que vem depois da última barra, como os.path.basename no Windows."""
    return ntpath.basename(path)


def win_normkey(path: str) -> str:
    """Devolve a chave de casamento por caminho: barra invertida, sem barra final, minúsculas e NFC."""
    return unicodedata.normalize("NFC", path.replace(POSIX_SEP, SEP).rstrip(SEP).lower())


def win_folder_key(path: str) -> str:
    """Devolve a chave de casamento pelo nome da pasta: o último componente, em minúsculas e NFC."""
    name = win_name(path.replace(POSIX_SEP, SEP))
    return unicodedata.normalize("NFC", name.rstrip(SEP).lower())


def win_has_tail(path: str) -> bool:
    """Diz se o caminho tem algum componente além da unidade e da raiz ("Y:\\" e "Y:" não têm)."""
    pure = PureWindowsPath(path)
    return len(pure.parts) > (1 if pure.anchor else 0)


def win_child(parent: str, name: str) -> str:
    """Monta o caminho de um filho como Path(parent).iterdir() faz no Windows ("Y:" + "a" dá "Y:a")."""
    text = win_str(parent)
    if win_has_tail(parent):
        return f"{text}{SEP}{name}"
    return f"{text}{name}" if text != "." else name


def win_sort_key(path: str) -> list[str]:
    """Devolve a chave de ordenação de um WindowsPath: o texto em minúsculas partido nas barras."""
    return path.lower().split(SEP)


def _drive_key(text: str) -> str:
    """Normaliza unidade ou compartilhamento para comparar: barra invertida, sem barra final, maiúsculas."""
    return text.strip().replace(POSIX_SEP, SEP).rstrip(SEP).upper()


def _mapped_root(drive: str, path_map: Mapping[str, str]) -> str | None:
    """Procura a unidade no mapa sem diferenciar maiúsculas nem o tipo de barra; None se não houver."""
    wanted = _drive_key(drive)
    for key, root in path_map.items():
        if _drive_key(key) == wanted:
            return root
    return None


def to_local(path: str, path_map: Mapping[str, str] | None = None, os_name: str = os.name) -> str:
    """Devolve o caminho para acessar o disco: no Windows é o próprio; fora dele aplica o mapa de unidades."""
    if os_name == WINDOWS_OS_NAME:
        return path
    drive, rest = ntpath.splitdrive(path)
    root = _mapped_root(drive, path_map) if (drive and path_map) else None
    if root is None:
        # Sem unidade mapeada: só as barras mudam ("Y:\\x" vira "Y:/x", que não existe fora do Windows).
        return path.replace(SEP, POSIX_SEP)
    rest = rest.replace(SEP, POSIX_SEP)
    if rest and not rest.startswith(POSIX_SEP):
        rest = POSIX_SEP + rest  # "Y:pasta" (relativo à unidade) é tratado como "Y:\pasta"
    return (root.rstrip(POSIX_SEP) + rest) or POSIX_SEP

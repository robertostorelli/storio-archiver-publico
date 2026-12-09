"""Empacotamento: ícones do executável com os cabeçalhos certos e a receita do PyInstaller ligada a eles."""

from __future__ import annotations

import struct
from pathlib import Path

import pytest

from ._comum import ROOT

ICONE = ROOT / "packaging" / "icone"
ICO = ICONE / "storio-archiver.ico"
ICNS = ICONE / "storio-archiver.icns"
PNG_512 = ICONE / "storio-archiver.png"
SVG = ICONE / "storio-archiver.svg"
SPEC = ROOT / "storio-archiver.spec"
BUILD = ROOT / ".github" / "workflows" / "build.yml"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
ICO_SIZES = [16, 24, 32, 48, 64, 128, 256]
ICNS_TYPES = {
    "icp4": 16,
    "ic11": 32,
    "icp5": 32,
    "ic12": 64,
    "icp6": 64,
    "ic07": 128,
    "ic13": 256,
    "ic08": 256,
    "ic14": 512,
    "ic09": 512,
    "ic10": 1024,
}


def png_size(data: bytes) -> tuple[int, int]:
    """Lê largura e altura do cabeçalho IHDR de um PNG (falha se não for PNG)."""
    assert data[:8] == PNG_SIGNATURE and data[12:16] == b"IHDR", "a imagem não é PNG"
    width, height = struct.unpack(">II", data[16:24])
    return width, height


def ico_entries(data: bytes) -> list[tuple[int, int, bytes]]:
    """Lê o diretório de um .ico: (largura, altura, bytes da imagem) de cada entrada."""
    reserved, kind, count = struct.unpack("<HHH", data[:6])
    assert (reserved, kind) == (0, 1), "o arquivo não começa como .ico"
    entries = []
    for index in range(count):
        width, height, _c, _r, planes, bits, size, offset = struct.unpack(
            "<BBBBHHII", data[6 + 16 * index : 22 + 16 * index]
        )
        assert (planes, bits) == (1, 32)
        entries.append((width or 256, height or 256, data[offset : offset + size]))
    return entries


def icns_entries(data: bytes) -> dict[str, bytes]:
    """Lê as entradas de um .icns: tipo de 4 letras -> bytes da imagem."""
    assert data[:4] == b"icns" and struct.unpack(">I", data[4:8])[0] == len(data)
    entries, position = {}, 8
    while position < len(data):
        kind = data[position : position + 4].decode("ascii")
        length = struct.unpack(">I", data[position + 4 : position + 8])[0]
        assert length > 8 and position + length <= len(data), kind
        entries[kind] = data[position + 8 : position + length]
        position += length
    return entries


def test_arquivos_do_icone_existem() -> None:
    """O SVG da marca, o .ico, o .icns e o PNG de 512 estão versionados em packaging/icone/."""
    for path in (SVG, ICO, ICNS, PNG_512):
        assert path.is_file() and path.stat().st_size > 0, path.name
    assert "#39bcb7" in SVG.read_text(encoding="utf-8") and "#020d1f" in SVG.read_text(encoding="utf-8")


def test_ico_tem_os_sete_tamanhos_em_png() -> None:
    """O .ico do Windows tem 16, 24, 32, 48, 64, 128 e 256, cada entrada um PNG do tamanho que declara."""
    entries = ico_entries(ICO.read_bytes())
    assert [width for width, _height, _png in entries] == ICO_SIZES
    for width, height, png in entries:
        assert png_size(png) == (width, height)


def test_icns_vai_de_16_a_1024() -> None:
    """O .icns do Mac tem os tipos de 16 a 1024 (com os @2x), cada um com o PNG do tamanho certo."""
    entries = icns_entries(ICNS.read_bytes())
    assert set(entries) == set(ICNS_TYPES)
    for kind, size in ICNS_TYPES.items():
        assert png_size(entries[kind]) == (size, size), kind


def test_png_de_512() -> None:
    """O PNG solto tem 512x512."""
    assert png_size(PNG_512.read_bytes()) == (512, 512)


@pytest.mark.parametrize("text", ["storio-archiver.ico", "storio-archiver.icns", "icon=ICON"])
def test_receita_usa_o_icone(text: str) -> None:
    """A receita do PyInstaller aponta o ícone no .exe (Windows) e no .app (Mac)."""
    spec = SPEC.read_text(encoding="utf-8")
    assert text in spec
    assert spec.count("icon=ICON") == 2, "o EXE e o BUNDLE precisam do ícone"


def test_receita_leva_os_documentos_da_ajuda() -> None:
    """A receita copia o manual, o guia em inglês, o CHANGELOG e as imagens para web/ajuda."""
    spec = SPEC.read_text(encoding="utf-8")
    assert '"storio_archiver/web/ajuda"' in spec
    for name in ('"manual-de-uso.md"', '"user-guide.md"', '"CHANGELOG.md"', '"img"'):
        assert name in spec, name


def test_build_nao_gera_icone_nem_instala_pillow() -> None:
    """O ícone vem versionado: o CI não instala Pillow nem roda gerador de ícone."""
    build = BUILD.read_text(encoding="utf-8").lower()
    assert "pillow" not in build and "gerar_icone" not in build
    assert not (ROOT / "scripts" / "gerar_icones.py").exists()
    assert (ROOT / "scripts" / "gerar_icone.mjs").is_file()


def test_ico_e_icns_nao_estao_no_gitignore() -> None:
    """Os ícones de packaging/icone/ são versionados (o .gitignore não pode escondê-los)."""
    ignored = Path(ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "icone.ico" not in ignored and "icone.icns" not in ignored and "packaging/icone" not in ignored


def test_pacote_leva_modelo_de_config_e_leia_me() -> None:
    """O zip de cada sistema leva o config.ini.example e o LEIA-ME, nunca o config.ini nem a chave."""
    build = BUILD.read_text(encoding="utf-8")
    assert (ROOT / "packaging" / "LEIA-ME.txt").is_file()
    assert build.count("LEIA-ME.txt") >= 2, "Windows e Mac"
    assert build.count("config.ini.example") >= 3, "gatilho, Windows e Mac"
    leia = (ROOT / "packaging" / "LEIA-ME.txt").read_text(encoding="utf-8")
    assert "BEGIN PRIV" not in leia and "scheduler_enabled" in leia


def test_receita_leva_o_paramiko() -> None:
    """O paramiko é importado com importlib: a receita precisa listá-lo, senão o SSH do P5 some do pacote."""
    assert 'collect_submodules("paramiko")' in SPEC.read_text(encoding="utf-8")


def test_tag_publica_os_pacotes_em_releases() -> None:
    """Numa tag v*, o build publica em Releases os pacotes aprovados no autoteste, com notas do CHANGELOG."""
    build = BUILD.read_text(encoding="utf-8")
    assert "needs: pacote" in build and "startsWith(github.ref, 'refs/tags/v')" in build
    assert "gh release create" in build and "CHANGELOG.md" in build and "--prerelease" in build
    assert "contents: write" in build and "publicar_versao" in build

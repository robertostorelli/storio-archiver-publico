# -*- mode: python ; coding: utf-8 -*-
"""Receita do PyInstaller: uma pasta, dois executáveis (janela e linha de comando), Windows e Mac."""

import re
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH)
VERSION = re.search(
    r'__version__ = "([^"]+)"', (ROOT / "src" / "storio_archiver" / "__init__.py").read_text(encoding="utf-8")
).group(1)
IS_WINDOWS = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
ICON_FILE = ROOT / "packaging" / "icone" / ("storio-archiver.icns" if IS_MAC else "storio-archiver.ico")
if (IS_WINDOWS or IS_MAC) and not ICON_FILE.is_file():
    raise SystemExit(f"Ícone não encontrado: {ICON_FILE}. Rode scripts/gerar_icone.mjs e versione o resultado.")
ICON = str(ICON_FILE) if IS_WINDOWS or IS_MAC else None

# A Ajuda mostra o manual e as novidades: os documentos vão para storio_archiver/web/ajuda/ dentro do
# pacote (web/help.py procura ali primeiro). O manual em português e o CHANGELOG são obrigatórios.
HELP_TARGET = "storio_archiver/web/ajuda"
HELP_REQUIRED = [ROOT / "docs" / "manual-de-uso.md", ROOT / "CHANGELOG.md"]
HELP_OPTIONAL = [ROOT / "docs" / "user-guide.md"]
for required in HELP_REQUIRED:
    if not required.is_file():
        raise SystemExit(f"Documento da Ajuda não encontrado: {required}")
HELP_DATAS = [(str(path), HELP_TARGET) for path in HELP_REQUIRED + HELP_OPTIONAL if path.is_file()]
if (ROOT / "docs" / "img").is_dir():
    HELP_DATAS.append((str(ROOT / "docs" / "img"), HELP_TARGET + "/img"))

DATAS = collect_data_files("storio_archiver", include_py_files=False) + HELP_DATAS
# paramiko é carregado com importlib (p5/transport/ssh.py), invisível para o PyInstaller: sem esta
# linha o executável abre, mas não conversa com o P5 por SSH. O autoteste do CI confere.
HIDDEN = (
    collect_submodules("uvicorn")
    + collect_submodules("storio_archiver")
    + collect_submodules("paramiko")
    + ["google_auth_oauthlib.flow"]
)
EXCLUDES = ["tkinter", "matplotlib", "scipy", "IPython", "pytest", "PIL", "playwright", "ruff"]


def analyse(script):
    """Analisa um ponto de entrada com os mesmos dados e exclusões."""
    return Analysis(
        [str(ROOT / "packaging" / script)],
        pathex=[str(ROOT / "src")],
        binaries=[],
        datas=DATAS,
        hiddenimports=HIDDEN,
        hookspath=[],
        runtime_hooks=[],
        excludes=EXCLUDES,
        noarchive=False,
    )


def executable(analysis, name, console):
    """Monta um executável sem UPX, para a pasta compartilhada."""
    return EXE(
        PYZ(analysis.pure),
        analysis.scripts,
        [],
        exclude_binaries=True,
        name=name,
        debug=False,
        strip=False,
        upx=False,
        console=console,
        icon=ICON,
    )


a_window = analyse("entrada_janela.py")
a_cli = analyse("entrada_cli.py")
exe_window = executable(a_window, "Storio-Archiver", console=False)
exe_cli = executable(a_cli, "storio-archiver-cli", console=True)

coll = COLLECT(
    exe_window,
    exe_cli,
    a_window.binaries,
    a_window.datas,
    a_cli.binaries,
    a_cli.datas,
    strip=False,
    upx=False,
    name="Storio-Archiver",
)

if IS_MAC:
    app = BUNDLE(
        coll,
        name="Storio-Archiver.app",
        icon=ICON,
        bundle_identifier="com.storiocloud.archiver",
        version=VERSION,
        info_plist={
            "CFBundleDisplayName": "Storio-Archiver",
            "CFBundleShortVersionString": VERSION,
            "NSHighResolutionCapable": True,
            "NSLocalNetworkUsageDescription": "O Storio-Archiver conversa com o servidor Archiware P5 na rede local.",
            "NSNetworkVolumesUsageDescription": "O Storio-Archiver lê as pastas do volume de rede para arquivar.",
            "NSRemovableVolumesUsageDescription": "O Storio-Archiver lê as pastas de volumes externos para arquivar.",
            "NSAppSleepDisabled": True,
        },
    )

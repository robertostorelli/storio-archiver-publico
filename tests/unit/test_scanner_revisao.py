"""Revisão da varredura: caminhos de Windows fora do Windows e as correções de robustez da revisão.

A referência é sempre o que o LEGADO daria rodando no Windows. Onde o teste diz "legado", a conta é feita
aqui mesmo com `PureWindowsPath`/`ntpath` (as mesmas expressões de `legado/Bufalos/src/scanner.py`), e o
valor esperado também está escrito por extenso. O disco é uma árvore real em pasta temporária (com espaço
e acento no nome), ligada por `path_map` ou por um `path_factory` falso; nada toca a raiz da máquina nem a
rede. Os mesmos caminhos rodam contra o scanner do legado em `tests/golden/test_scanner_golden_revisao.py`.
"""

from __future__ import annotations

import errno
import logging
import ntpath
import os
import re
import threading
from collections.abc import Iterator
from pathlib import Path, PureWindowsPath
from typing import Any

import pandas as pd
import pytest

from storio_archiver.core.winpath import to_local
from storio_archiver.logs import codes
from storio_archiver.logs.context import log_context
from storio_archiver.logs.levels import TRACE, register_levels
from storio_archiver.scanner.deps import ScanDeps
from storio_archiver.scanner.service import FolderScanner

VOLUME = "/Volumes/acervo"
PROJETO = "Y:\\A\\250101_B"
BARRAS = "y:/a/b/"
UNC = "\\\\srv\\share"
UNC_X = UNC + "\\x"
CAMINHOS = [PROJETO, BARRAS, UNC_X, "Y:", "/"]


def _legado_e_raiz(path_str: str) -> bool:
    """scanner.py:86-87 do legado, como está."""
    clean = path_str.strip()
    return bool(re.match(r"^[a-zA-Z]:[\\/]*$", clean)) or clean in ("/", "\\")


def _legado_e_projeto(path_str: str) -> bool:
    """scanner.py:98-109 do legado com o pathlib do Windows."""
    pure = PureWindowsPath(path_str)
    return bool(re.match(r"^\d{6}_", pure.name)) or len(pure.parts) >= 3


def _legado_nome_da_pasta(local_path: str) -> str:
    """scanner.py:641 do legado com o os.path do Windows."""
    return ntpath.basename(local_path.rstrip("\\/"))


def _legado_filho(parent: str, name: str) -> str:
    """str(filho) de Path(parent).iterdir() no Windows (scanner.py:149 e 167)."""
    return str(PureWindowsPath(parent) / name)


def _legado_p5(local_path: str) -> str:
    """scanner.py:205-211 do legado (sem writer), com o volume sintético dos testes."""
    normalized = local_path.replace("\\", "/")
    match = re.match(r"^[a-zA-Z]:(.*)", normalized)
    return VOLUME + match.group(1) if match else normalized


@pytest.fixture
def unidade(tmp_path: Path) -> Path:
    """Árvore pequena em pasta com espaço e acento: A/250101_B (10 bytes), A/sem_data, x/p1 e ocultos."""
    root = tmp_path / "unidade de ação"
    (root / "A" / "250101_B").mkdir(parents=True)
    (root / "A" / "250101_B" / "f.bin").write_bytes(b"x" * 10)
    (root / "A" / "sem_data").mkdir()
    (root / "x" / "p1").mkdir(parents=True)
    (root / "x" / "p1" / "g.bin").write_bytes(b"x" * 7)
    (root / ".oculta" / "y").mkdir(parents=True)
    (root / "solto.txt").write_bytes(b"x" * 5)
    return root


def _scanner(path_map: dict[str, str] | None = None, **deps: Any) -> FolderScanner:
    """Cria o scanner no modo "fora do Windows" (o que aplica o mapa), sem writer e com volume sintético."""
    return FolderScanner(deps=ScanDeps(path_map=path_map or {}, os_name="posix", volume=VOLUME, **deps))


class _DiscoVazio:
    """Disco falso em que nada existe: anota cada caminho local consultado (não toca disco nem rede)."""

    def __init__(self) -> None:
        """Começa sem consultas."""
        self.consultados: list[str] = []

    def path(self, text: str) -> _DiscoVazio:
        """Faz o papel de Path(text)."""
        self.consultados.append(text)
        return self

    def exists(self) -> bool:
        """Nada existe."""
        return False

    def isdir(self, text: str) -> bool:
        """Faz o papel de os.path.isdir."""
        self.consultados.append(text)
        return False

    def deps(self) -> dict[str, Any]:
        """Devolve as dependências de disco para ScanDeps."""
        return {"path_factory": self.path, "isdir": self.isdir}


@pytest.mark.parametrize(
    ("caminho", "raiz", "projeto", "partes"),
    [
        (PROJETO, False, True, ("Y:\\", "A", "250101_B")),
        (BARRAS, False, True, ("y:\\", "a", "b")),
        (UNC_X, False, False, ("\\\\srv\\share\\", "x")),
        (UNC, False, False, ("\\\\srv\\share\\",)),
        ("Y:", True, False, ("Y:",)),
        ("/", True, False, ("\\",)),
    ],
)
def test_raiz_e_projeto_como_o_legado_no_windows(
    caminho: str, raiz: bool, projeto: bool, partes: tuple[str, ...]
) -> None:
    """is_drive_root e is_project_folder dão, em qualquer sistema, o que o legado dá no Windows."""
    assert PureWindowsPath(caminho).parts == partes
    assert FolderScanner.is_drive_root(caminho) is raiz is _legado_e_raiz(caminho)
    assert FolderScanner.is_project_folder(caminho) is projeto is _legado_e_projeto(caminho)


@pytest.mark.parametrize(
    ("caminho", "com_mapa", "sem_mapa"),
    [
        (PROJETO, "{raiz}/A/250101_B", "Y:/A/250101_B"),
        (BARRAS, "{raiz}/a/b/", "y:/a/b/"),
        (UNC_X, "//srv/share/x", "//srv/share/x"),
        ("Y:", "{raiz}", "Y:"),
        ("/", "/", "/"),
    ],
)
def test_caminho_local_com_e_sem_mapa(caminho: str, com_mapa: str, sem_mapa: str) -> None:
    """Fora do Windows só a unidade mapeada muda de lugar; o resto só troca as barras. No Windows, nada."""
    raiz = "/Volumes/acervo local"
    assert to_local(caminho, {"Y:": raiz}, "posix") == com_mapa.format(raiz=raiz)
    assert to_local(caminho, None, "posix") == sem_mapa == to_local(caminho, {"Q:": raiz}, "posix")
    assert to_local(caminho, {"Y:": raiz}, "nt") == caminho


def test_projeto_e_caminho_com_barras_voltam_como_foram_digitados(unidade: Path) -> None:
    """Projeto (3 partes) não é expandido nem reescrito: volta o texto digitado, com ou sem mapa."""
    for scan in (_scanner({"Y:": str(unidade)}), _scanner(**_DiscoVazio().deps())):
        assert scan.resolve_single_path(PROJETO) == [PROJETO]
        assert scan.resolve_single_path(f'  "{BARRAS}" ') == [BARRAS]
    mapeado = _scanner({"Y:": str(unidade)})
    assert mapeado.get_quick_folder_stats(PROJETO) == (1, 10, 0.0)
    assert mapeado.get_quick_folder_stats("y:/A/250101_B/") == (1, 10, 0.0)  # letra minúscula casa com "Y:"
    assert _scanner(**_DiscoVazio().deps()).get_quick_folder_stats(PROJETO) == (0, 0, 0.0)


def test_unidade_sem_barra_devolve_caminhos_relativos_a_unidade(unidade: Path) -> None:
    """A unidade sem barra ("Y:") é raiz; no Windows os filhos saem como "Y:A\\250101_B" (sem a barra)."""
    scan = _scanner({"Y:": str(unidade)})
    esperado = ["Y:A\\250101_B", "Y:A\\sem_data", "Y:x\\p1"]
    assert scan.resolve_single_path("Y:") == esperado
    assert esperado == [
        _legado_filho(_legado_filho("Y:", "A"), "250101_B"),
        _legado_filho(_legado_filho("Y:", "A"), "sem_data"),
        _legado_filho(_legado_filho("Y:", "x"), "p1"),
    ]
    # O resultado continua acessível: "Y:A\\250101_B" é medido na pasta do mapa.
    assert scan.get_quick_folder_stats("Y:A\\250101_B") == (1, 10, 0.0)
    assert scan.get_quick_folder_stats("Y:") == (3, 22, 0.0)  # f.bin + g.bin + solto.txt; oculto fora
    # Preservado do legado: sem a barra, o caminho P5 sai colado ao nome do volume.
    assert scan.convert_path("Y:A\\250101_B") == VOLUME + "A/250101_B" == _legado_p5("Y:A\\250101_B")
    assert scan.convert_path("Y:") == VOLUME
    sem_mapa = _scanner(**_DiscoVazio().deps())
    assert sem_mapa.resolve_single_path("Y:") == ["Y:"]


def test_compartilhamento_de_rede_sem_mapa_nao_existe() -> None:
    """Compartilhamento "\\\\srv\\share\\x" (2 partes: categoria) sem mapa não existe e fica como está."""
    disco = _DiscoVazio()
    scan = _scanner({"Y:": "/Volumes/qualquer"}, **disco.deps())
    assert scan.resolve_single_path(UNC_X) == [UNC_X] and scan.resolve_single_path(UNC) == [UNC]
    assert scan.get_quick_folder_stats(UNC_X) == (0, 0, 0.0)
    assert disco.consultados == ["//srv/share/x", "//srv/share", "//srv/share/x"]
    record = scan.scan_and_compare(UNC_X, expand_subdirs=False)[0]
    assert (record["local_path"], record["folder_name"], record["p5_path"]) == (UNC_X, "x", "//srv/share/x")
    assert record["folder_name"] == _legado_nome_da_pasta(UNC_X) and record["p5_path"] == _legado_p5(UNC_X)


@pytest.mark.parametrize("chave", [UNC, "//srv/share", "\\\\SRV\\Share\\", " //SRV/SHARE/ "])
@pytest.mark.parametrize("digitado", [UNC_X, "//srv/share/x", "\\\\SRV\\SHARE\\x\\"])
def test_compartilhamento_de_rede_com_mapa(unidade: Path, chave: str, digitado: str) -> None:
    """Com o compartilhamento no mapa, a categoria é listada e os filhos saem como o pathlib do Windows."""
    scan = _scanner({chave: str(unidade)})
    filho = _legado_filho(digitado, "p1")
    assert scan.resolve_single_path(digitado) == [filho]
    assert filho.lower() == "\\\\srv\\share\\x\\p1" and scan.get_quick_folder_stats(filho) == (1, 7, 0.0)


def _raiz_falsa(unidade: Path) -> dict[str, Any]:
    """Dependências de disco em que "/" é a pasta temporária (a raiz de verdade da máquina não é tocada)."""
    base = str(unidade)
    return {
        "path_factory": lambda text: Path(base + text),
        "isdir": lambda text: os.path.isdir(base + text),
        "scandir": lambda text: os.scandir(text if text.startswith(base) else base + text),
    }


@pytest.mark.parametrize("digitado", ["/", "\\", ' "/" '])
def test_raiz_sem_unidade_devolve_caminhos_com_barra_do_windows(unidade: Path, digitado: str) -> None:
    """As raízes "/" e "\\" devolvem os projetos como "\\A\\250101_B" (str do pathlib no Windows)."""
    scan = _scanner({"Y:": "/Volumes/outra"}, **_raiz_falsa(unidade))  # o mapa não se aplica: não há unidade
    esperado = ["\\A\\250101_B", "\\A\\sem_data", "\\x\\p1"]
    assert scan.resolve_single_path(digitado) == esperado
    assert esperado[0] == _legado_filho(_legado_filho("/", "A"), "250101_B")
    assert scan.get_quick_folder_stats(esperado[0]) == (1, 10, 0.0)
    record = scan.scan_and_compare(digitado)[0]
    assert (record["local_path"], record["folder_name"], record["p5_path"]) == (
        "\\A\\250101_B",
        "250101_B",
        "/A/250101_B",
    )
    assert record["p5_path"] == _legado_p5("\\A\\250101_B") and record["size_bytes"] == 10


def test_registros_dos_caminhos_de_windows_e_casamento_com_a_planilha() -> None:
    """Nome da pasta, caminho P5, progresso e chaves da planilha iguais aos do legado no Windows."""
    planilha = pd.DataFrame(
        [
            ["Y:/a/250101_b/", "Concluido", "21", "", ""],
            ["Y:\\A\\B", "Logado", "22", "", ""],
            ["//SRV/SHARE/X/", "Concluido", "23", "", ""],
            ["y:", "Logado", "24", "", ""],
            ["\\", "Concluido", "25", "", ""],
            ["", "Concluido", "99", "", ""],  # célula de caminho vazia: a linha fica fora do índice
            ['""', "Concluido", "98", "", ""],  # só aspas: também vazia depois da limpeza
        ],
        columns=["Caminho", "Status", "Job ID", "Data", "Tamanho"],
    )
    progresso: list[str] = []
    scan = _scanner(**_DiscoVazio().deps())
    records = scan.scan_and_compare(
        "\n".join(CAMINHOS), planilha, lambda pct, total, msg: progresso.append(msg), expand_subdirs=False
    )
    assert [r["local_path"] for r in records] == CAMINHOS
    assert [r["folder_name"] for r in records] == ["250101_B", "b", "x", "", ""]
    assert [r["folder_name"] for r in records] == [_legado_nome_da_pasta(path) for path in CAMINHOS]
    assert [r["p5_path"] for r in records] == [
        VOLUME + "/A/250101_B",
        VOLUME + "/a/b/",
        "//srv/share/x",
        VOLUME,
        "/",
    ]
    assert [r["p5_path"] for r in records] == [_legado_p5(path) for path in CAMINHOS]
    # Preservado do legado: a raiz "/" casa com a linha "\\" da planilha, porque a chave de caminho das
    # duas fica vazia depois de tirar as barras do fim, e a chave vazia entra no índice por caminho.
    assert [r["lto_tape"] for r in records] == ["21", "22", "23", "24", "25"]
    assert [r["p5_status_str"] for r in records] == ["Logado (21)", "Logado (22)", "Logado (23)"] + [
        "Logado (24)",
        "Logado (25)",
    ]
    cruzando = [msg for msg in progresso if msg.startswith("Cruzando")]
    assert cruzando == [f"Cruzando [{i}/5]: {ntpath.basename(p)}" for i, p in enumerate(CAMINHOS, 1)]
    assert cruzando[1] == "Cruzando [2/5]: " and cruzando[3] == "Cruzando [4/5]: "


def test_chaves_da_planilha_usam_minusculas_simples() -> None:
    """A chave usa str.lower() (como o legado), não casefold: "STRASSE" não casa com "straße"."""
    planilha = pd.DataFrame(
        [["Y:\\A\\260101_STRASSE", "Concluido", "1"], ["Z:\\B\\260202_ÇA", "Logado", "2"]],
        columns=["Caminho", "Status", "Job ID"],
    )
    scan = _scanner(**_DiscoVazio().deps())
    records = scan.scan_and_compare(
        "Y:\\A\\260101_straße\nY:\\A\\260202_c\u0327a\nY:\\A\\260101_Strasse", planilha
    )
    assert [r["in_sheet"] for r in records] == [False, True, True]
    assert [r["lto_tape"] for r in records] == ["--", "2", "1"]


# --- Correção 1: nome longo demais fora do Windows -------------------------------------------------------


class _CaminhoComErro:
    """Path falso cujo exists() levanta o OSError dado (para testar em qualquer sistema)."""

    def __init__(self, error: OSError) -> None:
        """Guarda o erro."""
        self.error = error

    def exists(self) -> bool:
        """Levanta o erro roteirizado."""
        raise self.error

    def __str__(self) -> str:
        """Texto do caminho, usado só no log."""
        return "caminho-falso"


class _Captura(logging.Handler):
    """Guarda os registros de log da varredura (código, contexto e thread)."""

    def __init__(self) -> None:
        """Começa vazia, aceitando até o nível TRACE."""
        super().__init__(level=TRACE)
        self.itens: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        """Guarda o registro."""
        self.itens.append(record)

    def com_codigo(self, code: str) -> list[logging.LogRecord]:
        """Devolve os registros com o código dado."""
        return [item for item in self.itens if getattr(item, "code", "") == code]


@pytest.fixture
def captura() -> Iterator[_Captura]:
    """Liga a captura na árvore de log do app, em TRACE, e desfaz no fim."""
    register_levels()
    root = logging.getLogger("storio.archiver")
    handler, before = _Captura(), root.level
    root.setLevel(TRACE)
    root.addHandler(handler)
    try:
        yield handler
    finally:
        root.removeHandler(handler)
        root.setLevel(before)


def test_nome_longo_demais_fora_do_windows_e_caminho_que_nao_existe(captura: _Captura) -> None:
    """ENAMETOOLONG fora do Windows vira "não existe" (como no Windows); a varredura não cai."""
    longo = OSError(errno.ENAMETOOLONG, "File name too long")
    scan = _scanner(path_factory=lambda text: _CaminhoComErro(longo), isdir=lambda text: False)
    assert scan.resolve_single_path("Y:\\categoria") == ["Y:\\categoria"]
    assert scan.resolve_single_path("Y:\\") == ["Y:\\"]
    records = scan.scan_and_compare("texto colado por engano")
    assert [(r["local_path"], r["p5_status_str"], r["size"]) for r in records] == [
        ("texto colado por engano", "Não Logado", "--")
    ]
    avisos = captura.com_codigo("SCAN-RESOLVE-NAME-TOO-LONG")
    assert len(avisos) == 3 and all(item.levelname == "DEBUG" for item in avisos)
    assert codes.is_known("SCAN-RESOLVE-NAME-TOO-LONG")


def test_outros_erros_do_disco_continuam_subindo_como_no_legado() -> None:
    """Só ENAMETOOLONG fora do Windows é engolido: PermissionError sobe, e no Windows nada muda."""
    negado = PermissionError(errno.EACCES, "acesso negado")
    scan = _scanner(path_factory=lambda text: _CaminhoComErro(negado))
    with pytest.raises(PermissionError):
        scan.resolve_single_path("Y:\\categoria")
    longo = OSError(errno.ENAMETOOLONG, "File name too long")
    no_windows = FolderScanner(
        deps=ScanDeps(os_name="nt", path_factory=lambda text: _CaminhoComErro(longo))  # type: ignore[arg-type,return-value]
    )
    with pytest.raises(OSError, match="File name too long"):
        no_windows.resolve_single_path("Y:\\categoria")


@pytest.mark.skipif(os.name == "nt", reason="no Windows o pathlib já devolve False para nome longo demais")
def test_linha_enorme_colada_nao_derruba_a_varredura(unidade: Path) -> None:
    """Disco de verdade: uma linha com mais de 255 bytes (com acento bastam 128 letras) segue como item."""
    scan = _scanner({"Y:": str(unidade)})
    texto = "\n".join(["x" * 300, "Y:\\" + "é" * 200, "Y:\\A"])
    assert scan.parse_input_paths(texto) == [
        "x" * 300,
        "Y:\\" + "é" * 200,
        "Y:\\A\\250101_B",
        "Y:\\A\\sem_data",
    ]
    records = scan.scan_and_compare(texto)
    assert [r["size_bytes"] for r in records] == [0, 0, 10, 0]
    assert records[1]["folder_name"] == "é" * 200 and records[1]["p5_path"] == VOLUME + "/" + "é" * 200


# --- Correção 3: o contexto do log chega às threads que medem as pastas ----------------------------------


def test_contexto_de_log_chega_as_threads_do_pool(unidade: Path, captura: _Captura) -> None:
    """As linhas de medição saem das threads do pool COM o contexto de quem pediu a varredura."""
    scan = _scanner({"Y:": str(unidade)})
    with log_context(run_id="varredura-7"):
        records = scan.scan_and_compare("Y:\\A\nY:\\x\nY:\\NAO_EXISTE\\a\\b")
    assert [r["size_bytes"] for r in records] == [10, 0, 7, 0]
    medidas = captura.com_codigo("SCAN-STATS-ITEM") + captura.com_codigo("SCAN-STATS-MISSING")
    assert len(medidas) == 4
    assert {item.threadName for item in medidas}.isdisjoint({threading.current_thread().name})
    assert all(item.context == {"run_id": "varredura-7"} for item in medidas)  # type: ignore[attr-defined]
    # Fora do bloco não sobra contexto, nem nas threads nem em quem chamou.
    captura.itens.clear()
    scan.scan_and_compare("Y:\\A")
    assert all(item.context == {} for item in captura.itens)  # type: ignore[attr-defined]

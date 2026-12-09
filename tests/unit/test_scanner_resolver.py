"""Resolução de caminhos e medição de pastas da varredura (scanner/resolver.py e scanner/stats.py)."""

from __future__ import annotations

import concurrent.futures
import os
from pathlib import Path
from typing import Any

import pytest

from storio_archiver.scanner import stats
from storio_archiver.scanner.deps import ScanDeps
from storio_archiver.scanner.journal import ScanLog
from storio_archiver.scanner.resolver import clean_input_path, is_drive_root, is_project_folder
from storio_archiver.scanner.service import FolderScanner


def _arquivo(path: Path, size: int) -> None:
    """Cria um arquivo do tamanho pedido (e as pastas acima dele)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)


@pytest.fixture
def unidade(tmp_path: Path) -> Path:
    """Árvore pequena: 2 categorias visíveis, 1 oculta, 1 de sistema e projetos com arquivos."""
    _arquivo(tmp_path / "01_CLIENTE" / "250101_UM" / "a.bin", 100)
    _arquivo(tmp_path / "01_CLIENTE" / "250101_UM" / "sub" / "b.bin", 50)
    _arquivo(tmp_path / "01_CLIENTE" / "250102_DOIS" / "c.bin", 7)
    _arquivo(tmp_path / "01_CLIENTE" / ".oculto" / "x", 1)
    _arquivo(tmp_path / "02_OUTRO" / "sem_data" / "d.bin", 3)
    _arquivo(tmp_path / ".Trashes" / "lixo" / "x", 1)
    _arquivo(tmp_path / "System Volume Information" / "sv" / "x", 1)
    _arquivo(tmp_path / "solto.txt", 9)
    return tmp_path


def _scanner(unidade: Path, **deps: Any) -> FolderScanner:
    """Cria o scanner com a unidade "Y:" apontada para a árvore (modo fora do Windows, que usa o mapa)."""
    return FolderScanner(deps=ScanDeps(path_map={"Y:": str(unidade)}, os_name="posix", **deps))


def test_raiz_de_unidade_e_projeto() -> None:
    """As duas regras puras: raiz de unidade e projeto (nome AAMMDD_ ou 3 partes ou mais)."""
    for raiz in ("Y:\\", "Y:/", "Y:", " c:\\ ", "/", "\\", "Y:\\\\"):
        assert is_drive_root(raiz) is True
    for nao in ("Y:\\00_NOVOS_NEGOCIOS", "YY:", "", "//", "1:\\"):
        assert is_drive_root(nao) is False
    assert is_project_folder("Y:\\00_NOVOS_NEGOCIOS\\250315_PROGRAMA_Z_MARCO") is True
    assert is_project_folder("Y:\\00_NOVOS_NEGOCIOS\\QUALQUER") is True
    assert is_project_folder("Y:\\250315_NA_RAIZ") is True and is_project_folder("250315_SOLTO") is True
    assert is_project_folder("Y:\\00_NOVOS_NEGOCIOS") is False and is_project_folder("Y:\\") is False
    assert is_project_folder("25031_CINCO") is False and is_project_folder("250315-HIFEN") is False
    assert FolderScanner.is_drive_root("Y:") is True and FolderScanner.is_project_folder("a\\b\\c") is True


def test_limpeza_do_caminho_digitado() -> None:
    """Espaços e aspas das pontas saem; o miolo não muda."""
    assert clean_input_path('  "Y:\\a b"  ') == "Y:\\a b"
    assert clean_input_path("'\"Y:\\x\"'") == "Y:\\x" and clean_input_path(' " " ') == ""


def test_raiz_devolve_projetos_na_forma_windows(unidade: Path) -> None:
    """A raiz expande categoria por categoria; ocultos, "$" e pastas de sistema ficam de fora."""
    scan = _scanner(unidade)
    esperado = ["Y:\\01_CLIENTE\\250101_UM", "Y:\\01_CLIENTE\\250102_DOIS", "Y:\\02_OUTRO\\sem_data"]
    assert scan.resolve_single_path("Y:\\") == esperado == scan.resolve_single_path(' "Y:/" ')
    assert scan.resolve_single_path("Y:") == [p.replace("Y:\\", "Y:", 1) for p in esperado]
    assert scan.resolve_single_path("Y:\\", expand_subdirs=False) == ["Y:\\"]
    assert scan.resolve_single_path("Q:\\") == ["Q:\\"]


def test_categoria_projeto_e_caminho_inexistente(unidade: Path) -> None:
    """Categoria expande um nível; projeto volta como está; o que não existe ou não tem subpasta também."""
    scan = _scanner(unidade)
    assert scan.resolve_single_path("Y:/01_CLIENTE/") == [
        "Y:\\01_CLIENTE\\250101_UM",
        "Y:\\01_CLIENTE\\250102_DOIS",
    ]
    assert scan.resolve_single_path("Y:\\01_CLIENTE\\250101_UM") == ["Y:\\01_CLIENTE\\250101_UM"]
    assert scan.resolve_single_path("Y:\\NAO_EXISTE") == ["Y:\\NAO_EXISTE"]
    assert scan.resolve_single_path("Y:\\solto.txt") == ["Y:\\solto.txt"]
    assert scan.resolve_single_path("   ") == [] and scan.resolve_single_path('""') == []


def test_texto_com_varias_linhas_sem_repeticao(unidade: Path) -> None:
    """Uma linha por caminho, aspas retiradas, repetidos fora (a comparação diferencia maiúsculas)."""
    scan = _scanner(unidade)
    texto = "\n  \"Y:\\01_CLIENTE\"\nY:\\01_CLIENTE\\250101_UM\n\n'Y:\\02_OUTRO\\sem_data'\n"
    texto += "y:\\01_CLIENTE\\250101_UM\n"
    assert scan.parse_input_paths(texto) == [
        "Y:\\01_CLIENTE\\250101_UM",
        "Y:\\01_CLIENTE\\250102_DOIS",
        "Y:\\02_OUTRO\\sem_data",
        "y:\\01_CLIENTE\\250101_UM",
    ]
    assert scan.parse_input_paths("") == [] and scan.parse_input_paths(" \n ") == []


def test_medicao_rapida(unidade: Path) -> None:
    """Conta arquivos e bytes sem ocultos; pasta que não existe ou arquivo solto dá (0, 0, 0.0)."""
    scan = _scanner(unidade)
    assert scan.get_quick_folder_stats("Y:\\01_CLIENTE\\250101_UM") == (2, 150, 0.0)
    assert scan.get_quick_folder_stats("Y:\\01_CLIENTE\\250101_UM", max_depth=0) == (1, 100, 0.0)
    assert scan.get_quick_folder_stats("Y:\\01_CLIENTE") == (3, 157, 0.0)
    assert scan.get_quick_folder_stats("Y:\\NAO_EXISTE") == (0, 0, 0.0)
    assert scan.get_quick_folder_stats("Y:\\solto.txt") == (0, 0, 0.0)
    assert stats.IGNORED_NAMES == {
        ".git",
        ".ds_store",
        ".trash",
        "render files",
        "cache",
        "peak files",
        ".tmp",
    }


def test_medicao_arredonda_gb_com_duas_casas(tmp_path: Path) -> None:
    """O terceiro valor é bytes / 1024³ com 2 casas (arquivo esparso de 16 MiB dá 0.02)."""
    grande = tmp_path / "p" / "grande.bin"
    grande.parent.mkdir()
    with open(grande, "wb") as handle:
        handle.truncate(16 * 1024 * 1024)
    assert FolderScanner().get_quick_folder_stats(str(tmp_path / "p")) == (1, 16 * 1024 * 1024, 0.02)


class _EntradaRuim:
    """Entrada de scandir cujo nome não é texto (provoca um erro que não é de sistema)."""

    name = None
    path = "x"


class _ListaRuim:
    """Substitui o iterador de os.scandir por uma lista com uma entrada defeituosa."""

    def __enter__(self) -> list[Any]:
        """Entra no bloco with devolvendo as entradas."""
        return [_EntradaRuim()]

    def __exit__(self, *exc: object) -> bool:
        """Sai do bloco with sem engolir a exceção."""
        return False


def test_medicao_com_erro_inesperado_devolve_o_parcial(unidade: Path) -> None:
    """Erro que não é OSError interrompe a medição daquela pasta e devolve o que já foi somado."""
    scan = _scanner(unidade, scandir=lambda path: _ListaRuim())
    assert scan.get_quick_folder_stats("Y:\\01_CLIENTE") == (0, 0, 0.0)


def test_pool_usa_8_threads_e_recua_para_sequencia(unidade: Path) -> None:
    """collect_stats pede 8 threads; se o pool falhar, mede tudo em sequência e dá o mesmo resultado."""
    pedidos: list[Any] = []
    scan = _scanner(unidade)
    paths = ["Y:\\01_CLIENTE\\250101_UM", "Y:\\02_OUTRO\\sem_data"]
    log = ScanLog()

    class _Pool(concurrent.futures.ThreadPoolExecutor):
        """Pool de verdade que anota quantas threads foram pedidas."""

        def __init__(self, max_workers: int | None = None) -> None:
            """Anota o pedido e cria o pool."""
            pedidos.append(max_workers)
            super().__init__(max_workers=max_workers)

    bom = stats.collect_stats(paths, scan._fetch_stats, scan.get_quick_folder_stats, _Pool, log)
    assert pedidos == [8] and stats.MAX_WORKERS == 8
    assert bom == {paths[0]: (2, 150, 0.0), paths[1]: (1, 3, 0.0)}
    ruim = stats.collect_stats(paths, scan._fetch_stats, scan.get_quick_folder_stats, _quebrado, log)
    assert ruim == bom


def _quebrado(max_workers: int | None = None) -> Any:
    """Fábrica de pool que sempre falha."""
    raise RuntimeError("sem threads")


@pytest.mark.skipif(os.name == "nt", reason="criar link simbólico no Windows exige privilégio")
def test_links_simbolicos_ficam_fora_da_conta(unidade: Path) -> None:
    """Link para arquivo e link para pasta não são contados nem seguidos."""
    projeto = unidade / "01_CLIENTE" / "250101_UM"
    os.symlink(projeto / "a.bin", projeto / "link_arquivo")
    os.symlink(unidade / "02_OUTRO", projeto / "link_pasta", target_is_directory=True)
    assert _scanner(unidade).get_quick_folder_stats("Y:\\01_CLIENTE\\250101_UM") == (2, 150, 0.0)

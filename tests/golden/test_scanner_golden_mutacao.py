"""O golden da varredura percebe mudança de regra: cada mutação do app novo faz a comparação falhar.

As mutações são feitas em processo, com `monkeypatch` (uma constante ou uma função trocada por vez), e
comparadas com o relato do legado já gravado. Nenhum subprocesso extra, nenhum laço: cada caso roda um
cenário curto do scanner novo.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from storio_archiver.scanner import catalog, records, resolver, sheet_index, stats
from storio_archiver.scanner.service import FolderScanner

from .scanner_support import build_tree, first_difference, make_sandbox, run_legacy_scan, run_new_scan
from .test_scanner_golden_varredura import build_scenarios

# (módulo, atributo, valor novo, cenário que tem de passar a divergir)
MUTACOES: dict[str, tuple[Any, str, Any, str]] = {
    "nomes_ignorados_na_medicao": (stats, "IGNORED_NAMES", frozenset(), "projeto_direto_medido"),
    "numero_de_threads": (stats, "MAX_WORKERS", 4, "categoria_varredura_simulada"),
    "marcadores_da_simulacao": (catalog, "MOCK_MARKERS", ("cliente_b",), "p5_consulta_direta_simulada"),
    "fita_da_simulacao": (catalog, "MOCK_VOLUME", "LTO_MOCK_002", "p5_simulacao_sem_writer"),
    "progresso_da_consulta": (catalog, "PROGRESS_QUERY", 20, "raiz_completa_com_planilha_e_p5"),
    "corte_do_erro_do_p5": (records, "ERROR_MAX_CHARS", 30, "p5_falha_de_transporte"),
    "texto_p5_offline": (records, "SIZE_OFFLINE", "-- (P5 fora do ar)", "p5_falha_de_transporte"),
    "texto_tamanho_nao_disponivel": (records, "SIZE_UNAVAILABLE", "--", "p5_writer_em_dry_run_como_a_cli"),
    "status_concluido_com_acento": (
        records,
        "CONCLUDED_STATUSES",
        ("concluido",),
        "planilha_aspas_barras_e_maiusculas",
    ),
    "status_logado": (records, "LOGGED_STATUS", "logada", "planilha_aspas_barras_e_maiusculas"),
    "texto_nao_cadastrado": (
        records,
        "STATUS_NOT_IN_SHEET",
        "Fora da planilha",
        "categoria_varredura_simulada",
    ),
    "pastas_de_sistema": (resolver, "SYSTEM_FOLDERS", (), "raiz_formas_de_escrever"),
    "prefixos_ocultos": (resolver, "HIDDEN_PREFIXES", (".",), "raiz_formas_de_escrever"),
    "partes_de_um_projeto": (resolver, "PROJECT_MIN_PARTS", 4, "planilha_status_vazio_nan_e_nulo"),
    "ordem_das_categorias": (resolver, "win_sort_key", lambda path: [path], "raiz_formas_de_escrever"),
    "status_vazios_da_planilha": (sheet_index, "EMPTY_STATUSES", ("",), "planilha_status_vazio_nan_e_nulo"),
    "textos_vazios_da_planilha": (sheet_index, "EMPTY_TEXTS", (), "p5_falha_de_transporte"),
    "chave_de_caminho": (
        sheet_index,
        "win_normkey",
        lambda path: path,
        "planilha_caminho_normalizado_vence_o_nome_da_pasta",
    ),
    "chave_de_nome_de_pasta": (
        sheet_index,
        "win_folder_key",
        lambda path: "",
        "raiz_completa_com_planilha_e_p5",
    ),
}


@pytest.fixture(scope="module")
def golden(tmp_path_factory: pytest.TempPathFactory) -> tuple[dict[str, Any], dict[str, Any]]:
    """Roda no legado, uma vez, só os cenários que as mutações usam."""
    base: Path = tmp_path_factory.mktemp("varredura_mutacao")
    todos = build_scenarios(build_tree(base / "arvore"))
    usados = {mutacao[3] for mutacao in MUTACOES.values()} | {"medicao_direta"}
    cenarios = {nome: todos[nome] for nome in sorted(usados)}
    return cenarios, run_legacy_scan(make_sandbox(base), cenarios)


def test_sem_mutacao_os_cenarios_usados_batem(golden: tuple[dict[str, Any], dict[str, Any]]) -> None:
    """Ponto de partida: sem mutação nenhuma, os cenários escolhidos são iguais nos dois lados."""
    cenarios, legado = golden
    for nome, cenario in cenarios.items():
        assert not first_difference(legado[nome], run_new_scan(cenario).result), nome


@pytest.mark.parametrize("nome", sorted(MUTACOES))
def test_mutacao_e_percebida(
    nome: str, golden: tuple[dict[str, Any], dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Trocar uma regra do app novo faz o cenário correspondente divergir do legado."""
    cenarios, legado = golden
    modulo, atributo, valor, cenario = MUTACOES[nome]
    monkeypatch.setattr(modulo, atributo, valor)
    difference = first_difference(legado[cenario], run_new_scan(cenarios[cenario]).result)
    assert difference, f"a mutação {nome!r} não foi percebida pelo cenário {cenario!r}"


def _profundidade_cinco(self: FolderScanner, local_path: str) -> tuple[str, tuple[int, int, float]]:
    """Mutação: mede com profundidade 5 no lugar do padrão 4."""
    return local_path, self.get_quick_folder_stats(local_path, 5)


def test_mutacao_da_profundidade_e_percebida(
    golden: tuple[dict[str, Any], dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Medir um nível a mais (5 no lugar de 4) muda o tamanho do projeto e o golden acusa."""
    cenarios, legado = golden
    monkeypatch.setattr(FolderScanner, "_fetch_stats", _profundidade_cinco)
    assert first_difference(
        legado["projeto_direto_medido"], run_new_scan(cenarios["projeto_direto_medido"]).result
    )
    monkeypatch.undo()
    monkeypatch.setattr(stats, "_count_entry", _conta_links)
    assert first_difference(legado["medicao_direta"], run_new_scan(cenarios["medicao_direta"]).result)


def _conta_links(entry: Any, depth: int, max_depth: int, pending: list[Any], totals: Any) -> None:
    """Mutação: conta tudo o que não é pasta (inclusive ocultos e ignorados) e não limita a profundidade."""
    if entry.is_dir(follow_symlinks=False):
        pending.append((entry.path, depth + 1))
    else:
        totals.size += entry.stat(follow_symlinks=False).st_size
        totals.files += 1

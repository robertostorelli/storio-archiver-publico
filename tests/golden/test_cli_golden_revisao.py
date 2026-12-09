"""Golden da CLI, casos da revisão: roteiros de borda que os goldens (b) e (c) não tinham.

Dois grupos, todos medidos no legado pelo harness (main() de verdade) e no app novo por cli.main():

- IGUAIS: o terminal inteiro é o mesmo (mesma comparação de test_cli_golden_terminal.py);
- QUEBRAM NO LEGADO: payload ou resultado malformado derruba o legado com traceback. O app novo escreve
  exatamente o mesmo texto até o ponto da quebra e só então acrescenta a linha de erro (diferenças 6 e 7 de
  test_cli_diferencas.py). A prova aqui é o prefixo: nada muda ANTES da quebra, byte a byte.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from . import cli_support as support
from .harness import create_sandbox
from .test_cli_golden_terminal import make_folder

SCAN = "Y:\\01_PROJETOS"
ROW = {"p5_status_str": "Não Logado", "sheet_status": "Não Cadastrado", "size_gb": 12.34, "selected": True}
SHORT = dict(ROW, local_path="Y:\\A\\260105_CURTA")
EVERY_FLAG = ["--scan", SCAN, "--cli", "--live", "--sheet", "--ignore-schedule", "--dryrun", "--auto-add"]
INTERLEAVED = [
    ["WAITING_SCHEDULE", {"now": "1"}],
    ["@LOG", "info", "linha de log grudada na espera", ""],
    ["JOB_PROGRESS", {"pct": 1}],
    ["@LOG", "error", "linha de log grudada no progresso", "y"],
    ["SCANNING", {"files": 1, "size": 1}],
    ["@LOG", "info", "linha de log depois do escaneando", ""],
    ["SCANNING", {"files": 2, "size": 1}],
    ["SCANNING", {"files": 3, "size": 1}],
    ["START", {"total_items": 1}],
]


def same_scenarios(folder: str) -> dict[str, dict[str, Any]]:
    """Roteiros em que o terminal do app novo tem de ser idêntico ao do legado."""
    scenario = support.scenario
    one_file = folder + "/nivel0/sub0/arquivo_0.bin"
    secret = "Y:\\" + support.P5_PASSWORD
    levels = ("info", "success", "warning", "error", "INFO", "Warning")
    queue = [
        [folder, "Logado", ""],
        [folder, "AutoLogagem", "55"],
        [folder, "Processando", ""],
        [folder, "erro", ""],
        [folder, " processar ", "(Manual) 11267"],
    ]
    return {
        "scan_tamanho_none_e_marca_nao_booleana": scenario(
            argv=["--scan", SCAN, "--auto-add"],
            results=[dict(ROW, local_path="Y:\\B", size_gb=None, selected=1)],
            append=[False, 0, None],
        ),
        "scan_controles_no_texto_e_no_caminho": scenario(
            argv=["--scan", SCAN + "\t\r\nx"], results=[dict(ROW, local_path="Y:\\A\tB\rC\nD")]
        ),
        "scan_com_segredo_no_caminho": scenario(
            argv=["--scan", secret], results=[dict(ROW, local_path=secret)]
        ),
        "scan_com_todos_os_argumentos": scenario(argv=EVERY_FLAG, results=[SHORT]),
        "eventos_niveis_de_log": scenario(events=[["@LOG", lv, "Mensagem " + lv, "d=1"] for lv in levels]),
        "eventos_log_grudado_em_linha_sem_quebra": scenario(events=INTERLEAVED),
        "eventos_texto_com_quebra": scenario(
            events=[
                ["LOG", {"msg": "a\nb\rc", "level": "info"}],
                ["START_ITEM", {"index": 1, "total": 1, "path": "a\nb"}],
            ]
        ),
        "leitura_local_como_ultimo_passo": scenario(events=[["@LOCAL", folder, False]], time_step=0.5),
        "leitura_local_pasta_ausente_no_modo_real": scenario(
            events=[["@LOCAL", "Y:\\NAO\\EXISTE", False], ["START", {"total_items": 0}]]
        ),
        "leitura_local_de_um_arquivo": scenario(
            events=[["@LOCAL", one_file, True], ["@LOCAL", one_file, False], ["START", {"total_items": 0}]]
        ),
        "leitura_local_duas_seguidas": scenario(
            events=[
                ["@LOCAL", folder, False],
                ["@LOCAL", folder, False],
                ["FINISHED", {"success_count": 0, "error_count": 0}],
            ],
            time_step=0.3,
        ),
        "leitura_local_um_aviso_por_arquivo": scenario(
            events=[["@LOCAL", folder, False], ["START", {"total_items": 0}]], time_step=2
        ),
        "leitura_local_um_aviso_a_cada_quatro": scenario(
            events=[["@LOCAL", folder, False], ["START", {"total_items": 0}]], time_step=0.25
        ),
        "fluxo_com_status_variados_na_fila": scenario(grid=queue),
        "fluxo_real_com_job_id_vazio": scenario(
            argv=["--cli", "--live", "--dryrun", "--ignore-schedule"],
            writer="scripted",
            grid=[[folder, "Processar", ""]],
            items={"1": {"submit": [True, ""]}},
        ),
        "fluxo_dryrun_sheet_por_extenso": scenario(
            argv=["--cli", "--dryrun-sheet"],
            grid=[[folder, "Processar", ""], ["Y:\\X\\AUSENTE", "Processar", ""]],
            time_step=0.4,
        ),
        **real_scan_scenarios(folder),
    }


def real_scan_scenarios(folder: str) -> dict[str, dict[str, Any]]:
    """--scan de ponta a ponta, com a varredura DE VERDADE nos dois lados (só a planilha é falsa).

    Os goldens (c) trocam a varredura por resultados fixos; aqui o main() do legado e o cli.main() do app
    novo varrem a mesma pasta do disco, com o cliente P5 real em simulação (main.py:450). A pasta é a do
    teste (caminho do próprio sistema), então legado e app novo a entendem do mesmo jeito em qualquer
    sistema; caminhos "Y:\\..." ficam com os goldens da varredura, que fazem o legado se portar como Windows.
    """
    scenario = support.scenario
    parent = str(Path(folder).parent)
    return {
        "varredura_de_verdade_pasta_ja_na_planilha": scenario(
            argv=["--scan", folder], grid=[[folder, "Concluido", "123"], [parent, "Processar", ""]]
        ),
        "varredura_de_verdade_com_inclusao": scenario(argv=["--scan", folder, "--auto-add"]),
        "varredura_de_verdade_com_dryrun": scenario(argv=["--scan", folder, "--dryrun", "--auto-add"]),
        "varredura_de_verdade_duas_pastas_sem_planilha": scenario(
            argv=["--scan", folder + "\n" + parent, "--auto-add"], read="none", append=[False, 0, "recusado"]
        ),
    }


def crash_scenarios() -> dict[str, dict[str, Any]]:
    """Roteiros que derrubam o legado no meio: o app novo tem de escrever o mesmo texto até ali."""
    scenario = support.scenario
    scan = ["--scan", SCAN]
    return {
        "scan_registro_sem_chave": scenario(argv=scan, results=[SHORT, {"local_path": "Y:\\B"}, SHORT]),
        "scan_status_none": scenario(argv=scan, results=[dict(ROW, local_path="Y:\\B", p5_status_str=None)]),
        "scan_caminho_none": scenario(argv=scan, results=[dict(ROW, local_path=None)]),
        "scan_inclusao_devolve_dois_valores": scenario(
            argv=[*scan, "--auto-add"], results=[SHORT], append=[True, 1]
        ),
        "escaneando_e_quebra": scenario(events=[["SCANNING", {"files": 1, "size": 2}], ["@RAISE", "x"]]),
        "escaneando_com_tamanho_em_texto": scenario(events=[["SCANNING", {"files": 1, "size": "2"}]]),
        "escaneando_sem_tamanho": scenario(
            events=[["START", {"total_items": 1}], ["SCANNING", {"files": 1}]]
        ),
        "log_com_nivel_none": scenario(events=[["LOG", {"level": None, "msg": "x"}]]),
        "log_que_nao_e_dicionario": scenario(events=[["LOG", "texto"]]),
        "progresso_com_velocidade_none": scenario(events=[["JOB_PROGRESS", {"speed": None}]]),
        "inicio_sem_total": scenario(events=[["START", {}]]),
        "item_concluido_sem_status": scenario(events=[["ITEM_COMPLETE", {"index": 1}]]),
        "fim_sem_contagens": scenario(events=[["FINISHED", {"status": "success"}]]),
    }


SAME_NAMES = sorted(same_scenarios(""))
CRASH_NAMES = sorted(crash_scenarios())


@pytest.fixture(scope="module")
def scenarios(tmp_path_factory: pytest.TempPathFactory) -> dict[str, dict[str, Any]]:
    """Todos os roteiros da revisão, com a pasta de verdade criada uma vez."""
    folder = make_folder(tmp_path_factory.mktemp("cli-revisao-pasta"))
    return {**same_scenarios(folder), **crash_scenarios()}


@pytest.fixture(scope="module")
def legacy(tmp_path_factory: pytest.TempPathFactory, scenarios: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Roda todos os roteiros no legado, em um subprocesso só."""
    sandbox = create_sandbox(tmp_path_factory.mktemp("cli-revisao"), config_ini=support.config_text())
    return support.run_legacy(sandbox, "legacy_terminal", scenarios)


@pytest.mark.parametrize("name", SAME_NAMES)
def test_terminal_igual_ao_do_legado_nos_casos_de_borda(
    name: str,
    scenarios: dict[str, dict[str, Any]],
    legacy: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Terminal, desfecho, esperas e chamadas idênticos aos do legado."""
    new = support.NewSide(monkeypatch, tmp_path / "dados").terminal(scenarios[name], capsys)
    support.assert_same_terminal(name, legacy[name], new)


@pytest.mark.parametrize("name", CRASH_NAMES)
def test_ate_a_quebra_do_legado_o_terminal_e_o_mesmo(
    name: str,
    scenarios: dict[str, dict[str, Any]],
    legacy: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """O legado morre com traceback (código 1); o app novo escreve o MESMO texto até ali e sai com 1."""
    old = legacy[name]
    new = support.NewSide(monkeypatch, tmp_path / "dados").terminal(scenarios[name], capsys)
    assert old["exit"] == 1 and old["ended"] not in (support.RETURNED, support.END_OF_SCRIPT), old["ended"]
    assert (new["exit"], new["ended"]) == (1, support.RETURNED)
    before, after = support.normalize_legacy(old), support.normalize_new(new)
    assert after.startswith(before), support.first_text_difference(before, after[: len(before)])
    tail = after[len(before) :]
    assert "[ERROR] Erro inesperado" in tail and "Traceback (most recent call last):" in tail
    assert old["calls"] == new["calls"] and old["grid"] == new["grid"]


def test_o_legado_passou_pelas_bordas_que_a_revisao_diz_provar(legacy: dict[str, Any]) -> None:
    """Confere, no texto do LEGADO, os pontos que interessam (golden não vazio)."""
    # main.py:516-517: a régua do bloco final sai ANTES de a linha das contagens falhar.
    assert legacy["fim_sem_contagens"]["out"].endswith("=" * 80 + "\n\n" + "=" * 80 + "\n")
    assert legacy["fim_sem_contagens"]["ended"] == "KeyError: 'success_count'"
    assert legacy["escaneando_e_quebra"]["out"].endswith("\r  Escaneando: 1 arquivos | 0.00 MB")
    assert legacy["escaneando_sem_tamanho"]["out"].endswith("[CLI] Iniciando gravação de 1 itens.\n")
    table = legacy["scan_registro_sem_chave"]["out"]
    assert table.count("Y:\\A\\260105_CURTA") == 1  # a tabela para na linha que quebra
    assert "| None GB\n" in legacy["scan_tamanho_none_e_marca_nao_booleana"]["out"]
    assert "Resultado: None\n" in legacy["scan_tamanho_none_e_marca_nao_booleana"]["out"]
    glued = legacy["eventos_log_grudado_em_linha_sem_quebra"]["out"]
    assert "Aguardando... (1)" in glued and "\n" not in glued[glued.index("Aguardando... (1)") :][:30]
    local = legacy["leitura_local_um_aviso_por_arquivo"]["out"]
    assert local.count("\r  Arquivos escaneados: ") == 9 and local.count("\r  [OK] Varredura") == 1
    assert support.P5_PASSWORD in legacy["scan_com_segredo_no_caminho"]["out"]
    assert legacy["scan_com_todos_os_argumentos"]["calls"][-1][0] == "reader.append"
    # A varredura de verdade rodou no legado: achou a pasta, leu a planilha e montou a tabela com ela.
    real = legacy["varredura_de_verdade_pasta_ja_na_planilha"]["out"]
    assert "Caminho identificado como Projeto individual" in real and "Total de pastas analisadas: 1" in real
    assert "260105_PASTA_REAL | Logado (123)" in real and "| Concluido " in real
    assert "modo Simulação/Mock" in legacy["varredura_de_verdade_com_dryrun"]["out"]
    assert legacy["varredura_de_verdade_com_inclusao"]["calls"][-1][0] == "reader.append"
    two = legacy["varredura_de_verdade_duas_pastas_sem_planilha"]
    assert "Total de pastas analisadas: 2" in two["out"] and "Resultado: recusado\n" in two["out"]
    assert len(two["calls"][-1][1]) == 2  # as duas pastas, não cadastradas, foram mandadas para inclusão

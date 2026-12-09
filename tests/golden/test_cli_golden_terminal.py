"""Golden da CLI (b) e (c): o texto do terminal do --cli e do --scan é o mesmo do legado.

O legado roda pelo harness (main() de verdade, com planilha falsa e relógio falso) e o app novo por
cli.main() com os mesmos dublês. Compara-se o terminal inteiro, byte a byte, depois de normalizar só o que
está declarado em cli_support.normalize_legacy / normalize_new: data e hora, caminho do config.ini, linhas
DEBUG (o app novo não as mostra), cabeçalho da sessão e "code=..." (só o app novo tem) e segredos mascarados.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from . import cli_support as support
from .harness import create_sandbox

MISSING = "Y:\\01_PROJETOS\\260105_AUSENTE"
LONG_PATH = "Y:\\01_PROJETOS\\CLIENTE_COM_NOME_COMPRIDO\\260105_PROJETO_DE_NOME_LONGO"
PATH_45 = "Y:\\" + "A" * 42
PATH_46 = "Y:\\" + "B" * 43


def make_folder(base: Path) -> str:
    """Cria a pasta de verdade lida pelos dois lados: nove arquivos em três níveis."""
    root = base / "260105_PASTA_REAL"
    for index in range(9):
        folder = root / ("nivel" + str(index % 3)) / ("sub" + str(index % 2))
        folder.mkdir(parents=True, exist_ok=True)
        # Arquivos pequenos: a ordem do os.walk muda de um sistema para outro, e o texto não pode mudar junto.
        (folder / f"arquivo_{index}.bin").write_bytes(b"x" * (10 * (index + 1)))
    return str(root)


def flow_scenarios(folder: str) -> dict[str, dict[str, Any]]:
    """Roteiros do --cli de ponta a ponta: simulação, simulação na planilha, modo real e agendador."""
    mixed = [
        [folder, "Processar", ""],
        [MISSING, "AutoLogagem", ""],
        ["", "Processar", ""],
        ["Y:\\01_PROJETOS\\260105_PAUSADA", "Processar", ""],
        ["Y:\\01_PROJETOS\\260105_LOGADA", "Logado", ""],
        ["  '" + folder + "'  ", "processar", ""],
    ]
    real = [[folder, "Processar", ""] for _ in range(4)] + [[MISSING, "Processar", ""]]
    items = {
        "2": {"tape": [False, "Nenhuma fita online no pool"]},
        "3": {"submit": [False, "O Job não pôde ser iniciado. Detalhes: erro sintético"]},
        "4": {
            "monitor": {
                "progress": [
                    {"status": "running", "pct": 12.5, "elapsed": 5, "eta": 35, "speed": 97.123},
                    {"status": "running", "pct": 99, "elapsed": 40, "eta": 0},
                ],
                "result": [False, "Erro"],
            }
        },
    }
    window = [True, "21:00", "06:00"]
    scenario = support.scenario
    return {
        "simulacao": scenario(grid=mixed, live={"5": "Pausa"}, time_step=0.5),
        "simulacao_com_dryrun": scenario(argv=["--cli", "--dryrun"], grid=mixed[:2]),
        "simulacao_na_planilha": scenario(argv=["--cli", "--sheet", "--ignore-schedule"], grid=mixed),
        "real_roteirizado": scenario(argv=["--cli", "--live"], writer="scripted", grid=real, items=items),
        "real_sem_conexao": scenario(argv=["--cli", "--live"], writer="scripted", connection=False),
        "planilha_ilegivel": scenario(read="none"),
        "planilha_invalida": scenario(valid=False),
        "fila_vazia": scenario(grid=[[folder, "Concluido", "123"]]),
        "agendador_espera_a_janela": scenario(
            grid=mixed[:2], scheduler=window, start="20:59:50", end_at_sleep=2 + 2 * 11 + 1
        ),
        "agendador_ignorado": scenario(argv=["--cli", "--ignore-schedule"], grid=mixed[:1], scheduler=window),
        "agendador_sem_conexao": scenario(
            argv=["--cli", "--live"],
            writer="scripted",
            connection=False,
            scheduler=window,
            start="22:00:00",
            end_at_sleep=1,
        ),
        "agendador_fila_vazia": scenario(
            grid=[[folder, "Erro", ""]], scheduler=window, start="23:30:00", end_at_sleep=1
        ),
        "agendador_fecha_no_meio": scenario(
            argv=["--cli", "--live"],
            writer="scripted",
            grid=real[:2],
            scheduler=[True, "21:00", "21:01"],
            start="21:00:58",
            time_step=0.3,
            end_at_sleep=4,
        ),
    }


def event_scenarios(folder: str) -> dict[str, dict[str, Any]]:
    """Sequências fixas de eventos entregues ao cli_callback (legado) e ao CliOutput (app novo)."""
    every_event = [
        ["LOG", {"msg": "Mensagem simples", "level": "info", "complex": "detalhe=1"}],
        ["LOG", {"msg": "Sem nível"}],
        ["LOG", {"level": "success"}],
        ["LOG", {"msg": "Aviso com acento: ação", "level": "warning", "complex": ""}],
        ["LOG", {"msg": "Erro", "level": "error"}],
        ["LOG", {"msg": "Nível inventado", "level": "qualquer"}],
        ["START", {"total_items": 3}],
        ["START_ITEM", {"index": 1, "total": 3, "path": LONG_PATH}],
        ["SCANNING", {"files": 10, "size": 1024**3}],
        ["SCANNING", {"files": 42, "size": 3.5 * 1024**2}],
        ["JOB_SUBMITTED", {"job_id": "11267"}],
        ["JOB_SUBMITTED", {"job_id": "2024", "job_id_inferred": True}],
        ["JOB_PROGRESS", {"job_id": "11267", "status": "running", "pct": 0, "elapsed": 0, "eta": 100}],
        ["JOB_PROGRESS", {"pct": 37.5, "elapsed": 12, "eta": 20, "speed": 118.26}],
        ["JOB_PROGRESS", {}],
        ["JOB_PROGRESS", {"pct": 100, "elapsed": 61, "eta": 0, "speed": 0}],
        ["ITEM_COMPLETE", {"index": 1, "path": LONG_PATH, "status": "Concluido"}],
        ["START_ITEM", {"index": 2, "total": 3, "path": ""}],
        ["SCANNING", {"files": 0, "size": 0}],
        ["ITEM_COMPLETE", {"index": 2, "path": "", "status": "erro"}],
        ["EVENTO_DESCONHECIDO", {"x": 1}],
        ["WAITING_SCHEDULE", {"start": "22:30", "end": "05:15", "now": "20:00:01", "active": False}],
        ["WAITING_SCHEDULE", {"start": "22:30", "end": "05:15", "now": "20:00:06", "connection_error": True}],
        ["WAITING_SCHEDULE", {"now": "20:00:11", "sheet_error": True}],
        ["WAITING_SCHEDULE", {"idle_waiting": True}],
        ["WAITING_SCHEDULE", {"start": "1", "end": "2", "now": "3", "cycle_complete": True}],
        ["WAITING_SCHEDULE", {"start": "1", "end": "2", "now": "3", "paused_in_loop": True}],
        ["LOG", {"msg": "Depois da espera", "level": "info"}],
        ["FINISHED", {"success_count": 1, "error_count": 1, "status": "success"}],
        ["FINISHED", {"success_count": 0, "error_count": 0, "status": "critical_error"}],
        ["FINISHED", {"success_count": 0, "error_count": 0, "status": "no_work"}],
        ["FINISHED", {"success_count": 7, "error_count": 9}],
    ]
    local = [
        ["START_ITEM", {"index": 1, "total": 2, "path": folder}],
        ["@LOCAL", folder, True],
        ["@LOG", "success", "Pasta escaneada com sucesso.", "bytes=1"],
        ["LOG", {"msg": "Pasta escaneada com sucesso.", "level": "success"}],
        ["@LOCAL", folder, False],
        ["ITEM_COMPLETE", {"index": 1, "path": folder, "status": "Concluido"}],
        ["@LOCAL", MISSING, True],
        ["@LOG", "info", "Linha de log sem detalhe", ""],
        ["@LOCAL", MISSING, True],
        ["JOB_PROGRESS", {"pct": 1}],
        ["@LOCAL", MISSING, False],
        ["@LOG", "warning", "Aviso depois da pasta ausente", "x='y'"],
        ["@LOCAL", folder, True],
        ["FINISHED", {"success_count": 1, "error_count": 0, "status": "success"}],
    ]
    scenario = support.scenario
    return {
        "eventos_todos": scenario(events=every_event),
        "eventos_todos_com_live": scenario(argv=["--cli", "--live", "--ignore-schedule"], events=every_event),
        "eventos_todos_com_sheet": scenario(argv=["--cli", "-sheet"], events=every_event),
        "eventos_leitura_local": scenario(events=local, time_step=0.5),
        "eventos_leitura_local_rapida": scenario(events=local),
        "eventos_nenhum": scenario(events=[]),
    }


def scan_scenarios() -> dict[str, dict[str, Any]]:
    """Roteiros do --scan com resultados fixos: larguras, corte do caminho, marcadas e inclusão."""
    row = {
        "p5_status_str": "Não Logado",
        "sheet_status": "Não Cadastrado",
        "size_gb": 12.34,
        "selected": True,
    }
    results = [
        dict(row, local_path="Y:\\A\\260105_CURTA"),
        dict(row, local_path=PATH_45, selected=False),
        dict(row, local_path=PATH_46, p5_status_str="Logado (Fita: 000123L8, 000124L8)", size_gb=0),
        dict(row, local_path=LONG_PATH, sheet_status="Concluido com Alerta e mais texto", size_gb=1024.0),
        dict(row, local_path="Y:\\Ação\\260105_ÇÃO", p5_status_str="", sheet_status="", size_gb="1.5"),
    ]
    none_selected = [dict(item, selected=False) for item in results]
    scan = "Y:\\01_PROJETOS"
    scenario = support.scenario
    return {
        "scan_tabela": scenario(argv=["--scan", scan], results=results),
        "scan_tabela_com_cli": scenario(argv=["--cli", "--live", "--scan", scan], results=results),
        "scan_auto_add": scenario(
            argv=["--scan", scan, "--auto-add"], results=results, append=[True, 4, "4 linhas incluídas."]
        ),
        "scan_auto_add_falhou": scenario(
            argv=["--auto-add", "--scan", scan],
            results=results,
            append=[False, 0, "Planilha somente leitura"],
        ),
        "scan_auto_add_sem_marcadas": scenario(argv=["--scan", scan, "--auto-add"], results=none_selected),
        "scan_dryrun": scenario(argv=["--scan", scan, "--dryrun"], results=results[:1]),
        "scan_sem_resultados": scenario(argv=["--scan", "Y:\\VAZIA", "--auto-add"], results=[]),
        "scan_planilha_ilegivel": scenario(argv=["--scan", scan], results=results[:2], read="none"),
        "scan_texto_com_varias_linhas": scenario(
            argv=["--scan", scan + "\nY:\\02_OUTRA"], results=results[:1]
        ),
    }


@pytest.fixture(scope="module")
def scenarios(tmp_path_factory: pytest.TempPathFactory) -> dict[str, dict[str, Any]]:
    """Todos os roteiros de terminal, com a pasta de verdade criada uma vez."""
    folder = make_folder(tmp_path_factory.mktemp("cli-pasta"))
    return {**flow_scenarios(folder), **event_scenarios(folder), **scan_scenarios()}


@pytest.fixture(scope="module")
def legacy(tmp_path_factory: pytest.TempPathFactory, scenarios: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Roda todos os roteiros no legado, em um subprocesso só."""
    sandbox = create_sandbox(tmp_path_factory.mktemp("cli-terminal"), config_ini=support.config_text())
    return support.run_legacy(sandbox, "legacy_terminal", scenarios)


FLOW_NAMES = sorted(flow_scenarios(""))
EVENT_NAMES = sorted(event_scenarios(""))
SCAN_NAMES = sorted(scan_scenarios())


def compare(
    name: str,
    scenarios: dict[str, dict[str, Any]],
    legacy: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Roda o roteiro no app novo e exige o mesmo terminal, desfecho, esperas e chamadas do legado."""
    new = support.NewSide(monkeypatch, tmp_path / "dados").terminal(scenarios[name], capsys)
    support.assert_same_terminal(name, legacy[name], new)
    return legacy[name], new


@pytest.mark.parametrize("name", FLOW_NAMES)
def test_terminal_do_cli_de_ponta_a_ponta(
    name: str,
    scenarios: dict[str, dict[str, Any]],
    legacy: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """(b) O fluxo inteiro pelo --cli escreve no terminal o mesmo texto que o legado, na mesma ordem."""
    old, new = compare(name, scenarios, legacy, monkeypatch, tmp_path, capsys)
    assert (
        "[CLI]" in new["out"] or "PROCESSAMENTO TERMINADO" in new["out"] or old["ended"] != support.RETURNED
    )


@pytest.mark.parametrize("name", EVENT_NAMES)
def test_terminal_do_cli_callback_para_sequencia_fixa_de_eventos(
    name: str,
    scenarios: dict[str, dict[str, Any]],
    legacy: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """(b) Para uma sequência fixa de eventos, o CliOutput escreve as mesmas linhas do cli_callback."""
    compare(name, scenarios, legacy, monkeypatch, tmp_path, capsys)


@pytest.mark.parametrize("name", SCAN_NAMES)
def test_terminal_do_scan(
    name: str,
    scenarios: dict[str, dict[str, Any]],
    legacy: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """(c) O --scan escreve o mesmo cabeçalho, a mesma tabela e as mesmas linhas de inclusão."""
    old, _new = compare(name, scenarios, legacy, monkeypatch, tmp_path, capsys)
    assert "VARREDURA E COMPARAÇÃO P5 / PLANILHA" in old["out"] and "Total de pastas analisadas" in old["out"]


def test_o_legado_escreveu_o_que_o_golden_diz_provar(legacy: dict[str, Any]) -> None:
    """Confere, no texto do LEGADO, que os roteiros passam pelas linhas que interessam (golden não vazio)."""
    flow = legacy["simulacao"]["out"]
    for expected in (
        "\r  Arquivos escaneados: 1 | Tamanho parcial: 0.00 MB",
        "\r  [OK] Varredura de arquivos locais: 9 arquivos | Tamanho total: 0.00 GB\n\r  Escaneando: 9 arq",
        "\r  Escaneando: 1500 arquivos | 256000.00 MB",
        "\r  Gravação: 100% | Decorrido:",
        "[CLI] Iniciando gravação de 5 itens.",
        "\n[CLI] Concluído item 4 com status: Pausa\n",
        " PROCESSAMENTO TERMINADO. Sucessos: 3 | Erros: 1\n",
        "INICIANDO FLUXO DE GRAVAÇÃO (Modo CLI: SIMULAÇÃO/DRYRUN) | [DEV: args=Namespace(cli=True, "
        "live=False, dryrun=None, dryrun_sheet=False, ignore_schedule=False, scan=None, auto_add=False)]",
    ):
        assert expected in flow, expected
    assert "(Modo CLI: PRODUÇÃO/LIVE)" in legacy["real_roteirizado"]["out"]
    assert "(Modo CLI: DRYRUN-SHEET)" in legacy["simulacao_na_planilha"]["out"]
    assert support.P5_PASSWORD in legacy["real_sem_conexao"]["out"]  # o legado mostra a senha no terminal
    assert legacy["real_sem_conexao"]["exit"] == 0  # e sai com 0 mesmo em critical_error
    waiting = legacy["agendador_espera_a_janela"]
    assert (
        "\r  [AGENDADOR] Fora da janela operacional (21:00 - 06:00). Aguardando... (20:59:50)"
        in waiting["out"]
    )
    assert waiting["ended"] == support.END_OF_SCRIPT and waiting["sleeps"][-1] == 300
    table = legacy["scan_tabela"]["out"]
    assert "..." + PATH_46[-42:] + " | " in table and f"{PATH_45:<45} | " in table
    assert "Inserindo 4 itens na planilha como 'AutoLogagem'..." in legacy["scan_auto_add"]["out"]
    assert "Inserindo" not in legacy["scan_auto_add_sem_marcadas"]["out"]
    closing = legacy["agendador_fecha_no_meio"]
    assert (
        "Pausando gravação até o próximo período operacional" in closing["out"]
        and closing["sleeps"] == [5] * 4
    )

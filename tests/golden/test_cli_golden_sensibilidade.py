"""Sensibilidade do golden da CLI: cada erro plantado no app novo precisa ser pego pela comparação.

Cada "mutante" troca, em processo (monkeypatch), uma peça da linha de comando por uma versão errada e roda
a MESMA comparação dos goldens (tabela-verdade ou terminal). Se a comparação continuar passando, o golden
não prova o que diz provar. Nada aqui cria processo além do subprocesso único do legado (30 s, teto de 2 GB).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from storio_archiver.app import cli, cli_modes, cli_output

from . import cli_support as support
from .harness import create_sandbox
from .test_cli_golden_terminal import event_scenarios, flow_scenarios, make_folder, scan_scenarios

SCAN = "Y:\\01_PROJETOS"
TRUTH_CASES: dict[str, list[str]] = {
    "cli": ["--cli"],
    "live": ["--cli", "--live"],
    "live+sheet": ["--cli", "--live", "--sheet"],
    "ignore": ["--cli", "--ignore-schedule"],
    "scan": ["--scan", SCAN],
    "scan+dryrun": ["--scan", SCAN, "--dryrun"],
    "scan+auto": ["--scan", SCAN, "--auto-add"],
    "scan+cli": ["--scan", SCAN, "--cli", "--live"],
    "nada": [],
}
Patch = Callable[[pytest.MonkeyPatch], None]


def set_attr(target: Any, name: str, value: Any) -> Patch:
    """Devolve o mutante que troca um atributo."""
    return lambda patch: patch.setattr(target, name, value)


def live_beats_sheet(args: Any) -> tuple[bool, bool]:
    """Precedência errada: --live na frente de --dryrun-sheet."""
    return (False, True) if args.live else (True, bool(args.dryrun_sheet))


def flow_ignores_schedule_flag(patch: pytest.MonkeyPatch) -> None:
    """--ignore-schedule nunca chega ao fluxo."""
    original = cli_modes.run_flow_guarded
    patch.setattr(
        cli_modes, "run_flow_guarded", lambda d, s, i, tally, deps: original(d, s, False, tally, deps)
    )


def cli_beats_scan(patch: pytest.MonkeyPatch) -> None:
    """Precedência errada: --cli na frente de --scan."""
    original = cli_modes.run_terminal_mode

    def wrong(args: Any, runtime: Any, write: Any) -> int:
        if args.cli:
            args.scan = None
        return original(args, runtime, write)

    patch.setattr(cli_modes, "run_terminal_mode", wrong)


def terminal_modes_open_the_interface(patch: pytest.MonkeyPatch) -> None:
    """--cli deixa de ir para o terminal e abre a interface."""
    patch.setattr(cli, "run_terminal", lambda args, raw: cli.run_interface(args, raw))


def add_everything(terminal: Any, results: list) -> list:
    """Inclusão automática sem olhar a marca "selected"."""
    cli_output.write_lines(terminal, cli_output.scan_table_head(len(results)))
    cli_output.write_lines(terminal, [cli_output.scan_row(record) for record in results])
    return list(results)


def job_submitted_gets_a_line(patch: pytest.MonkeyPatch) -> None:
    """JOB_SUBMITTED passa a escrever uma linha (o legado ignora o evento)."""
    original = cli_output.CliOutput.__call__

    def wrong(self: Any, event_type: str, data: dict) -> None:
        if event_type == "JOB_SUBMITTED":
            self.terminal.line(f"[CLI] Job submetido: {data['job_id']}")
        original(self, event_type, data)

    patch.setattr(cli_output.CliOutput, "__call__", wrong)


def scanning_written_at_once(patch: pytest.MonkeyPatch) -> None:
    """SCANNING escrito na hora, sem esperar o próximo passo (perde a ordem da linha "[OK]")."""
    original = cli_output.CliOutput.__call__

    def wrong(self: Any, event_type: str, data: dict) -> None:
        original(self, event_type, data)
        if event_type == "SCANNING":
            self.settle()

    patch.setattr(cli_output.CliOutput, "__call__", wrong)


def no_done_line(patch: pytest.MonkeyPatch) -> None:
    """A linha "[OK] Varredura de arquivos locais" nunca sai."""
    original = cli_output.CliOutput.settle
    patch.setattr(cli_output.CliOutput, "settle", lambda self, done=False: original(self, False))


def no_partial_line(patch: pytest.MonkeyPatch) -> None:
    """A linha "Arquivos escaneados" nunca sai."""
    original = cli_output.CliOutput.before_log
    patch.setattr(
        cli_output.CliOutput,
        "before_log",
        lambda self, code: original(self, "" if code == cli_output.CODE_SCAN_START else code),
    )


def critical_error_exits_with_one(completed: bool, tally: Any) -> int:
    """critical_error passa a sair com 1 (o legado sai com 0)."""
    return 1 if tally.finished == "critical_error" else 0


# nome -> (tipo de golden, roteiro ou caso que deve pegar, mutante)
MUTANTS: dict[str, tuple[str, str, Patch]] = {
    "live_na_frente_do_sheet": (
        "truth",
        "live+sheet",
        set_attr(cli_modes, "resolve_cli_mode", live_beats_sheet),
    ),
    "cli_sempre_real": ("truth", "cli", set_attr(cli_modes, "resolve_cli_mode", lambda args: (False, True))),
    "ignore_schedule_perdido": ("truth", "ignore", flow_ignores_schedule_flag),
    "scan_cliente_real": ("truth", "scan", set_attr(cli_modes, "scan_dry_runs", lambda args: (False, False))),
    "scan_varredura_simulada": (
        "truth",
        "scan",
        set_attr(cli_modes, "scan_dry_runs", lambda args: (True, True)),
    ),
    "scan_dryrun_sem_efeito": (
        "truth",
        "scan+dryrun",
        set_attr(cli_modes, "scan_dry_runs", lambda args: (True, False)),
    ),
    "cli_na_frente_do_scan": ("truth", "scan+cli", cli_beats_scan),
    "cli_abre_a_interface": ("truth", "cli", terminal_modes_open_the_interface),
    "ordem_dos_argumentos_no_log": (
        "terminal",
        "eventos_nenhum",
        set_attr(
            cli_modes,
            "LEGACY_ARGS",
            ("live", "cli", "dryrun", "dryrun_sheet", "ignore_schedule", "scan", "auto_add"),
        ),
    ),
    "nome_do_modo": (
        "terminal",
        "eventos_todos_com_live",
        set_attr(cli_modes, "cli_mode_name", lambda a, d: "X"),
    ),
    "regua_de_79": ("terminal", "eventos_nenhum", set_attr(cli_output, "RULE", "=" * 79)),
    "regua_da_tabela": ("terminal", "scan_tabela", set_attr(cli_output, "TABLE_RULE", "-" * 109)),
    "corte_em_41": ("terminal", "scan_tabela", set_attr(cli_output, "PATH_TAIL", 41)),
    "largura_46": ("terminal", "scan_tabela", set_attr(cli_output, "PATH_WIDTH", 46)),
    "inclui_tudo": ("terminal", "scan_auto_add", set_attr(cli_output, "write_scan_table", add_everything)),
    "inclui_sem_marcadas": (
        "terminal",
        "scan_auto_add_sem_marcadas",
        set_attr(cli_output, "write_scan_table", add_everything),
    ),
    "job_submetido_com_linha": ("terminal", "eventos_todos", job_submitted_gets_a_line),
    "scanning_na_hora": ("terminal", "simulacao", scanning_written_at_once),
    "sem_linha_ok": ("terminal", "eventos_leitura_local", no_done_line),
    "sem_linha_parcial": ("terminal", "simulacao", no_partial_line),
    "mebibyte_decimal": ("terminal", "eventos_todos", set_attr(cli_output, "MEBIBYTE", 1000**2)),
    "terminal_so_de_aviso": (
        "terminal",
        "simulacao",
        set_attr(cli_output, "TERMINAL_LEVEL", logging.WARNING),
    ),
    "terminal_com_debug": ("terminal", "simulacao", set_attr(cli_output, "TERMINAL_LEVEL", logging.DEBUG)),
    "janela_sem_padrao": (
        "terminal",
        "eventos_todos",
        set_attr(cli_output, "waiting_text", lambda data: f"\r  [AGENDADOR] {data['start']}"),
    ),
    "titulo_final": ("terminal", "fila_vazia", set_attr(cli_output, "finished_title", lambda data: " FIM")),
    "erro_critico_sai_com_1": (
        "terminal",
        "real_sem_conexao",
        set_attr(cli_modes, "flow_exit_code", critical_error_exits_with_one),
    ),
}


@pytest.fixture(scope="module")
def scenarios(tmp_path_factory: pytest.TempPathFactory) -> dict[str, dict[str, Any]]:
    """Os roteiros de terminal usados pelos mutantes (com a pasta de verdade)."""
    folder = make_folder(tmp_path_factory.mktemp("cli-mutantes-pasta"))
    everything = {**flow_scenarios(folder), **event_scenarios(folder), **scan_scenarios()}
    wanted = {target for kind, target, _patch in MUTANTS.values() if kind == "terminal"}
    return {name: everything[name] for name in sorted(wanted)}


@pytest.fixture(scope="module")
def legacy(tmp_path_factory: pytest.TempPathFactory, scenarios: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """O legado medido uma vez: os terminais dos roteiros e a tabela-verdade dos casos."""
    base = tmp_path_factory.mktemp("cli-mutantes")
    sandbox = create_sandbox(base, config_ini=support.config_text())
    terminal = support.run_legacy(sandbox, "legacy_terminal", scenarios)
    truth = support.run_legacy(sandbox, "legacy_truth_table", TRUTH_CASES)
    return {"terminal": terminal, "truth": truth}


def check(
    kind: str,
    target: str,
    scenarios: dict[str, dict[str, Any]],
    legacy: dict[str, Any],
    side: support.NewSide,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Roda a comparação do golden (a mesma dos testes de paridade) para um caso."""
    if kind == "truth":
        new = support.NewTruth(side).measure(TRUTH_CASES[target], capsys)
        assert new == legacy["truth"][target], f"{target}: {legacy['truth'][target]} x {new}"
    else:
        support.assert_same_terminal(
            target, legacy["terminal"][target], side.terminal(scenarios[target], capsys)
        )


@pytest.mark.parametrize("target", sorted({(kind, target) for kind, target, _patch in MUTANTS.values()}))
def test_sem_mutante_a_comparacao_passa(
    target: tuple[str, str],
    scenarios: dict[str, dict[str, Any]],
    legacy: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Controle: sem erro plantado, cada caso usado pelos mutantes é igual ao legado."""
    check(*target, scenarios, legacy, support.NewSide(monkeypatch, tmp_path / "dados"), capsys)


@pytest.mark.parametrize("name", sorted(MUTANTS))
def test_mutante_e_pego_pelo_golden(
    name: str,
    scenarios: dict[str, dict[str, Any]],
    legacy: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Com o erro plantado, a comparação com o legado tem de falhar."""
    kind, target, patch = MUTANTS[name]
    side = support.NewSide(monkeypatch, tmp_path / "dados")
    patch(monkeypatch)
    with pytest.raises(AssertionError):
        check(kind, target, scenarios, legacy, side, capsys)

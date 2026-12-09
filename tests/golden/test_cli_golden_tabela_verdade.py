"""Golden da CLI (a): para TODAS as combinações dos argumentos do legado, o modo resultante é o mesmo.

O legado é medido pelo harness (main() com run_backup_flow, FolderScanner, LTOWriter, SpreadsheetReader e
gui trocados por gravadores) e o app novo por cli.main() com os equivalentes trocados. Compara-se, para cada
lista de argumentos: o que roda (fluxo, varredura, interface ou nada), dry_run, sheet_write, ignore_schedule,
dry_run do cliente P5 e da varredura, a inclusão automática e o código de saída.
"""

from __future__ import annotations

import itertools
from pathlib import Path
from typing import Any

import pytest

from . import cli_support as support
from .harness import create_sandbox

SCAN_TEXT = "Y:\\01_PROJETOS"
SHEET_FORMS: tuple[list[str], ...] = ([], ["-sheet"], ["--sheet"], ["--dryrun-sheet"])
SCAN_FORMS: tuple[list[str], ...] = ([], ["--scan", SCAN_TEXT])
# Os nomes de opção do legado (main.py:412-418); "--scan" é o único que leva valor.
OPTIONS = (
    "--cli",
    "--live",
    "--dryrun",
    "-sheet",
    "--sheet",
    "--dryrun-sheet",
    "--ignore-schedule",
    "--scan",
)
OPTIONS_ALL = (*OPTIONS, "--auto-add")
EXTRAS: tuple[list[str], ...] = (
    ["--scan", SCAN_TEXT, "--cli"],
    ["--cli", "--scan", SCAN_TEXT],
    ["--scan=" + SCAN_TEXT],
    ["--scan", ""],  # texto vazio não é varredura: cai na interface
    ["--scan", "", "--cli"],  # ... ou no fluxo, se houver --cli
    ["--scan="],
    ["--scan"],  # falta o valor: erro do argparse
    ["--scan", "--cli"],
    ["--scan", SCAN_TEXT + "\\SEM-MARCADAS", "--auto-add"],  # nada marcado: não inclui
    ["--scan", SCAN_TEXT, "--scan", "Y:\\OUTRA"],
    ["--scan", SCAN_TEXT, "--auto-add", "--dryrun", "--live", "--sheet", "--ignore-schedule"],
    ["--cli", "--cli"],
    ["--cli", "--live", "--live"],
    ["--cli", "--dryrun", "--dryrun"],
    ["--cli", "-sheet", "--sheet", "--dryrun-sheet"],
    ["--live", "--cli"],
    ["--sheet", "--live", "--cli"],
    ["--ignore-schedule", "--dryrun", "--cli", "--live"],
    ["--live=1", "--cli"],
    ["--cli=1"],
    ["--nao-existe"],
    ["--cli", "--nao-existe"],
    ["solto"],
    ["--cli", "solto"],
    ["--auto-add", "--cli"],
    ["-sheet=1"],
    ["-s", "--cli"],
    ["-c"],
    ["-l"],
    ["--"],
    ["--", "--cli"],
    # Acrescentados na revisão: valor do --scan que parece opção, valor em branco, sobras e grafias erradas.
    ["--scan", "-x"],
    ["--scan", "--auto-add"],
    ["--scan=--cli"],
    ["--scan", " "],  # só espaço é texto "verdadeiro": é varredura
    ["--scan", "0"],
    ["--scan", "\n"],
    ["--scan", "-"],
    ["--scan", "@x"],
    ["--scan", "é ç"],
    ["--scan", SCAN_TEXT, "extra"],
    ["--scan", SCAN_TEXT, "--scan"],
    ["--scan", "a", "b", "--cli"],
    ["--scan", "--", "x"],
    ["--", "--scan", SCAN_TEXT],
    ["--cli", "--scan"],
    ["--cli", "--", "--live"],
    ["--scan", SCAN_TEXT, "--dryrun", "--dryrun"],
    ["--dryrun=1", "--cli"],
    ["--dryrun-sheet", "--dryrun", "--cli"],
    ["--ignore-schedule=x", "--cli"],
    ["--ignore", "--cli"],
    ["--auto", "--scan", SCAN_TEXT],
    ["--auto-add"],
    ["-sheetx"],
    ["-sheet", "-sheet"],
    ["-sheet", "--scan", SCAN_TEXT],
    ["-c", "--cli"],
    ["--CLI"],
    ["--Scan", SCAN_TEXT],
    ["-cli"],
    ["-scan", SCAN_TEXT],
    ["-live"],
    ["-dryrun"],
    ["--dry-run", "--cli"],
    ["--dryrun_sheet", "--cli"],
    ["--ignore_schedule", "--cli"],
    ["--auto_add", "--scan", SCAN_TEXT],
    ["@arquivo"],
    ["--cli", "@arquivo"],
    ["--cli", ""],
    [""],
    ["-"],
    ["--cli", "-"],
    ["--=x"],
    ["-h"],
    ["--help"],
    ["--h"],
    ["--he", "--cli"],
    # Segunda revisão: o mesmo argumento repetido (o último --scan vence) e várias abreviações juntas.
    ["--auto-add", "--auto-add", "--scan", SCAN_TEXT],
    ["--ignore-schedule", "--ignore-schedule", "--cli"],
    ["--scan", SCAN_TEXT, "--cli", "--scan", ""],  # o último --scan é vazio: deixa de ser varredura
    ["--scan", "", "--scan", SCAN_TEXT],
    ["--scan", SCAN_TEXT, "--scan=", "--live"],  # sem --cli e sem varredura: interface
    ["--sc", SCAN_TEXT, "--sc", "Y:\\OUTRA", "--au"],
    ["--scan=" + SCAN_TEXT, "--scan"],
    ["--c", "--l", "--i"],
    ["--c", "--sh", "--li"],
    ["--c", "--dryrun-", "--ig"],
    ["--sc", SCAN_TEXT, "--au", "--dryrun"],
    ["--sc", SCAN_TEXT, "--au", "--dryr"],  # --dryr é ambígua: erro, mesmo com o resto válido
    ["--c", "--s"],  # --s é ambígua (--sheet, --scan)
    ["--c", "--d"],
    ["--cl", "--liv", "--ignore-s", "--dryrun-sh"],
    ["-sh", "--cl"],
    ["-s", "-s", "--c"],
)
# Opções que só o app novo tem (cli.py): o que o legado recusava com erro e o app novo aceita.
NEW_OPTIONS = ("--server", "--port", "--data-dir", "--no-browser", "--selftest", "--version")
NEW_ONLY: tuple[list[str], ...] = (["--ser"], ["--no"], ["--v"], ["--p", "1"], ["--da", "x"], ["--se"])
AMBIGUOUS = "ambiguous option: "
# Pedidos de ajuda (e abreviações de --help): os dois mostram a ajuda e saem com 0, sem rodar nada.
HELP: tuple[list[str], ...] = (["-h"], ["--help"], ["--h"], ["--he", "--cli"])


def flag_combinations() -> list[list[str]]:
    """Todas as combinações de presença dos sete argumentos (as três formas do -sheet contam)."""
    cases = []
    switches = (["--cli"], ["--live"], ["--dryrun"], ["--ignore-schedule"], ["--auto-add"])
    for picks in itertools.product((False, True), repeat=len(switches)):
        chosen = [flag for pick, flags in zip(picks, switches, strict=True) if pick for flag in flags]
        for sheet, scan in itertools.product(SHEET_FORMS, SCAN_FORMS):
            cases.append([*chosen, *sheet, *scan])
    return cases


def abbreviations() -> list[list[str]]:
    """Cada prefixo de cada opção do legado: sozinho, com --cli e, se puder ser o --scan, com valor."""
    cases = []
    for option in OPTIONS_ALL:
        dashes = len(option) - len(option.lstrip("-"))
        for size in range(dashes + 1, len(option) + 1):
            prefix = option[:size]
            cases += [[prefix], ["--cli", prefix], [prefix, SCAN_TEXT], [prefix + "=" + SCAN_TEXT]]
            cases += [["--cli", prefix, SCAN_TEXT], [prefix, SCAN_TEXT, "--auto-add"]]
    return cases


def all_cases() -> dict[str, list[str]]:
    """Junta as combinações, as abreviações e os casos de borda, sem repetição (nome = os argumentos)."""
    cases: dict[str, list[str]] = {}
    for argv in [*flag_combinations(), *abbreviations(), *EXTRAS]:
        cases.setdefault(repr(argv), argv)
    return cases


def mode_of(entry: dict[str, Any]) -> dict[str, Any]:
    """O modo medido, sem o texto do erro do argparse (comparado à parte, por causa do nome do programa)."""
    return {key: value for key, value in entry.items() if key != "err"}


def argparse_error(entry: dict[str, Any]) -> str:
    """A mensagem de erro do argparse: o que vem depois de "programa: error: " na última linha do stderr."""
    lines = entry["err"].strip().splitlines()
    return lines[-1].split(": error: ", 1)[-1] if lines and ": error: " in lines[-1] else ""


CASES = all_cases()


@pytest.fixture(scope="module")
def legacy(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """Mede a tabela-verdade do legado uma vez (um subprocesso para todos os casos)."""
    sandbox = create_sandbox(tmp_path_factory.mktemp("cli-tabela"), config_ini=support.config_text())
    return support.run_legacy(sandbox, "legacy_truth_table", CASES)


@pytest.fixture
def new_truth(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> support.NewTruth:
    """Gravadores do app novo, com a pasta de dados do teste."""
    return support.NewTruth(support.NewSide(monkeypatch, tmp_path / "dados"))


def test_a_tabela_cobre_todas_as_combinacoes_e_abreviacoes() -> None:
    """Confere o tamanho do corpus: 2^5 x 4 formas do -sheet x 2 do --scan, mais prefixos e bordas."""
    assert len(flag_combinations()) == 32 * 4 * 2
    assert len(CASES) > 600
    prefixes = {argv[0] for argv in abbreviations() if len(argv) == 1}
    assert {"--c", "--l", "--d", "--dryrun-", "--s", "--sh", "--sc", "--i", "--a", "-s", "-shee"} <= prefixes


def test_tabela_verdade_igual_a_do_legado(
    legacy: dict[str, Any], new_truth: support.NewTruth, capsys: pytest.CaptureFixture[str]
) -> None:
    """Para cada lista de argumentos, o app novo roda a mesma coisa, com os mesmos valores e código."""
    differences = []
    for name, argv in CASES.items():
        new = mode_of(new_truth.measure(argv, capsys))
        if new != mode_of(legacy[name]):
            differences.append(f"{name}:\n  legado: {mode_of(legacy[name])}\n  novo:   {new}")
    assert not differences, f"{len(differences)} divergência(s):\n" + "\n".join(differences[:20])


def test_erro_do_argparse_igual_ao_do_legado(
    legacy: dict[str, Any], new_truth: support.NewTruth, capsys: pytest.CaptureFixture[str]
) -> None:
    """Quando o legado recusa os argumentos, o app novo recusa com a MESMA mensagem (e só então)."""
    differences, refused = [], 0
    for name, argv in CASES.items():
        old, new = argparse_error(legacy[name]), argparse_error(new_truth.measure(argv, capsys))
        refused += bool(old)
        if old.startswith(AMBIGUOUS) and new.startswith(old):
            # Abreviação ambígua: a lista do app novo é a do legado, na mesma ordem, mais as opções novas.
            extra = [text for text in new[len(old) :].split(", ") if text]
            if all(option in NEW_OPTIONS for option in extra):
                continue
        if old != new:
            differences.append(f"{name}:\n  legado: {old!r}\n  novo:   {new!r}")
    assert not differences, f"{len(differences)} divergência(s):\n" + "\n".join(differences[:20])
    assert refused > 100
    assert argparse_error(legacy["['--scan']"]) == "argument --scan: expected one argument"
    assert argparse_error(legacy["['--scan', '--cli']"]) == "argument --scan: expected one argument"
    assert argparse_error(legacy["['--s']"]) == "ambiguous option: --s could match --sheet, --scan"
    assert argparse_error(legacy["['--d']"]) == "ambiguous option: --d could match --dryrun, --dryrun-sheet"
    assert argparse_error(legacy["['--cli', 'solto']"]) == "unrecognized arguments: solto"


def test_diferenca_abreviacao_de_opcao_nova_deixa_de_ser_erro(
    tmp_path_factory: pytest.TempPathFactory, new_truth: support.NewTruth, capsys: pytest.CaptureFixture[str]
) -> None:
    """Único desvio da tabela: o que só casa com opção NOVA (--server, --port...) era erro no legado."""
    sandbox = create_sandbox(tmp_path_factory.mktemp("cli-novas"), config_ini=support.config_text())
    cases = {repr(argv): argv for argv in NEW_ONLY}
    old = support.run_legacy(sandbox, "legacy_truth_table", cases)
    assert all(entry["exit"] == 2 and entry["ran"] == "none" for entry in old.values())
    assert all(argparse_error(entry).startswith("unrecognized arguments: ") for entry in old.values())
    new = {name: new_truth.measure(argv, capsys) for name, argv in cases.items()}
    assert {name: (entry["ran"], entry["exit"]) for name, entry in new.items()} == {
        "['--ser']": ("gui", 0),  # --server
        "['--no']": ("gui", 0),  # --no-browser
        "['--v']": ("none", 0),  # --version
        "['--p', '1']": ("gui", 0),  # --port 1
        "['--da', 'x']": ("gui", 0),  # --data-dir x
        "['--se']": ("none", 2),  # ambíguo entre --server e --selftest: continua erro, com outra mensagem
    }
    assert argparse_error(new["['--se']"]) == "ambiguous option: --se could match --server, --selftest"
    # Nenhuma abreviação que o legado aceitava mudou de sentido: está provado na tabela inteira, acima.


def test_o_legado_passou_pelos_quatro_desfechos(legacy: dict[str, Any]) -> None:
    """Garante que a medição do legado não é vazia: há fluxo, varredura, interface e erro de argumento."""
    ran = {entry["ran"] for entry in legacy.values()}
    assert ran == {"flow", "scan", "gui", "none"}
    assert {entry["exit"] for entry in legacy.values()} == {0, 2}
    helped = {name for name, entry in legacy.items() if entry["ran"] == "none" and entry["exit"] == 0}
    assert helped == {repr(argv) for argv in HELP}  # fora a ajuda, "não rodou nada" é sempre erro (2)


@pytest.mark.parametrize(
    ("argv", "esperado"),
    [
        (["--cli"], {"dry_run": True, "sheet_write": False, "ignore_schedule": False}),
        (["--cli", "--dryrun"], {"dry_run": True, "sheet_write": False, "ignore_schedule": False}),
        (["--cli", "--live"], {"dry_run": False, "sheet_write": True, "ignore_schedule": False}),
        (["--cli", "--sheet"], {"dry_run": True, "sheet_write": True, "ignore_schedule": False}),
        (["--cli", "--live", "--sheet"], {"dry_run": True, "sheet_write": True, "ignore_schedule": False}),
        (["--cli", "--live", "--dryrun"], {"dry_run": False, "sheet_write": True, "ignore_schedule": False}),
        (["--cli", "--ignore-schedule"], {"dry_run": True, "sheet_write": False, "ignore_schedule": True}),
    ],
)
def test_precedencia_do_modo_cli_por_extenso(
    legacy: dict[str, Any], argv: list[str], esperado: dict[str, bool]
) -> None:
    """Valores por extenso (não só "igual ao legado"): --dryrun-sheet > --live > simulação."""
    flow = legacy[repr(argv)]["flow"]
    assert {key: flow[key] for key in esperado} == esperado and flow["callback"] is True


@pytest.mark.parametrize(
    ("argv", "writer_dry_run", "scanner_dry_run", "auto_add"),
    [
        (["--scan", SCAN_TEXT], True, False, False),
        (["--dryrun", "--scan", SCAN_TEXT], True, True, False),
        (["--auto-add", "--scan", SCAN_TEXT], True, False, True),
        (["--live", "--scan", SCAN_TEXT], True, False, False),
    ],
)
def test_esquisitice_do_scan_por_extenso(
    legacy: dict[str, Any], argv: list[str], writer_dry_run: bool, scanner_dry_run: bool, auto_add: bool
) -> None:
    """O cliente P5 do --scan nasce sempre em simulação; a varredura só com --dryrun (main.py:450-451)."""
    scan = legacy[repr(argv)]["scan"]
    assert (scan["writer_dry_run"], scan["scanner_dry_run"], scan["auto_add"]) == (
        writer_dry_run,
        scanner_dry_run,
        auto_add,
    )
    assert scan["writer_closed"] and scan["scanner_has_writer"] and scan["readers"] == 1
    assert len(scan["p5_keys"]) == 14

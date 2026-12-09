"""Testes dos modos --cli e --scan: precedência dos argumentos, códigos de saída, Ctrl+C e montagem."""

from __future__ import annotations

import argparse
import itertools
import json
import logging
import signal
import threading
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from storio_archiver.app import cli, cli_modes, factories, interface
from storio_archiver.app.cli_output import Terminal, TerminalLogHandler
from storio_archiver.archive import factories as archive_factories
from storio_archiver.core.clock import FakeClock
from storio_archiver.core.stop import StopToken

CONFIG = (
    "[P5]\nip = 203.0.113.9\nuser = operador\npassword = senha-p5-sintetica\nvolume = /Volumes/acervo\n\n"
    "[GoogleSheets]\nID = ID-FALSO-UNIDADE-0123456789-abcdefghij\nPage = Aba de teste\n\n"
    "[General]\ndebug = false\n\n[Scheduler]\nscheduler_enabled = false\n"
)


def parse(*argv: str) -> argparse.Namespace:
    """Lê os argumentos com o parser de verdade."""
    return cli.build_parser().parse_args(list(argv))


class FakeSheet:
    """Planilha falsa mínima: uma grade em memória."""

    created: list[tuple] = []

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self.grid = [["Y:\\01_PROJETOS\\260105_ALFA", "Processar", ""]]
        self.appended: list[Any] = []
        FakeSheet.created.append(args)

    def read_data(self) -> pd.DataFrame:
        return pd.DataFrame(self.grid, columns=["Caminho", "Status", "Job ID"])

    def validate_data(self, df: pd.DataFrame) -> bool:
        return True

    def get_status_of_row(self, row: int) -> str:
        return self.grid[row - 2][1]

    def append_autologagem_rows(self, items: list) -> tuple[bool, int, str]:
        self.appended.append(items)
        return True, len(items), f"{len(items)} linha(s) incluída(s)."


@pytest.fixture
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Pasta de dados sintética, com a planilha falsa no lugar da de verdade."""
    folder = tmp_path / "dados"
    folder.mkdir()
    (folder / "config.ini").write_text(CONFIG, encoding="utf-8")
    FakeSheet.created = []
    monkeypatch.setattr(archive_factories, "SheetClient", FakeSheet)
    monkeypatch.delenv("NSDCHAT_PATH", raising=False)
    return folder


# ---------------------------------------------------------------- funções puras


@pytest.mark.parametrize(
    ("live", "dryrun", "sheet"), list(itertools.product((False, True), (None, True), (False, True)))
)
def test_resolve_cli_mode_tem_a_precedencia_do_legado(live: bool, dryrun: bool | None, sheet: bool) -> None:
    args = argparse.Namespace(live=live, dryrun=dryrun, dryrun_sheet=sheet)
    expected = (True, True) if sheet else (False, True) if live else (True, False)
    assert cli_modes.resolve_cli_mode(args) == expected


def test_cabecalho_do_cli_e_namespace_do_legado() -> None:
    assert cli_modes.cli_header_text(parse("--cli"), True) == (
        "INICIANDO FLUXO DE GRAVAÇÃO (Modo CLI: SIMULAÇÃO/DRYRUN)"
    )
    assert cli_modes.cli_header_text(parse("--cli", "--live"), False).endswith("(Modo CLI: PRODUÇÃO/LIVE)")
    assert cli_modes.cli_header_text(parse("--cli", "--live", "-sheet"), True).endswith(
        "(Modo CLI: DRYRUN-SHEET)"
    )
    args = parse("--cli", "--ignore-schedule", "--port", "9999", "--data-dir", "x", "--no-browser")
    assert str(cli_modes.legacy_namespace(args)) == (
        "Namespace(cli=True, live=False, dryrun=None, dryrun_sheet=False, ignore_schedule=True, scan=None, "
        "auto_add=False)"
    )


def test_dry_run_do_scan_e_a_esquisitice_do_legado() -> None:
    assert cli_modes.scan_dry_runs(parse("--scan", "x")) == (True, False)
    assert cli_modes.scan_dry_runs(parse("--scan", "x", "--dryrun")) == (True, True)
    assert cli_modes.scan_dry_runs(parse("--scan", "x", "--live")) == (True, False)


def test_contagem_e_codigo_de_saida() -> None:
    seen: list[tuple[str, Any]] = []
    tally = cli_modes.FlowTally(lambda event_type, data: seen.append((event_type, data)))
    for status in ("Concluido", "Concluido com Alerta", "Erro", "erro", "Pausa", "Estado não identificado"):
        tally("ITEM_COMPLETE", {"index": 1, "path": "p", "status": status})
    tally("JOB_PROGRESS", "payload que não é dicionário")
    assert (tally.success_count, tally.error_count, tally.finished) == (2, 4, None)
    assert cli_modes.flow_exit_code(True, tally) == 0 and cli_modes.flow_exit_code(False, tally) == 1
    tally("FINISHED", {"success_count": 2, "error_count": 3, "status": "critical_error"})
    assert tally.finished == "critical_error" and cli_modes.flow_exit_code(True, tally) == 0
    tally("FINISHED", {"success_count": 0, "error_count": 0, "status": "stopped"})
    assert cli_modes.flow_exit_code(True, tally) == 130 and len(seen) == 9


# ---------------------------------------------------------------- Ctrl+C


def test_tratador_de_ctrl_c_e_instalado_e_devolvido() -> None:
    before = signal.getsignal(signal.SIGINT)
    handler = cli_modes.InterruptStop(StopToken(), Terminal(lambda text: None))
    with cli_modes.interrupt_guard(handler):
        assert signal.getsignal(signal.SIGINT) is handler
    assert signal.getsignal(signal.SIGINT) is before
    with pytest.raises(RuntimeError), cli_modes.interrupt_guard(handler):
        raise RuntimeError("o bloco quebrou")
    assert signal.getsignal(signal.SIGINT) is before


def test_tratador_anterior_que_nao_veio_do_python_vira_o_padrao(monkeypatch: pytest.MonkeyPatch) -> None:
    installed: list[Any] = []
    monkeypatch.setattr(signal, "signal", lambda number, handler: installed.append(handler))  # devolve None
    with cli_modes.interrupt_guard(cli_modes.InterruptStop(StopToken(), Terminal(lambda text: None))):
        pass
    assert installed[1] is signal.default_int_handler


def test_ctrl_c_ignorado_na_entrada_continua_ignorado() -> None:
    # "storio-archiver --cli &" dentro de um script nasce com o SIGINT ignorado, para o Ctrl+C dado ao script
    # não o atingir. O legado nunca mexia no sinal; instalar o tratador aqui faria esse Ctrl+C parar o fluxo.
    before = signal.getsignal(signal.SIGINT)
    handler = cli_modes.InterruptStop(StopToken(), Terminal(lambda text: None))
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        assert cli_modes.install_interrupt(handler) == (False, None)
        with cli_modes.interrupt_guard(handler):
            assert signal.getsignal(signal.SIGINT) is signal.SIG_IGN
        assert signal.getsignal(signal.SIGINT) is signal.SIG_IGN
    finally:
        signal.signal(signal.SIGINT, before)
    assert handler.count == 0


def test_tratador_de_ctrl_c_fora_da_thread_principal_nao_quebra() -> None:
    before = signal.getsignal(signal.SIGINT)
    handler = cli_modes.InterruptStop(StopToken(), Terminal(lambda text: None))
    done: list[str] = []

    def work() -> None:
        with cli_modes.interrupt_guard(handler):
            done.append("rodou")

    thread = threading.Thread(target=work)
    thread.start()
    thread.join(10)
    assert done == ["rodou"] and signal.getsignal(signal.SIGINT) is before


def test_pedido_de_parada_roda_em_thread_propria() -> None:
    stop, written = StopToken(), []
    handler = cli_modes.InterruptStop(stop, Terminal(written.append))
    handler(signal.SIGINT, None)
    for thread in threading.enumerate():
        if thread.name == "cli-parada":
            thread.join(10)
    assert stop.requested and written and written[0].startswith("\n[CLI] Parada pedida (Ctrl+C).")


# ---------------------------------------------------------------- modos de ponta a ponta (só o app novo)


def read_jsonl(folder: Path) -> list[dict[str, Any]]:
    """Lê o arquivo JSONL de log da pasta de dados."""
    text = (folder / "logs" / "storio-archiver.jsonl").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines()]


def test_cli_monta_o_runtime_sem_servidor_sem_trava_e_sem_terminal_do_log(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    seen: dict[str, Any] = {}

    def fake_mode(args: argparse.Namespace, runtime: Any, write: Any) -> int:
        seen.update(mode=runtime.mode, levels=runtime.logging.levels(), write=write)
        seen["threads"] = [thread.name for thread in threading.enumerate()]
        return 0

    monkeypatch.setattr(cli_modes, "run_terminal_mode", fake_mode)
    monkeypatch.setattr(cli, "run_interface", lambda args, raw: pytest.fail("abriu a interface"))
    monkeypatch.setattr(interface, "start_web", lambda runtime, port: pytest.fail("subiu o servidor"))
    assert cli.main(["--cli", "--data-dir", str(data_dir)]) == 0
    assert seen["mode"] == "cli" and "console" not in seen["levels"] and seen["write"] is cli.write_out
    assert not any("uvicorn" in name.lower() or "heartbeat" in name.lower() for name in seen["threads"])
    assert not (data_dir / ".storio-archiver.lock").exists()  # sem trava de instância, como no legado
    assert "code=APP-STOP" in (data_dir / "ingest.log").read_text(encoding="utf-8")


@pytest.mark.parametrize("argv", [["--cli"], ["--scan", "Y:\\A"]])
def test_pasta_de_dados_impossivel_avisa_sem_traceback(
    argv: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # --data-dir apontando para um ARQUIVO: antes da correção o processo morria com traceback do mkdir.
    blocker = tmp_path / "arquivo-no-lugar-da-pasta"
    blocker.write_text("x", encoding="utf-8")
    monkeypatch.setattr(cli_modes, "run_terminal_mode", lambda *args: pytest.fail("rodou sem pasta de dados"))
    assert cli.main([*argv, "--data-dir", str(blocker)]) == 1
    captured = capsys.readouterr()
    assert captured.out.startswith("Não foi possível preparar a pasta de dados do Storio-Archiver: ")
    assert captured.out.count("\n") == 1 and blocker.name in captured.out
    assert "Traceback" not in captured.out + captured.err


def test_pasta_de_dados_impossivel_sem_terminal_so_devolve_o_codigo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    blocker = tmp_path / "arquivo-no-lugar-da-pasta"
    blocker.write_text("x", encoding="utf-8")
    monkeypatch.setattr(cli.sys, "stdout", None)
    assert cli.main(["--cli", "--data-dir", str(blocker)]) == 1


def test_linha_do_config_do_legado_sai_uma_vez_no_terminal_e_no_ingest(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # O bootstrap lê o config.ini antes de o log existir, guarda os registros dessa leitura e os reemite
    # com o log ligado: a linha do legado ("Arquivo config.ini lido com sucesso.", config.py:42) sai uma vez.
    monkeypatch.setattr(cli_modes, "run_backup_flow", lambda **kwargs: None)
    assert cli.main(["--cli", "--data-dir", str(data_dir)]) == 0
    legacy_line = "[INFO] Arquivo config.ini lido com sucesso. | [DEV: code=CONFIG-LOADED | path="
    out = capsys.readouterr().out
    assert out.count(legacy_line) == 1 and "total_keys=8]" in out
    assert out.index("code=APP-START") < out.index(legacy_line) < out.index("INICIANDO FLUXO DE GRAVAÇÃO")
    assert (data_dir / "ingest.log").read_text(encoding="utf-8").count(legacy_line) == 1


@pytest.mark.parametrize(
    ("status", "code"), [("success", 0), ("no_work", 0), ("critical_error", 0), ("stopped", 130)]
)
def test_codigo_de_saida_do_cli_por_status_final(
    data_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    status: str,
    code: int,
) -> None:
    seen: dict[str, Any] = {}

    def flow(**kwargs: Any) -> None:
        seen.update(kwargs, stop_requested=kwargs["deps"].stop.requested)
        kwargs["event_callback"]("FINISHED", {"success_count": 0, "error_count": 0, "status": status})

    def stale_stop(*args: Any, **kwargs: Any) -> Any:
        runtime = original(*args, **kwargs)
        runtime.stop.request("pedido antigo")
        return runtime

    original = cli.build_runtime
    monkeypatch.setattr(cli, "build_runtime", stale_stop)
    monkeypatch.setattr(cli_modes, "run_backup_flow", flow)
    assert cli.main(["--cli", "--live", "--ignore-schedule", "--data-dir", str(data_dir)]) == code
    assert (seen["dry_run"], seen["sheet_write"], seen["ignore_schedule"]) == (False, True, True)
    assert seen["stop_requested"] is False  # o pedido antigo é limpo antes de o fluxo começar
    assert isinstance(seen["event_callback"], cli_modes.FlowTally)
    assert not any(isinstance(h, TerminalLogHandler) for h in logging.getLogger("storio.archiver").handlers)
    out = capsys.readouterr().out
    assert "PROCESSAMENTO" in out and "code=CLI-FLOW-START" in out


def test_fluxo_de_verdade_em_simulacao_pela_linha_de_comando(
    data_dir: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = FakeClock()
    original = cli.build_runtime

    def with_fake_clock(*args: Any, **kwargs: Any) -> Any:
        runtime = original(*args, **kwargs)
        runtime.clock = clock  # sem isto o monitor simulado dormiria 11 x 0,5 s de verdade
        return runtime

    monkeypatch.setattr(cli, "build_runtime", with_fake_clock)
    assert cli.main(["--cli", "--ignore-schedule", "--data-dir", str(data_dir)]) == 0
    assert clock.sleeps == [0.5] * 11
    out = capsys.readouterr().out
    assert "[CLI] Iniciando gravação de 1 itens." in out
    assert "\r  Escaneando: 1500 arquivos | 256000.00 MB" in out
    assert "\n[CLI] Concluído item 1 com status: Concluido\n" in out
    assert out.endswith(" PROCESSAMENTO TERMINADO. Sucessos: 1 | Erros: 0\n" + "=" * 80 + "\n")
    assert "senha-p5-sintetica" not in out and "ID-FALSO-UNIDADE-0123456789-abcdefghij" not in out
    records = read_jsonl(data_dir)
    codes = {record["code"] for record in records}
    assert {"CLI-MODE", "CLI-FLOW-MODE", "CLI-FLOW-START", "CLI-FLOW", "CLI-FLOW-END", "CLI-END"} <= codes
    assert {"APP-FACTORIES", "APP-FACTORY-FLOW"} <= codes
    timed = [record for record in records if record["code"] == "CLI-FLOW"]
    assert [record["phase"] for record in timed] == ["start", "end"] and timed[1]["duration_ms"] >= 0
    assert FakeSheet.created[0][:2] == ("ID-FALSO-UNIDADE-0123456789-abcdefghij", "Aba de teste")


def test_varredura_de_verdade_pela_linha_de_comando(
    data_dir: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    project = tmp_path / "acervo" / "260105_PROJETO"
    project.mkdir(parents=True)
    (project / "a.bin").write_bytes(b"x" * 2048)
    made: list[factories.AppFactories] = []
    original = factories.build_factories

    def remember(*args: Any, **kwargs: Any) -> factories.AppFactories:
        made.append(original(*args, **kwargs))
        return made[-1]

    monkeypatch.setattr(cli_modes, "build_factories", remember)
    assert cli.main(["--scan", str(project), "--auto-add", "--data-dir", str(data_dir)]) == 0
    out = capsys.readouterr().out
    assert f" VARREDURA E COMPARAÇÃO P5 / PLANILHA: {project}\n" in out
    assert "\nTotal de pastas analisadas: 1\n\n" in out and "Resultado: 1 linha(s) incluída(s).\n" in out
    assert "Inserindo 1 itens na planilha como 'AutoLogagem'..." in out
    tracker = made[0].tracker
    assert tracker.get_snapshot()["history"], "o cliente P5 da varredura usa o rastreador das fábricas"
    records = read_jsonl(data_dir)
    scan_ids = {record.get("run_id") for record in records if record["code"].startswith("SCAN-")}
    assert len(scan_ids) == 1 and None not in scan_ids  # a CLI abre o contexto com o run_id da varredura
    assert {"CLI-SCAN-MODE", "CLI-SCAN", "CLI-SCAN-TABLE", "CLI-SCAN-AUTO-ADD"} <= {
        r["code"] for r in records
    }


def test_ctrl_c_na_varredura_sai_com_130(
    data_dir: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    closed: list[bool] = []

    class Interrupted:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def scan_and_compare(self, *args: Any, **kwargs: Any) -> list:
            raise KeyboardInterrupt

    class Writer:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def close(self) -> None:
            closed.append(True)

    monkeypatch.setattr(factories, "FolderScanner", Interrupted)
    monkeypatch.setattr(archive_factories, "P5Client", Writer)
    assert cli.main(["--scan", "Y:\\A", "--data-dir", str(data_dir)]) == 130
    assert closed == [True] and capsys.readouterr().out.count("Encerrado por Ctrl+C") == 1


def test_falha_ao_fechar_o_cliente_p5_do_scan_sobe_como_no_legado(
    data_dir: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    class Scanner:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def scan_and_compare(self, *args: Any, **kwargs: Any) -> list:
            return []

    class Writer:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def close(self) -> None:
            raise OSError("falha sintética ao fechar")

    monkeypatch.setattr(factories, "FolderScanner", Scanner)
    monkeypatch.setattr(archive_factories, "P5Client", Writer)
    assert cli.main(["--scan", "Y:\\A", "--data-dir", str(data_dir)]) == 1
    out = capsys.readouterr().out
    assert (
        "Total de pastas analisadas" not in out
    )  # main.py:455-456: o close() sem try derruba antes da tabela
    assert "[ERROR] Erro inesperado na linha de comando: falha sintética ao fechar" in out

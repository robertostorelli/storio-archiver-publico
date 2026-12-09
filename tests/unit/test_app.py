"""Testes da entrada do app: argumentos, instância única, autoteste e montagem."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from storio_archiver import __version__
from storio_archiver.app import cli, selftest
from storio_archiver.app.bootstrap import build_runtime, shutdown_runtime
from storio_archiver.app.instance import InstanceLock


def test_argumentos_do_legado_continuam_iguais():
    args = cli.build_parser().parse_args(["--cli", "--live", "--ignore-schedule"])
    assert args.cli and args.live and args.ignore_schedule and args.dryrun is None
    for apelido in ("-sheet", "--sheet", "--dryrun-sheet"):
        assert cli.build_parser().parse_args(["--cli", apelido]).dryrun_sheet is True
    varredura = cli.build_parser().parse_args(["--scan", r"Y:\01_PASTA", "--auto-add"])
    assert varredura.scan == r"Y:\01_PASTA" and varredura.auto_add


@pytest.mark.parametrize(
    ("abreviado", "campo"),
    [
        ("--li", "live"),
        ("--ig", "ignore_schedule"),
        ("--au", "auto_add"),
        ("--cl", "cli"),
        ("--sh", "dryrun_sheet"),
    ],
)
def test_abreviacoes_do_legado_nao_ficaram_ambiguas(abreviado: str, campo: str):
    args = cli.build_parser().parse_args([abreviado])
    assert getattr(args, campo) is True


def test_versao_e_modos_de_terminal(capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch):
    assert cli.main(["--version"]) == cli.EXIT_OK
    assert __version__ in capsys.readouterr().out
    chamados: list[list[str]] = []
    monkeypatch.setattr(cli, "run_terminal", lambda args, raw: chamados.append(raw) or 7)
    monkeypatch.setattr(cli, "run_interface", lambda args, raw: 9)
    assert (
        cli.main(["--cli"]) == 7
        and cli.main(["--scan", "x"]) == 7
        and cli.main(["--scan", "x", "--cli"]) == 7
    )
    assert cli.main([]) == 9 and cli.main(["--scan", ""]) == 9  # texto vazio não é varredura (como no legado)
    assert chamados == [["--cli"], ["--scan", "x"], ["--scan", "x", "--cli"]]


def test_emit_sem_terminal_nao_quebra(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(sys, "stdout", None)
    cli.emit("sem terminal")


def test_trava_de_instancia_no_mesmo_processo(tmp_path: Path):
    primeira, segunda = InstanceLock(tmp_path / ".trava"), InstanceLock(tmp_path / ".trava")
    assert primeira.acquire({"port": 1234, "url": "http://127.0.0.1:1234/entrar?token=x"})
    assert primeira.read_owner()["port"] == 1234
    primeira.release()
    assert segunda.acquire() and segunda.read_owner() is None
    segunda.release()
    assert not (tmp_path / ".trava").exists()


def test_trava_de_instancia_entre_processos(tmp_path: Path):
    trava = tmp_path / ".trava"
    codigo = (
        "import sys, time\n"
        "from pathlib import Path\n"
        "from storio_archiver.app.instance import InstanceLock\n"
        "lock = InstanceLock(Path(sys.argv[1]))\n"
        "print(lock.acquire({'port': 9}), flush=True)\n"
        "time.sleep(float(sys.argv[2]))\n"
    )
    dono = subprocess.Popen(
        [sys.executable, "-c", codigo, str(trava), "3"], stdout=subprocess.PIPE, text=True
    )
    try:
        assert dono.stdout is not None and dono.stdout.readline().strip() == "True"
        outra = InstanceLock(trava)
        assert outra.acquire() is False
        assert outra.read_owner()["port"] == 9
    finally:
        dono.kill()
        dono.wait()
    depois = InstanceLock(trava)
    assert depois.acquire() is True
    depois.release()


def test_ficha_da_instancia_so_para_o_usuario(tmp_path: Path):
    lock = InstanceLock(tmp_path / ".trava")
    assert lock.acquire({"url": "http://127.0.0.1:1/entrar?token=segredo"})
    ficha = tmp_path / ".trava.json"
    assert json.loads(ficha.read_text(encoding="utf-8"))["pid"] > 0
    if sys.platform != "win32":
        assert ficha.stat().st_mode & 0o077 == 0
    lock.release()


def test_autoteste_passa():
    mensagens: list[str] = []
    assert selftest.run(mensagens.append) == 0
    assert mensagens and mensagens[-1].startswith("autoteste: ok")


def test_autoteste_do_executavel_cobra_o_manual(monkeypatch: pytest.MonkeyPatch):
    """No executável, a Ajuda sem o manual dentro do pacote reprova o autoteste."""
    from storio_archiver.web import help as ajuda

    monkeypatch.setattr(selftest, "is_frozen", lambda: True)
    monkeypatch.setattr(ajuda, "dev_root", lambda: None)
    mensagens: list[str] = []
    assert selftest.run(mensagens.append) == 1
    assert "autoteste: FALHOU: o manual não veio no pacote" in mensagens


def test_montagem_registra_cabecalho_sem_vazar_token(tmp_path: Path):
    runtime = build_runtime("server", str(tmp_path), env={"HOME": str(tmp_path)}, argv=["--server"])
    try:
        runtime.logging.flush()
        texto = runtime.paths.ingest_log.read_text(encoding="utf-8")
        assert "code=APP-START" in texto and "code=CONFIG-MISSING" in texto
        assert runtime.local_token not in texto
        assert runtime.redactor.redact(f"x {runtime.local_token} y") == "x *** y"
    finally:
        shutdown_runtime(runtime)
    assert "code=APP-STOP" in runtime.paths.ingest_log.read_text(encoding="utf-8")


def test_segunda_abertura_em_modo_servidor_avisa_e_sai(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    lock = InstanceLock(tmp_path / ".storio-archiver.lock")
    assert lock.acquire({"url": "http://127.0.0.1:1/entrar?token=x"})
    try:
        assert cli.main(["--server", "--data-dir", str(tmp_path)]) == cli.EXIT_BUSY
        assert "já está aberto" in capsys.readouterr().out
    finally:
        lock.release()


def test_autoteste_acusa_biblioteca_que_falta(monkeypatch):
    """Sem uma biblioteca carregada só na hora do uso (ex.: paramiko), o autoteste aponta o nome."""
    monkeypatch.setattr(selftest, "DEPENDENCIES", ("paramiko", "biblioteca_que_nao_existe_xyz"))
    problemas = selftest.check_dependencies()
    assert len(problemas) == 1 and "biblioteca_que_nao_existe_xyz" in problemas[0]


def test_autoteste_confere_paramiko_e_planilha():
    """O SSH do P5 e a planilha estão na lista conferida pelo autoteste do pacote."""
    for nome in ("paramiko", "gspread", "google.oauth2.service_account", "pandas"):
        assert nome in selftest.DEPENDENCIES

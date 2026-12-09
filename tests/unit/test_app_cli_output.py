"""Testes da saída do terminal da linha de comando: cli_callback, linhas de log e tabela da varredura."""

from __future__ import annotations

import io
import logging
import os
import sys
from typing import Any

import pytest

from storio_archiver.app import cli, cli_output
from storio_archiver.app.cli_output import CliOutput, Terminal, TerminalLogHandler
from storio_archiver.config.redaction import Redactor
from storio_archiver.core.events import EventBus
from storio_archiver.logs.api import get_logger
from storio_archiver.logs.formatters import INGEST_LINE_RE
from storio_archiver.logs.levels import register_levels

RULE = "=" * 80


def make_output() -> tuple[CliOutput, list[str]]:
    """Devolve a saída ligada a uma lista que guarda cada escrita."""
    written: list[str] = []
    return CliOutput(Terminal(written.append)), written


@pytest.fixture
def log_tree() -> Any:
    """Deixa a árvore de log do app aceitando tudo durante o teste e a devolve como estava."""
    register_levels()
    root = logging.getLogger("storio.archiver")
    before = (root.level, root.propagate)
    root.setLevel(1)
    root.propagate = False
    yield root
    root.setLevel(before[0])
    root.propagate = before[1]


# ---------------------------------------------------------------- Terminal e escrita de verdade


def test_terminal_mascara_e_nao_levanta() -> None:
    written: list[str] = []
    terminal = Terminal(written.append, Redactor(["senha-sintetica"]).redact)
    terminal.write("a senha-sintetica b")
    terminal.line("fim")
    assert written == ["a *** b", "fim\n"] and terminal.failures == 0
    quebrado = Terminal(lambda text: 1 / 0)
    quebrado.line("x")
    assert quebrado.failures == 1


def test_terminal_deixa_ctrl_c_passar() -> None:
    def interrompe(text: str) -> None:
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        Terminal(interrompe).write("x")


def test_write_out_escreve_cru_e_descarrega(capsys: pytest.CaptureFixture[str]) -> None:
    cli.write_out("\r  sem quebra")
    cli.write_out(" | linha\n")
    assert capsys.readouterr().out == "\r  sem quebra | linha\n"


def test_write_out_sem_terminal_e_com_terminal_limitado(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "stdout", None)
    cli.write_out("nada acontece")
    raw = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(raw, encoding="ascii", newline=""))
    cli.write_out("Gravação: 10%\n")
    assert raw.getvalue() == b"Grava??o: 10%\n"


def test_terminal_que_morre_e_aposentado_e_o_processo_segue(monkeypatch: pytest.MonkeyPatch) -> None:
    # Pipe de verdade com o leitor fechado (o "| head" que terminou): a primeira escrita falha e avisa quem
    # chamou; daí em diante a saída vai para o vazio, e o descarregamento do fim do processo não falha mais.
    read_fd, write_fd = os.pipe()
    stream = open(write_fd, "w", encoding="utf-8")  # noqa: SIM115 - fechado no fim do teste
    os.close(read_fd)
    monkeypatch.setattr(sys, "stdout", stream)
    try:
        with pytest.raises(OSError):
            cli.write_out("primeira linha\n")
        cli.write_out("segunda linha\n")
        stream.flush()  # sem a troca, este flush levantaria de novo (e o Python sairia com 120)
        assert os.name == "nt" or os.path.samestat(os.fstat(write_fd), os.stat(os.devnull))
    finally:
        stream.close()


@pytest.mark.skipif(os.name == "nt", reason="pipe sem bloqueio cheio só é simples de montar fora do Windows")
def test_terminal_ocupado_nao_e_aposentado(monkeypatch: pytest.MonkeyPatch) -> None:
    # Saída sem bloqueio e cheia (quem lê o terminal está lento): a escrita falha AGORA, mas é passageiro.
    # Antes da correção, qualquer OSError aposentava o terminal e o resto da execução ia para o vazio.
    read_fd, write_fd = os.pipe()
    os.set_blocking(write_fd, False)
    os.set_blocking(read_fd, False)
    stream = open(write_fd, "w", encoding="utf-8")  # noqa: SIM115 - fechado no fim do teste
    monkeypatch.setattr(sys, "stdout", stream)
    try:
        with pytest.raises(BlockingIOError):
            for _ in range(100_000):
                cli.write_out("x" * 1023 + "\n")
        assert not os.path.samestat(os.fstat(write_fd), os.stat(os.devnull))  # continua sendo o terminal
        while True:  # o leitor volta a ler: esvazia o que estava parado
            try:
                os.read(read_fd, 1 << 20)
            except BlockingIOError:
                break
        cli.write_out("depois da espera\n")
        assert os.read(read_fd, 1 << 20).endswith(b"depois da espera\n")
    finally:
        os.close(read_fd)
        stream.close()


def test_aposentar_terminal_sem_descritor_nao_levanta() -> None:
    cli.retire_terminal(io.StringIO())  # sem fileno (terminal capturado): não há o que trocar
    cli.retire_terminal(object())
    fechado = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
    fechado.close()
    cli.retire_terminal(fechado)


def test_terminal_conta_a_falha_do_terminal_morto_e_continua(monkeypatch: pytest.MonkeyPatch) -> None:
    read_fd, write_fd = os.pipe()
    stream = open(write_fd, "w", encoding="utf-8")  # noqa: SIM115 - fechado no fim do teste
    os.close(read_fd)
    monkeypatch.setattr(sys, "stdout", stream)
    try:
        terminal = Terminal(cli.write_out)
        terminal.line("a")
        terminal.line("b")
        assert terminal.failures == 1  # só a primeira falha; depois o terminal é o vazio
    finally:
        stream.close()


def test_prepare_terminal_so_mexe_no_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    class Stream:
        calls: list[str] = []

        def reconfigure(self, encoding: str) -> None:
            self.calls.append(encoding)

    stream = Stream()
    monkeypatch.setattr(sys, "stdout", stream)
    monkeypatch.setattr(sys, "stderr", None)  # sem stderr (executável de janela): não pode quebrar
    monkeypatch.setattr(sys, "platform", "linux")
    cli.prepare_terminal()
    assert stream.calls == []
    monkeypatch.setattr(sys, "platform", "win32")
    cli.prepare_terminal()
    assert stream.calls == ["utf-8"]


def test_ajuda_no_windows_sai_em_utf8_como_no_legado(monkeypatch: pytest.MonkeyPatch) -> None:
    # O legado punha o terminal em UTF-8 ao ser importado (main.py:12-17), antes do argparse: a ajuda e os
    # erros de argumento redirecionados para arquivo saíam em UTF-8. Antes da correção o app novo só fazia
    # isso nos modos --cli/--scan, e "--help" quebrava com UnicodeEncodeError em página de código sem "ã".
    raw_out, raw_err = io.BytesIO(), io.BytesIO()
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(raw_out, encoding="cp437", newline=""))
    monkeypatch.setattr(sys, "stderr", io.TextIOWrapper(raw_err, encoding="cp437", newline=""))
    with pytest.raises(SystemExit) as helped:
        cli.main(["--help"])
    sys.stdout.flush()
    assert helped.value.code == 0
    assert "Automação de Gravação de Planilha Google Sheets" in raw_out.getvalue().decode("utf-8")
    with pytest.raises(SystemExit) as refused:
        cli.main(["--scan"])
    sys.stderr.flush()
    assert refused.value.code == 2 and b"argument --scan: expected one argument" in raw_err.getvalue()
    assert sys.stderr.encoding == "utf-8"


# ---------------------------------------------------------------- cli_callback


@pytest.mark.parametrize(
    ("event_type", "data", "expected"),
    [
        ("LOG", {"msg": "Texto", "level": "success"}, ["[SUCCESS] Texto\n"]),
        ("LOG", {}, ["[INFO] \n"]),
        ("START", {"total_items": 4}, ["[CLI] Iniciando gravação de 4 itens.\n"]),
        ("START_ITEM", {"index": 2, "total": 4, "path": "Y:\\A"}, ["\n[CLI] Item 2/4: Y:\\A\n"]),
        (
            "JOB_PROGRESS",
            {"pct": 37.5, "elapsed": 12, "eta": 20, "speed": 118.26},
            ["\r  Gravação: 37.5% | Decorrido: 12s | Falta: 20s | Vel: 118.3 MB/s"],
        ),
        ("JOB_PROGRESS", {}, ["\r  Gravação: 0% | Decorrido: 0s | Falta: 0s | Vel: 0.0 MB/s"]),
        (
            "ITEM_COMPLETE",
            {"index": 2, "path": "Y:\\A", "status": "Concluido com Alerta"},
            ["\n[CLI] Concluído item 2 com status: Concluido com Alerta\n"],
        ),
        (
            "WAITING_SCHEDULE",
            {"now": "20:00:01"},
            ["\r  [AGENDADOR] Fora da janela operacional (21:00 - 06:00). Aguardando... (20:00:01)"],
        ),
        (
            "FINISHED",
            {"success_count": 3, "error_count": 1, "status": "critical_error"},
            ["\n" + RULE + "\n", " PROCESSAMENTO TERMINADO. Sucessos: 3 | Erros: 1\n", RULE + "\n"],
        ),
        (
            "FINISHED",
            {"success_count": 0, "error_count": 0, "status": "stopped"},
            [
                "\n" + RULE + "\n",
                " PROCESSAMENTO INTERROMPIDO A PEDIDO. Sucessos: 0 | Erros: 0\n",
                RULE + "\n",
            ],
        ),
        ("JOB_SUBMITTED", {"job_id": "11267"}, []),
        ("OUTRO", {"x": 1}, []),
    ],
)
def test_cada_evento_escreve_a_linha_do_legado(event_type: str, data: dict, expected: list[str]) -> None:
    output, written = make_output()
    output(event_type, data)
    assert written == expected


@pytest.mark.parametrize(
    ("event_type", "data", "error"),
    [
        ("START", {}, KeyError),
        ("START_ITEM", {"index": 1}, KeyError),
        ("ITEM_COMPLETE", {"index": 1}, KeyError),
        ("SCANNING", {"files": 1}, KeyError),
        ("SCANNING", {"files": 1, "size": "x"}, TypeError),
        ("JOB_PROGRESS", {"speed": "rápido"}, ValueError),
    ],
)
def test_payload_incompleto_falha_na_chegada_como_no_legado(event_type: str, data: dict, error: type) -> None:
    output, written = make_output()
    with pytest.raises(error):
        output(event_type, data)
    assert written == []


def test_finished_incompleto_escreve_a_primeira_regua_antes_de_falhar_como_no_legado() -> None:
    # main.py:516-517: o print da régua vem antes do f-string que lê as contagens (ver o golden da revisão).
    output, written = make_output()
    with pytest.raises(KeyError):
        output("FINISHED", {"success_count": 1})
    assert written == ["\n" + RULE + "\n"]


def test_scanning_solto_sai_so_com_a_linha_do_evento() -> None:
    output, written = make_output()
    output("SCANNING", {"files": 10, "size": 1024**2})
    assert written == []  # espera o próximo passo para saber se era parcial ou final
    output("SCANNING", {"files": 20, "size": 2 * 1024**2})
    output("ITEM_COMPLETE", {"index": 1, "path": "p", "status": "Erro"})
    assert written[:2] == ["\r  Escaneando: 10 arquivos | 1.00 MB", "\r  Escaneando: 20 arquivos | 2.00 MB"]


def test_leitura_local_parcial_e_final_na_ordem_do_legado() -> None:
    output, written = make_output()
    output.before_log("FLOW-SCAN-START")
    output("SCANNING", {"files": 1, "size": 1024**2})
    output("SCANNING", {"files": 5, "size": 3 * 1024**2})
    output.before_log("OUTRO-CODIGO")  # linha de log no meio da pasta: o pendente sai como parcial
    output("SCANNING", {"files": 9, "size": 5 * 1024**3})
    output.before_log("FLOW-SCAN-OK")
    output("SCANNING", {"files": 1500, "size": 1024**2})  # depois da pasta: evento solto (pasta simulada)
    output.settle()
    assert written == [
        "\r  Arquivos escaneados: 1 | Tamanho parcial: 1.00 MB",
        "\r  Escaneando: 1 arquivos | 1.00 MB",
        "\r  Arquivos escaneados: 5 | Tamanho parcial: 3.00 MB",
        "\r  Escaneando: 5 arquivos | 3.00 MB",
        "\r  [OK] Varredura de arquivos locais: 9 arquivos | Tamanho total: 5.00 GB\n",
        "\r  Escaneando: 9 arquivos | 5120.00 MB",
        "\r  Escaneando: 1500 arquivos | 1.00 MB",
    ]


def test_evento_que_nao_e_scanning_encerra_a_leitura_local() -> None:
    output, written = make_output()
    output.before_log("FLOW-SCAN-START")
    output("SCANNING", {"files": 1, "size": 0})
    output("START_ITEM", {"index": 2, "total": 2, "path": "p"})  # a leitura quebrou sem a linha de fim
    output("SCANNING", {"files": 2, "size": 0})
    output("SCANNING", {"files": 3, "size": 0})
    output.settle()
    assert [text for text in written if "Arquivos escaneados" in text] == [
        "\r  Arquivos escaneados: 1 | Tamanho parcial: 0.00 MB"
    ]


# ---------------------------------------------------------------- linhas de log no terminal


def test_handler_imprime_de_info_para_cima_no_formato_do_ingest(log_tree: logging.Logger) -> None:
    written: list[str] = []
    handler = TerminalLogHandler(Terminal(written.append), Redactor(["senha-sintetica"]))
    handler.attach()
    try:
        log = get_logger("flow")
        log.debug("Detalhe", "x=1", code="FLOW-X")
        log.trace("Mais fino")
        log.info("Informação", "a=senha-sintetica", code="FLOW-START")
        log.success("Deu certo")
        log.warning("Aviso", "url=awsock://operador:outra@203.0.113.9:8000")
        get_logger("p5.transcript").error("lote cru do nsdchat")
        logging.getLogger("paramiko").error("de terceiros")
    finally:
        handler.detach()
    get_logger("flow").error("depois de desligar")
    assert all(INGEST_LINE_RE.match(text.rstrip("\n")) for text in written)
    assert [text.split(" -> ", 1)[1] for text in written] == [
        "[INFO] Informação | [DEV: code=FLOW-START | a=***]\n",
        "[SUCCESS] Deu certo\n",
        "[WARNING] Aviso | [DEV: url=awsock://operador:***@203.0.113.9:8000]\n",
    ]
    assert handler.emit_errors == 0


def test_handler_mostra_o_traceback_recuado_e_fecha_o_progresso(log_tree: logging.Logger) -> None:
    output, written = make_output()
    handler = TerminalLogHandler(output.terminal, Redactor(), output)
    handler.attach()
    try:
        output("SCANNING", {"files": 3, "size": 0})
        try:
            raise RuntimeError("falha sintética")
        except RuntimeError:
            get_logger("app").exception("Erro inesperado", code="CLI-ERROR")
    finally:
        handler.detach()
    assert written[0] == "\r  Escaneando: 3 arquivos | 0.00 MB"
    head, *rest = written[1].rstrip("\n").split("\n")
    assert head.endswith("[ERROR] Erro inesperado | [DEV: code=CLI-ERROR]")
    assert (
        rest[0] == "    Traceback (most recent call last):"
        and rest[-1] == "    RuntimeError: falha sintética"
    )


def test_handler_nunca_levanta_para_quem_registra(log_tree: logging.Logger) -> None:
    class Broken(CliOutput):
        def before_log(self, code: str) -> None:
            raise RuntimeError("saída quebrada")

    handler = TerminalLogHandler(Terminal(lambda text: None), Redactor(), Broken(Terminal(lambda text: None)))
    handler.attach()
    try:
        get_logger("flow").info("segue o fluxo")
    finally:
        handler.detach()
    assert handler.emit_errors == 1


def test_replay_mostra_so_as_linhas_de_log_info_ou_acima() -> None:
    bus = EventBus()
    bus.publish("LOG_LINE", {"line": "linha info", "level": "INFO"}, topic="log")
    bus.publish("LOG_LINE", {"line": "linha debug", "level": "DEBUG"}, topic="log")
    bus.publish("LOG_LINE", {"line": "linha erro", "level": "ERROR", "traceback": "T1\nT2"}, topic="log")
    bus.publish("LOG_LINE", {"line": "nível estranho", "level": "???"}, topic="log")
    bus.publish("START", {"line": "não é log", "level": "ERROR"})
    events, _cursor, _reset = bus.since(None)
    written: list[str] = []
    assert cli_output.replay_log_lines(Terminal(written.append), events) == 2
    assert written == ["linha info\n", "linha erro\n", "    T1\n", "    T2\n"]


# ---------------------------------------------------------------- tabela do --scan


def test_corte_do_caminho_na_fronteira_dos_45_caracteres() -> None:
    assert cli_output.short_path("A" * 45) == "A" * 45
    assert cli_output.short_path("B" + "A" * 45) == "..." + "A" * 42
    assert len(cli_output.short_path("C" * 300)) == 45
    assert cli_output.short_path("") == ""


def test_tabela_tem_as_colunas_e_larguras_do_legado() -> None:
    written: list[str] = []
    row = {"local_path": "Y:\\A\\260105_X", "p5_status_str": "Logado", "sheet_status": "Concluido"}
    results = [dict(row, size_gb=1.5, selected=True), dict(row, size_gb=0, selected=False)]
    marked = cli_output.write_scan_table(Terminal(written.append), results)
    assert marked == [results[0]]
    assert written[0] == "\nTotal de pastas analisadas: 2\n\n"
    assert (
        written[1]
        == "Pasta" + " " * 40 + " | Status P5" + " " * 16 + " | Planilha" + " " * 12 + " | Tamanho   \n"
    )
    assert written[2] == "-" * 110 + "\n"
    assert (
        written[3]
        == "Y:\\A\\260105_X" + " " * 32 + " | Logado" + " " * 19 + " | Concluido" + " " * 11 + " | 1.5 GB\n"
    )
    assert written[4].endswith(" | 0 GB\n")


def test_tabela_para_no_registro_incompleto_como_no_legado() -> None:
    written: list[str] = []
    good = {"local_path": "a", "p5_status_str": "x", "sheet_status": "y", "size_gb": 1, "selected": False}
    with pytest.raises(KeyError):
        cli_output.write_scan_table(Terminal(written.append), [good, {"local_path": "b"}, good])
    assert len(written) == 4  # total, cabeçalho, régua e a primeira linha
    with pytest.raises(TypeError):
        cli_output.scan_row(dict(good, p5_status_str=None))


def test_textos_fixos_de_cabecalho_e_inclusao() -> None:
    assert cli_output.cli_banner("X") == [RULE, " X", RULE]
    assert cli_output.scan_banner("Y:\\A") == [RULE, " VARREDURA E COMPARAÇÃO P5 / PLANILHA: Y:\\A", RULE]
    assert cli_output.auto_add_start_text(3) == "\nInserindo 3 itens na planilha como 'AutoLogagem'..."
    assert cli_output.auto_add_result_text("ok") == "Resultado: ok"

"""Linha de comando: escolhe o modo (janela, servidor, CLI, varredura) e conduz a execução."""

from __future__ import annotations

import argparse
import contextlib
import os
import sys
from typing import Any

from storio_archiver import __version__
from storio_archiver.app import cli_modes, interface, selftest
from storio_archiver.app.bootstrap import build_runtime, shutdown_runtime
from storio_archiver.app.interface import APP_TITLE, EXIT_BUSY, EXIT_ERROR, EXIT_OK

__all__ = ["APP_TITLE", "EXIT_BUSY", "EXIT_ERROR", "EXIT_OK", "build_runtime", "main", "run_interface"]

EXIT_INTERRUPTED = cli_modes.EXIT_INTERRUPTED
TERMINAL_ENCODING = "utf-8"


def emit(text: str) -> None:
    """Escreve uma linha no terminal, se houver terminal (o executável de janela não tem)."""
    if sys.stdout is not None:
        print(text, flush=True)


def write_out(text: str) -> None:
    """Escreve o texto no terminal como veio (sem quebra de linha); sem terminal, não faz nada."""
    stream = sys.stdout
    if stream is None:
        return
    try:
        try:
            stream.write(text)
        except UnicodeEncodeError:
            encoding = getattr(stream, "encoding", None) or TERMINAL_ENCODING
            stream.write(text.encode(encoding, "replace").decode(encoding, "replace"))
        stream.flush()
    except BlockingIOError:
        raise  # terminal ocupado (saída sem bloqueio e cheia): é passageiro, o terminal continua valendo
    except OSError:
        retire_terminal(stream)
        raise


def retire_terminal(stream: Any) -> None:
    """O terminal morreu (pipe fechado, disco cheio): aponta a saída para o vazio e segue sem ela."""
    # Sem isto o Python falha ao descarregar a saída no fim do processo e troca o código de saída por 120,
    # mesmo com o fluxo concluído. O que não coube no terminal está no ingest.log.
    try:
        devnull = os.open(os.devnull, os.O_WRONLY)
        try:
            os.dup2(devnull, stream.fileno())
        finally:
            os.close(devnull)
    except (OSError, ValueError, AttributeError):
        return


def prepare_terminal() -> None:
    """No Windows, põe o terminal em UTF-8 antes do modo de terminal, como o legado (main.py:12-17)."""
    if sys.platform != "win32":
        return
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding=TERMINAL_ENCODING)  # type: ignore[union-attr]
        except Exception:
            continue


def build_parser() -> argparse.ArgumentParser:
    """Monta os argumentos: os do legado (mesmos nomes e apelidos) e os novos."""
    parser = argparse.ArgumentParser(
        prog="storio-archiver",
        description="Automação de Gravação de Planilha Google Sheets para LTO via Archiware P5.",
    )
    add_legacy_arguments(parser)
    parser.add_argument(
        "--server", action="store_true", help="Roda sem janela, para acompanhar pelo navegador."
    )
    parser.add_argument("--port", type=int, default=None, help="Porta do servidor local (padrão: web_port).")
    parser.add_argument("--data-dir", type=str, default=None, help="Pasta de dados (config.ini e logs).")
    parser.add_argument("--no-browser", action="store_true", help="Não abre o navegador sozinho.")
    parser.add_argument("--selftest", action="store_true", help="Confere se o app sobe e responde, e sai.")
    parser.add_argument("--version", action="store_true", help="Mostra a versão e sai.")
    return parser


def add_legacy_arguments(parser: argparse.ArgumentParser) -> None:
    """Acrescenta os argumentos do app legado, idênticos aos de legado/Bufalos/src/main.py:411-418."""
    parser.add_argument("--cli", action="store_true", help="Executa em modo linha de comando (CLI) puro.")
    parser.add_argument(
        "--live", action="store_true", help="Executa o processo de gravação real (apenas para modo CLI)."
    )
    parser.add_argument(
        "--dryrun",
        action="store_true",
        default=None,
        help="Executa em modo simulação (apenas para modo CLI).",
    )
    parser.add_argument(
        "-sheet",
        "--sheet",
        "--dryrun-sheet",
        action="store_true",
        dest="dryrun_sheet",
        help="Executa um dry run que lê e escreve na planilha real (simulando a gravação LTO).",
    )
    parser.add_argument(
        "--ignore-schedule",
        action="store_true",
        help="Ignora o agendador de horário, forçando a execução imediata na CLI.",
    )
    parser.add_argument(
        "--scan",
        type=str,
        help="Executa a varredura e comparação de uma pasta base ou caminho com o P5 e a planilha.",
    )
    parser.add_argument(
        "--auto-add",
        action="store_true",
        help="Quando usado com --scan, insere automaticamente na planilha com status AutoLogagem "
        "os itens não logados.",
    )


def main(argv: list[str] | None = None) -> int:
    """Ponto de entrada: lê os argumentos e despacha para o modo certo."""
    raw = list(sys.argv[1:] if argv is None else argv)
    prepare_terminal()  # antes de ler os argumentos, como o legado: a ajuda e os erros também saem em UTF-8
    args = build_parser().parse_args(raw)
    if args.version:
        emit(f"{APP_TITLE} {__version__}")
        return EXIT_OK
    if args.selftest:
        return selftest.run(emit)
    if args.scan or args.cli:
        return run_terminal(args, raw)
    return run_interface(args, raw)


def run_terminal(args: argparse.Namespace, raw: list[str]) -> int:
    """Roda --scan ou --cli no terminal: sem servidor, sem trava de instância e sem início automático."""
    try:
        runtime = build_runtime("cli", args.data_dir, console=False, argv=raw)
    except OSError as exc:
        # Pasta de dados que não pode ser preparada: uma linha de aviso e código 1, no lugar do traceback.
        with contextlib.suppress(OSError, ValueError):  # sem terminal utilizável, fica só o código de saída
            write_out(
                f"Não foi possível preparar a pasta de dados do {APP_TITLE}: {type(exc).__name__}: {exc}\n"
            )
        return EXIT_ERROR
    try:
        return cli_modes.run_terminal_mode(args, runtime, write_out)
    finally:
        shutdown_runtime(runtime)


def run_interface(args: argparse.Namespace, raw: list[str]) -> int:
    """Abre a interface (janela ou servidor); o trabalho todo está em app/interface.py."""
    return interface.run_interface(args, raw, emit)


def main_window() -> int:
    """Ponto de entrada do executável de janela (sem terminal)."""
    return main()

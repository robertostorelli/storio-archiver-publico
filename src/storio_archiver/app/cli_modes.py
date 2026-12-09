"""Modos de linha de comando --cli e --scan: a mesma precedência e os mesmos passos de main.py:422-520.

Nenhum dos dois sobe servidor, pega a trava de instância ou inicia algo sozinho (como no legado). O
terminal mostra as linhas do cli_callback e cada linha de log INFO ou acima, na ordem em que acontecem.
"""

from __future__ import annotations

import argparse
import signal
import threading
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

from storio_archiver.app import cli_output
from storio_archiver.app.bootstrap import Runtime
from storio_archiver.app.cli_output import CliOutput, Terminal, TerminalLogHandler
from storio_archiver.app.factories import AppFactories, build_factories
from storio_archiver.archive import events
from storio_archiver.archive.deps import FlowDeps
from storio_archiver.archive.flow import run_backup_flow
from storio_archiver.core.events import TOPIC_LOG
from storio_archiver.core.stop import StopToken
from storio_archiver.logs.api import get_logger
from storio_archiver.logs.context import log_context
from storio_archiver.logs.timing import timed

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_INTERRUPTED = 130  # convenção do terminal para "encerrado por Ctrl+C" (128 + SIGINT)
LOG_AREA = "app"
RUN_ID_LENGTH = 8
HEADER_FLUSH_SECONDS = 2.0
# Os argumentos do legado, na ordem em que main.py os declara (é a ordem do "args=Namespace(...)" do log).
LEGACY_ARGS = ("cli", "live", "dryrun", "dryrun_sheet", "ignore_schedule", "scan", "auto_add")
# A tela do legado contava como sucesso só estes dois status finais (gui.py:1028).
SUCCESS_STATUSES: tuple[str, ...] = ("Concluido", "Concluido com Alerta")
STOP_REASON = "Ctrl+C no terminal"
STOP_NOTICE = (
    "\n[CLI] Parada pedida (Ctrl+C). O fluxo encerra no próximo ponto seguro, sem interromper a gravação "
    "em andamento. Pressione Ctrl+C de novo para encerrar agora."
)

Write = Callable[[str], None]


def resolve_cli_mode(args: argparse.Namespace) -> tuple[bool, bool]:
    """Devolve (dry_run, sheet_write) do modo --cli: --dryrun-sheet > --live > simulação (main.py:475-483)."""
    dry_run = True
    sheet_write = False
    if args.dryrun_sheet:
        dry_run = True
        sheet_write = True
    elif args.live:
        dry_run = False
        sheet_write = True
    return dry_run, sheet_write


def cli_mode_name(args: argparse.Namespace, dry_run: bool) -> str:
    """Devolve o nome do modo que aparece no cabeçalho do --cli (main.py:485)."""
    if args.dryrun_sheet:
        return "DRYRUN-SHEET"
    return "SIMULAÇÃO/DRYRUN" if dry_run else "PRODUÇÃO/LIVE"


def cli_header_text(args: argparse.Namespace, dry_run: bool) -> str:
    """Devolve o texto do cabeçalho do --cli, igual ao do legado (main.py:485)."""
    return f"INICIANDO FLUXO DE GRAVAÇÃO (Modo CLI: {cli_mode_name(args, dry_run)})"


def legacy_namespace(args: argparse.Namespace) -> argparse.Namespace:
    """Devolve só os argumentos do legado, na ordem dele, para o detalhe "args=..." do log ficar igual."""
    return argparse.Namespace(**{name: getattr(args, name) for name in LEGACY_ARGS})


def scan_dry_runs(args: argparse.Namespace) -> tuple[bool, bool]:
    """Devolve (dry_run do cliente P5, dry_run da varredura) do --scan, como o legado (main.py:450-451)."""
    # Esquisitice preservada: sem --dryrun o cliente P5 nasce em simulação (True) e a varredura não (False);
    # com --dryrun os dois ficam True. O cliente P5 do --scan nunca conversa de verdade com o P5.
    writer_dry_run = args.dryrun if args.dryrun is not None else True
    scanner_dry_run = args.dryrun if args.dryrun is not None else False
    return writer_dry_run, scanner_dry_run


class FlowTally:
    """Repassa cada evento do fluxo e guarda o que a CLI precisa no fim: contagens e o status final."""

    def __init__(self, callback: events.EventCallback) -> None:
        """Começa zerado, repassando os eventos para `callback` (a saída do terminal)."""
        self.callback = callback
        self.success_count = 0
        self.error_count = 0
        self.finished: str | None = None

    def __call__(self, event_type: str, data: dict[str, Any]) -> None:
        """Conta o item concluído com a regra da tela do legado (gui.py:1028) e repassa o evento."""
        if event_type == events.ITEM_COMPLETE and isinstance(data, dict):
            if data.get("status", "") in SUCCESS_STATUSES:
                self.success_count += 1
            else:
                self.error_count += 1
        elif event_type == events.FINISHED and isinstance(data, dict):
            self.finished = str(data.get("status", ""))
        self.callback(event_type, data)


def start_daemon(action: Callable[[], None]) -> None:
    """Roda a ação em uma thread curta, fora do tratador de sinal (que não pode esperar travas)."""
    threading.Thread(target=action, name="cli-parada", daemon=True).start()


class InterruptStop:
    """Ctrl+C no --cli: o primeiro pede a parada no próximo ponto seguro; o segundo encerra na hora."""

    def __init__(
        self, stop: StopToken, terminal: Terminal, spawn: Callable[[Callable[[], None]], None] = start_daemon
    ) -> None:
        """Guarda o sinal de parada do fluxo, o terminal e como rodar o pedido fora do tratador."""
        self.stop = stop
        self.terminal = terminal
        self.spawn = spawn
        self.count = 0

    def __call__(self, signum: int, frame: object) -> None:
        """Recebe o sinal: no primeiro, agenda o pedido de parada; do segundo em diante, interrompe já."""
        self.count += 1
        if self.count > 1:
            raise KeyboardInterrupt
        self.spawn(self.request_stop)

    def request_stop(self) -> None:
        """Pede a parada cooperativa do fluxo, avisa no terminal e registra no log."""
        self.stop.request(STOP_REASON)
        self.terminal.line(STOP_NOTICE)
        get_logger(LOG_AREA).warning(
            "Parada pedida pelo terminal (Ctrl+C).", f"motivo='{STOP_REASON}'", code="CLI-STOP-REQUESTED"
        )


def install_interrupt(handler: InterruptStop) -> tuple[bool, Any]:
    """Instala o tratador de Ctrl+C e devolve (instalado, anterior); há dois casos em que não instala."""
    if signal.getsignal(signal.SIGINT) is signal.SIG_IGN:
        # Quem iniciou o processo mandou ignorar o Ctrl+C (ex.: "comando &" dentro de um script): continua
        # ignorado, como no legado. Instalar aqui faria o Ctrl+C dado a outro programa parar o fluxo.
        reason = "o SIGINT chegou ignorado (SIG_IGN) e continua ignorado"
    else:
        try:
            return True, signal.signal(signal.SIGINT, handler)
        except ValueError:
            reason = "signal.signal só funciona na thread principal"
    log = get_logger(LOG_AREA)
    log.debug("Tratador de Ctrl+C não instalado.", f"motivo={reason}", code="CLI-SIGNAL-SKIP")
    return False, None


@contextmanager
def interrupt_guard(handler: InterruptStop) -> Iterator[None]:
    """Liga o tratador de Ctrl+C durante o bloco e devolve o anterior no fim (só na thread principal)."""
    installed, previous = install_interrupt(handler)
    try:
        yield
    finally:
        if installed:  # tratador anterior que não veio do Python (None) não pode ser reposto: vale o padrão
            signal.signal(signal.SIGINT, previous if previous is not None else signal.default_int_handler)


def run_terminal_mode(args: argparse.Namespace, runtime: Runtime, write: Write) -> int:
    """Roda --scan (que tem prioridade, como no legado) ou --cli e devolve o código de saída."""
    log = get_logger(LOG_AREA)
    terminal = Terminal(write, runtime.redactor.redact)
    output = CliOutput(terminal)
    replay_session_header(runtime, terminal)
    handler = TerminalLogHandler(terminal, runtime.redactor, output)
    handler.attach()
    mode = "scan" if args.scan else "cli"
    log.debug("Modo de terminal escolhido.", f"modo={mode}, args={legacy_namespace(args)}", code="CLI-MODE")
    try:
        if args.scan:
            return run_scan_mode(args, runtime, terminal)
        return run_cli_mode(args, runtime, terminal, output)
    except KeyboardInterrupt:
        output.settle()
        terminal.line("\n[CLI] Encerrado por Ctrl+C.")
        log.warning("Linha de comando encerrada por Ctrl+C.", f"modo={mode}", code="CLI-INTERRUPTED")
        return EXIT_INTERRUPTED
    except Exception as exc:
        output.settle()
        msg = f"Erro inesperado na linha de comando: {exc}"
        log.exception(msg, f"modo={mode}, exception={type(exc).__name__}: {exc}", code="CLI-ERROR")
        return EXIT_ERROR
    finally:
        output.settle()
        handler.detach()
        log.debug("Modo de terminal encerrado.", f"modo={mode}", code="CLI-END")


def replay_session_header(runtime: Runtime, terminal: Terminal) -> int:
    """Mostra no terminal as linhas INFO ou acima registradas antes de o terminal estar ligado ao log."""
    runtime.logging.flush(HEADER_FLUSH_SECONDS)
    past, _cursor, _reset = runtime.bus.since(None, topics=(TOPIC_LOG,))
    return cli_output.replay_log_lines(terminal, past)


def run_cli_mode(
    args: argparse.Namespace,
    runtime: Runtime,
    terminal: Terminal,
    output: CliOutput,
    made: AppFactories | None = None,
) -> int:
    """Roda o fluxo de gravação no terminal (main.py:474-520) e devolve o código de saída."""
    log = get_logger(LOG_AREA)
    dry_run, sheet_write = resolve_cli_mode(args)
    dev = (
        f"dry_run={dry_run}, sheet_write={sheet_write}, ignore_schedule={args.ignore_schedule}, "
        f"dryrun_sheet={args.dryrun_sheet}, live={args.live}, dryrun={args.dryrun} (sem efeito no --cli)"
    )
    log.debug("Modo do fluxo decidido: --dryrun-sheet > --live > simulação.", dev, code="CLI-FLOW-MODE")
    header_text = cli_header_text(args, dry_run)
    log.info(header_text, f"args={legacy_namespace(args)}", code="CLI-FLOW-START", legacy=True)
    cli_output.write_lines(terminal, cli_output.cli_banner(header_text))
    deps = (made if made is not None else build_factories(runtime)).flow_deps()
    deps.stop.clear()  # um pedido de parada antigo encerraria o fluxo no primeiro ponto seguro
    tally = FlowTally(output)
    with interrupt_guard(InterruptStop(deps.stop, terminal)):
        with timed(log, "Fluxo de gravação pela linha de comando", code="CLI-FLOW", dry_run=dry_run):
            completed = run_flow_guarded(dry_run, sheet_write, args.ignore_schedule, tally, deps)
    code = flow_exit_code(completed, tally)
    dev = f"status={tally.finished}, concluiu={completed}, codigo_de_saida={code}"
    log.debug("Fluxo da linha de comando terminou.", dev, code="CLI-FLOW-END", exit_code=code)
    return code


def run_flow_guarded(
    dry_run: bool, sheet_write: bool, ignore_schedule: bool, tally: FlowTally, deps: FlowDeps
) -> bool:
    """Chama run_backup_flow; exceção vira log de erro e FINISHED "critical_error" (como gui.py:950-952)."""
    try:
        run_backup_flow(
            dry_run=dry_run,
            event_callback=tally,
            sheet_write=sheet_write,
            ignore_schedule=ignore_schedule,
            deps=deps,
        )
        return True
    except Exception as e:
        msg = f"Erro inesperado no fluxo principal da CLI: {e}"
        get_logger(LOG_AREA).exception(msg, f"exception={str(e)}", code="CLI-FLOW-CRASH")
        if tally.finished is None:  # com FINISHED já emitido, não sai um segundo bloco final
            payload = events.finished_payload(
                tally.success_count, tally.error_count + 1, events.STATUS_CRITICAL_ERROR
            )
            tally(events.FINISHED, payload)
        return False


def flow_exit_code(completed: bool, tally: FlowTally) -> int:
    """Devolve o código de saída do --cli: 0 como no legado; 1 se o fluxo quebrou; 130 se foi parado."""
    if not completed:
        return EXIT_ERROR
    if tally.finished == events.STATUS_STOPPED:
        return EXIT_INTERRUPTED
    return EXIT_OK  # o legado saía com 0 inclusive em critical_error (mantido; ver pendências)


def run_scan_mode(
    args: argparse.Namespace, runtime: Runtime, terminal: Terminal, made: AppFactories | None = None
) -> int:
    """Roda a varredura no terminal (main.py:422-472): tabela e, com --auto-add, inclusão na planilha."""
    log = get_logger(LOG_AREA)
    made = made if made is not None else build_factories(runtime)
    cli_output.write_lines(terminal, cli_output.scan_banner(args.scan))
    writer_dry_run, scanner_dry_run = scan_dry_runs(args)
    dev = (
        f"writer_dry_run={writer_dry_run}, scanner_dry_run={scanner_dry_run}, dryrun={args.dryrun}, "
        f"auto_add={args.auto_add}"
    )
    log.debug("Modo da varredura decidido (cliente P5 sempre em simulação).", dev, code="CLI-SCAN-MODE")
    # A varredura não abre contexto de log: quem chama abre, com o run_id desta execução.
    with log_context(run_id=uuid.uuid4().hex[:RUN_ID_LENGTH]):
        with timed(log, "Varredura pela linha de comando", code="CLI-SCAN", auto_add=bool(args.auto_add)):
            scan_and_report(args, runtime, terminal, made, writer_dry_run, scanner_dry_run)
    return EXIT_OK


def scan_and_report(
    args: argparse.Namespace,
    runtime: Runtime,
    terminal: Terminal,
    made: AppFactories,
    writer_dry_run: bool,
    scanner_dry_run: bool,
) -> None:
    """Lê a planilha, varre com o cliente P5 (sempre fechado no fim), mostra a tabela e inclui se pedido."""
    log = get_logger(LOG_AREA)
    settings = runtime.store.current()
    reader = made.reader_factory(settings)
    df_sheet = reader.read_data()
    writer = made.writer_factory(settings.p5_config(), writer_dry_run)
    scanner = made.scanner(writer, scanner_dry_run)
    try:
        results = scanner.scan_and_compare(args.scan, df_sheet=df_sheet)
    finally:
        writer.close()
    items_to_add = cli_output.write_scan_table(terminal, results)
    dev = f"pastas={len(results)}, marcadas={len(items_to_add)}, auto_add={args.auto_add}"
    log.debug("Tabela da varredura mostrada no terminal.", dev, code="CLI-SCAN-TABLE", rows=len(results))
    if args.auto_add and items_to_add:
        terminal.line(cli_output.auto_add_start_text(len(items_to_add)))
        succ, added, msg = reader.append_autologagem_rows(items_to_add)
        terminal.line(cli_output.auto_add_result_text(msg))
        dev = f"sucesso={succ}, incluidas={added}, pedidas={len(items_to_add)}"
        log.debug("Inclusão automática na planilha chamada.", dev, code="CLI-SCAN-AUTO-ADD", added=added)

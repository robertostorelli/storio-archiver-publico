"""Saída do terminal dos modos --cli e --scan: as linhas do cli_callback do legado e a tabela da varredura.

Espelha legado/Bufalos/src/main.py:422-518. Nada aqui toca o terminal direto: quem escreve é a função
`write` recebida de app/cli.py (único módulo que pode usar sys.stdout). `CliOutput` é o cli_callback, mais
as duas linhas da leitura local que o legado escrevia de dentro de get_local_folder_info;
`TerminalLogHandler` imprime cada linha de log INFO ou acima, como o logger do legado fazia sem callback.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from storio_archiver.archive import events
from storio_archiver.core.events import TOPIC_LOG, Event
from storio_archiver.logs.api import ROOT_LOGGER, TRANSCRIPT_LOGGER
from storio_archiver.logs.formatters import CONTINUATION_PREFIX, IngestFormatter
from storio_archiver.logs.handlers import RedactingFilter, RedactorLike
from storio_archiver.logs.levels import level_from_name
from storio_archiver.logs.queueing import NameFilter

RULE = "=" * 80
TABLE_RULE = "-" * 110
MEBIBYTE = 1024**2
GIBIBYTE = 1024**3
PATH_WIDTH = 45
PATH_TAIL = 42
CODE_SCAN_START = "FLOW-SCAN-START"  # "Escaneando pasta e calculando tamanho local": começou a leitura
CODE_SCAN_OK = "FLOW-SCAN-OK"  # "Varredura local concluída": a leitura da pasta local terminou
TERMINAL_LEVEL = logging.INFO

Write = Callable[[str], None]
Redact = Callable[[str], str]


class Terminal:
    """Terminal do modo de linha de comando: escreve o texto já sem segredos, uma thread por vez."""

    def __init__(self, write: Write, redact: Redact | None = None) -> None:
        """Guarda quem escreve de fato (app/cli.py) e o mascarador de segredos do runtime."""
        self._write = write
        self._redact = redact
        self._lock = threading.RLock()
        self.failures = 0

    def write(self, text: str) -> None:
        """Escreve o texto como veio (sem quebra de linha); falha do terminal nunca derruba o fluxo."""
        try:
            safe = self._redact(text) if self._redact is not None else text
            with self._lock:
                self._write(safe)
        except Exception:
            self.failures += 1

    def line(self, text: str = "") -> None:
        """Escreve o texto e a quebra de linha (o print do legado)."""
        self.write(text + "\n")


def scanning_text(files: Any, size: Any) -> str:
    """Devolve a linha do evento SCANNING (main.py:501)."""
    return f"\r  Escaneando: {files} arquivos | {size / MEBIBYTE:.2f} MB"


def local_partial_text(files: Any, size: Any) -> str:
    """Devolve a linha de progresso que get_local_folder_info escrevia a cada segundo (main.py:64)."""
    return f"\r  Arquivos escaneados: {files} | Tamanho parcial: {size / MEBIBYTE:.2f} MB"


def local_done_text(files: Any, size: Any) -> str:
    """Devolve a linha final que get_local_folder_info escrevia ao terminar a pasta (main.py:70)."""
    total = f"{size / GIBIBYTE:.2f} GB"
    return f"\r  [OK] Varredura de arquivos locais: {files} arquivos | Tamanho total: {total}\n"


def progress_text(data: dict[str, Any]) -> str:
    """Devolve a linha do evento JOB_PROGRESS (main.py:504-508)."""
    pct = data.get("pct", 0)
    elapsed = data.get("elapsed", 0)
    eta = data.get("eta", 0)
    speed = data.get("speed", 0.0)
    return f"\r  Gravação: {pct}% | Decorrido: {elapsed}s | Falta: {eta}s | Vel: {speed:.1f} MB/s"


def waiting_text(data: dict[str, Any]) -> str:
    """Devolve a linha do evento WAITING_SCHEDULE, com a janela padrão fixa do legado (main.py:513)."""
    start, end, now = data.get("start", "21:00"), data.get("end", "06:00"), data.get("now", "")
    return f"\r  [AGENDADOR] Fora da janela operacional ({start} - {end}). Aguardando... ({now})"


def finished_title(data: dict[str, Any]) -> str:
    """Devolve o título do evento FINISHED; a parada pedida ("stopped") tem título próprio (novo)."""
    counts = f"Sucessos: {data['success_count']} | Erros: {data['error_count']}"
    if data.get("status") == events.STATUS_STOPPED:
        return f" PROCESSAMENTO INTERROMPIDO A PEDIDO. {counts}"
    return f" PROCESSAMENTO TERMINADO. {counts}"


@dataclass(frozen=True)
class PendingScan:
    """Um evento SCANNING à espera do próximo passo, com os três textos já montados na chegada."""

    scanning: str
    partial: str
    done: str

    @classmethod
    def of(cls, data: dict[str, Any]) -> PendingScan:
        """Monta os textos a partir do payload {files, size} (payload incompleto falha aqui, na chegada)."""
        files, size = data["files"], data["size"]
        return cls(scanning_text(files, size), local_partial_text(files, size), local_done_text(files, size))


class CliOutput:
    """O cli_callback do legado (main.py:491-518): escreve no terminal uma linha por evento do fluxo."""

    def __init__(self, terminal: Terminal) -> None:
        """Liga a saída ao terminal; nenhum progresso de leitura local está pendente."""
        self.terminal = terminal
        self._pending: PendingScan | None = None
        self._walking = False  # True entre o início e o fim da leitura de uma pasta local
        self._handlers: dict[str, Callable[[dict[str, Any]], None]] = {
            events.LOG: self._log,
            events.START: self._start,
            events.START_ITEM: self._start_item,
            events.JOB_PROGRESS: self._job_progress,
            events.ITEM_COMPLETE: self._item_complete,
            events.WAITING_SCHEDULE: self._waiting,
            events.FINISHED: self._finished,
        }

    def __call__(self, event_type: str, data: dict[str, Any]) -> None:
        """Trata um evento do fluxo; os que o legado ignorava (JOB_SUBMITTED) continuam sem linha."""
        if event_type == events.SCANNING:
            # O legado escrevia a linha parcial (ou a final) ANTES da linha do evento, e só dá para saber
            # se um SCANNING é parcial ou final pelo que vem depois dele: cada um espera o próximo passo.
            fresh = PendingScan.of(data)
            self.settle()
            self._pending = fresh
            return
        self.settle()
        self._walking = False
        handler = self._handlers.get(event_type)
        if handler is not None:
            handler(data)

    def before_log(self, code: str) -> None:
        """Avisa que uma linha de log vai sair; as da leitura local abrem e fecham o progresso da pasta."""
        self.settle(done=code == CODE_SCAN_OK)
        if code in (CODE_SCAN_START, CODE_SCAN_OK):
            self._walking = code == CODE_SCAN_START

    def settle(self, done: bool = False) -> None:
        """Escreve o SCANNING guardado: com "[OK]" se a pasta terminou; com a parcial se está em leitura."""
        pending, self._pending = self._pending, None
        if pending is None:
            return
        if done:
            self.terminal.write(pending.done)
        elif self._walking:
            self.terminal.write(pending.partial)
        self.terminal.write(pending.scanning)

    def _log(self, data: dict[str, Any]) -> None:
        """Escreve "[NÍVEL] mensagem" do evento LOG (main.py:492-495)."""
        level = data.get("level", "info").upper()
        msg = data.get("msg", "")
        self.terminal.line(f"[{level}] {msg}")

    def _start(self, data: dict[str, Any]) -> None:
        """Escreve o início do lote (main.py:497)."""
        self.terminal.line(f"[CLI] Iniciando gravação de {data['total_items']} itens.")

    def _start_item(self, data: dict[str, Any]) -> None:
        """Escreve o início de um item (main.py:499)."""
        self.terminal.line(f"\n[CLI] Item {data['index']}/{data['total']}: {data['path']}")

    def _job_progress(self, data: dict[str, Any]) -> None:
        """Reescreve a linha de progresso da gravação (main.py:503-509)."""
        self.terminal.write(progress_text(data))

    def _item_complete(self, data: dict[str, Any]) -> None:
        """Escreve o fim de um item com o status (main.py:511)."""
        self.terminal.line(f"\n[CLI] Concluído item {data['index']} com status: {data['status']}")

    def _waiting(self, data: dict[str, Any]) -> None:
        """Reescreve a linha de espera do agendador (main.py:512-514)."""
        self.terminal.write(waiting_text(data))

    def _finished(self, data: dict[str, Any]) -> None:
        """Escreve o bloco final com as contagens (main.py:515-518)."""
        # Ordem do legado: a primeira régua sai antes de o título ser montado (payload incompleto falha aí).
        self.terminal.line("\n" + RULE)
        self.terminal.line(finished_title(data))
        self.terminal.line(RULE)


class TerminalLogHandler(logging.Handler):
    """Imprime no terminal cada linha de log INFO ou acima, no formato do ingest.log (como o legado)."""

    def __init__(self, terminal: Terminal, redactor: RedactorLike, output: CliOutput | None = None) -> None:
        """Liga o destino ao terminal; só passam os registros do app (sem a transcrição do P5)."""
        super().__init__(level=TERMINAL_LEVEL)
        self.terminal = terminal
        self.output = output
        self.emit_errors = 0
        self.setFormatter(IngestFormatter())
        self.addFilter(NameFilter(include=(ROOT_LOGGER,), exclude=(TRANSCRIPT_LOGGER,)))
        self.addFilter(RedactingFilter(redactor))

    def emit(self, record: logging.LogRecord) -> None:
        """Escreve a linha na mesma thread de quem registrou, para a ordem ser a do legado."""
        try:
            if self.output is not None:
                self.output.before_log(str(getattr(record, "code", "") or ""))
            self.terminal.line(self.format(record))
        except Exception:
            self.handleError(record)

    def handleError(self, record: logging.LogRecord) -> None:
        """Conta a falha em silêncio (o padrão do logging escreveria no terminal por conta própria)."""
        self.emit_errors += 1

    def attach(self) -> None:
        """Liga o destino do terminal à árvore de log do app."""
        logging.getLogger(ROOT_LOGGER).addHandler(self)

    def detach(self) -> None:
        """Desliga o destino do terminal da árvore de log do app."""
        logging.getLogger(ROOT_LOGGER).removeHandler(self)


def replay_log_lines(terminal: Terminal, log_events: Iterable[Event]) -> int:
    """Escreve as linhas de log INFO ou acima já publicadas (o cabeçalho da sessão); devolve quantas."""
    written = 0
    for event in log_events:
        if event.topic != TOPIC_LOG or not _terminal_level(event.data.get("level", "")):
            continue
        terminal.line(str(event.data.get("line", "")))
        for extra in str(event.data.get("traceback", "") or "").splitlines():
            terminal.line(CONTINUATION_PREFIX + extra)
        written += 1
    return written


def _terminal_level(name: object) -> bool:
    """Diz se o nível (pelo nome) vai para o terminal; nome desconhecido não vai."""
    try:
        return level_from_name(str(name)) >= TERMINAL_LEVEL
    except ValueError:
        return False


def cli_banner(header_text: str) -> list[str]:
    """Devolve as três linhas do cabeçalho do modo --cli (main.py:487-489)."""
    return [RULE, f" {header_text}", RULE]


def scan_banner(scan_text: str) -> list[str]:
    """Devolve as três linhas do cabeçalho do modo --scan (main.py:424-426)."""
    return [RULE, f" VARREDURA E COMPARAÇÃO P5 / PLANILHA: {scan_text}", RULE]


def short_path(local_path: str) -> str:
    """Corta o caminho que passa de 45 caracteres: "..." mais os últimos 42 (main.py:463)."""
    return local_path if len(local_path) <= PATH_WIDTH else "..." + local_path[-PATH_TAIL:]


def scan_table_head(total: int) -> list[str]:
    """Devolve o total e o cabeçalho da tabela do --scan (main.py:458-460)."""
    return [
        f"\nTotal de pastas analisadas: {total}\n",
        f"{'Pasta':<45} | {'Status P5':<25} | {'Planilha':<20} | {'Tamanho':<10}",
        TABLE_RULE,
    ]


def scan_row(record: dict[str, Any]) -> str:
    """Devolve a linha de uma pasta na tabela do --scan (main.py:463-464)."""
    short_p = short_path(record["local_path"])
    return (
        f"{short_p:<45} | {record['p5_status_str']:<25} | {record['sheet_status']:<20} | "
        f"{record['size_gb']} GB"
    )


def write_lines(terminal: Terminal, lines: Iterable[str]) -> None:
    """Escreve cada linha no terminal, na ordem."""
    for text in lines:
        terminal.line(text)


def write_scan_table(terminal: Terminal, results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Escreve a tabela do --scan e devolve as pastas marcadas ("selected"), na ordem (main.py:458-466)."""
    write_lines(terminal, scan_table_head(len(results)))
    items_to_add: list[dict[str, Any]] = []
    for record in results:
        terminal.line(scan_row(record))
        if record["selected"]:
            items_to_add.append(record)
    return items_to_add


def auto_add_start_text(count: int) -> str:
    """Devolve o aviso de inclusão automática na planilha (main.py:469)."""
    return f"\nInserindo {count} itens na planilha como 'AutoLogagem'..."


def auto_add_result_text(msg: object) -> str:
    """Devolve a linha com o resultado da inclusão automática (main.py:471)."""
    return f"Resultado: {msg}"

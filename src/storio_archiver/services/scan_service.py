"""Varredura, seleção, ordenação, exportação e inclusão na planilha, com o estado único no servidor.

Porta da aba de varredura do legado (gui.py:679-874 e 1078-1135): uma operação por vez (teste-e-marca em
`busy`); devolve códigos de texto, não conhece HTTP; publicação e log saem fora da trava do estado.
"""

from __future__ import annotations

import functools
import threading
import uuid
from collections.abc import Callable
from typing import Any

from storio_archiver.logs.api import get_logger
from storio_archiver.logs.context import log_context
from storio_archiver.scanner import export, runner, sorting, summary
from storio_archiver.services import scan_codes as codes
from storio_archiver.services import scan_ports, scan_state
from storio_archiver.services.scan_ports import LOG_AREA, FactoriesLike, ServiceRuntime, SheetNoteLike
from storio_archiver.services.scan_state import ScanState, column_views, row_view, scan_to_dict

EVENT_TYPE = "SCAN"
UI_LOG_AREA = "ui"
RUN_ID_LENGTH = 8
THREAD_SCAN = "storio-varredura"
THREAD_INSERT = "storio-inclusao"

Record = dict[str, Any]

__all__ = ["EVENT_TYPE", "FactoriesLike", "ScanService", "ServiceRuntime", "SheetNoteLike"]


class ScanService:
    """Dono do estado da varredura: aceita uma operação por vez e publica o retrato a cada mudança."""

    def __init__(
        self, runtime: ServiceRuntime, factories: FactoriesLike, watch: SheetNoteLike | None = None
    ) -> None:
        """Guarda as dependências e nasce ocioso; não cria thread nem assina nada."""
        self._runtime = runtime
        self._factories = factories
        self._watch = watch
        self._lock = threading.Lock()  # todo o ScanState, inclusive a marca busy
        self._order = threading.RLock()  # só a ordem das publicações; nunca protege o estado
        self._state = ScanState()
        self._sent = scan_to_dict(self._state)
        self._thread: threading.Thread | None = None

    def start(
        self, text_input: str, expand_subdirs: bool, *, origin: str = "", interactive: bool = False
    ) -> str:
        """Inicia uma varredura em outra thread: "started", "empty", "no_config" ou "busy"."""
        if not text_input.strip():
            return codes.EMPTY  # gui.py:680-683
        if not self._runtime.store.current().config_exists:
            return codes.NO_CONFIG
        with self._lock:
            if self._state.busy:
                return codes.BUSY
            scan_state.apply_scan_started(self._state, text_input, bool(expand_subdirs))
        self._publish("SCAN_STARTED")
        dev = f"origem={origin}, subpastas={bool(expand_subdirs)}, linhas={len(text_input.splitlines())}"
        get_logger(LOG_AREA).info("Varredura iniciada.", dev, code="SVC-SCAN-START")
        args = (text_input, bool(expand_subdirs), origin, interactive)
        try:
            self._launch(THREAD_SCAN, self._run_scan, args)
        except BaseException as exc:
            self._scan_crashed(exc)
            self._end_scan()
            raise
        return codes.STARTED

    def clear_input(self) -> str:
        """Esvazia o texto guardado do campo de pastas, sem mexer no resultado."""
        with self._lock:
            self._state.text_input = ""
        self._publish("INPUT_CLEARED")
        return codes.OK

    def toggle(self, index: int, rev: int) -> str:
        """Inverte a seleção da linha na posição atual: "ok", "busy", "stale", "empty" ou "invalid"."""
        with self._lock:
            code = self._refusal(rev)
            if not code:
                valid = type(index) is int and summary.toggle_selection(self._state.results, index)
                code = self._accept() if valid else codes.INVALID
        return self._publish_if_ok(code, "SELECTION")

    def select(self, which: str, rev: int | None = None) -> str:
        """Aplica um seletor em grupo ("unlogged_p5", "not_in_sheet", "all" ou "none") sobre a lista toda."""
        selector = codes.SELECTORS.get(which)
        with self._lock:
            code = self._refusal(rev)
            if not code and selector is None:
                code = codes.INVALID
            if not code and selector is not None:
                selector(self._state.results)
                code = self._accept()
        return self._publish_if_ok(code, "SELECTION")

    def sort(self, column: str) -> str:
        """Ordena pela coluna (de novo na mesma inverte): "ok", "busy", "empty" ou "invalid"."""
        with self._lock:
            state = self._state
            code = self._refusal(None)
            if not code and column not in sorting.COLUMNS:
                code = codes.INVALID
            if not code:
                state.sort_column, state.sort_descending = sorting.toggle_sort(
                    state.sort_column, state.sort_descending, column
                )
                sorting.sort_records(state.results, column, state.sort_descending)
                code = self._accept()
        return self._publish_if_ok(code, "SORTED")

    def export_csv(self, origin: str = "") -> tuple[str, bytes, int] | None:
        """Monta o CSV (selecionadas ou todas): (nome, bytes, linhas); None sem resultado (gui.py:774-874)."""
        log = get_logger(UI_LOG_AREA)
        try:
            with self._lock:
                if not self._state.results:
                    return None
                rows = export.rows_to_export(self._state.results)
                data = export.build_csv_bytes(rows)
                count = len(rows)
            name = export.default_csv_filename(self._runtime.clock.now())
        except Exception as e:
            log.error(export.export_error_message(e), f"origem={origin}", code="SVC-EXPORT-FAIL")
            raise
        dev = f"origem={origin}, bytes={len(data)}"
        log.success(export.export_log_message(count, name), dev, code="SVC-EXPORT-CSV", rows=count)
        return name, data, count

    def export_tsv(self) -> str | None:
        """Devolve o texto tabulado para colar em planilha (selecionadas ou todas); None sem resultado."""
        with self._lock:
            if not self._state.results:
                return None
            return export.build_tsv_text(export.rows_to_export(self._state.results))

    def insert_selected(self, rev: int, *, origin: str = "", interactive: bool = False) -> str:
        """Inclui na planilha as linhas marcadas da lista confirmada (gui.py:743-772), em outra thread."""
        if not self._runtime.store.current().config_exists:
            return codes.NO_CONFIG
        with self._lock:
            state = self._state
            if state.busy:
                return codes.BUSY
            if rev != state.rev:
                return codes.STALE
            items = scan_state.selected_records(state.results)
            if not items:
                return codes.NONE_SELECTED
            scan_state.apply_insert_started(state, len(items))
        self._publish("INSERT_STARTED")
        dev = f"origem={origin}, linhas={len(items)}"
        get_logger(LOG_AREA).info("Inclusão na planilha iniciada.", dev, code="SVC-INSERT-START")
        try:
            self._launch(THREAD_INSERT, self._run_insert, (items, origin, interactive))
        except BaseException as exc:
            dev = f"exception={type(exc).__name__}: {exc}"
            get_logger(LOG_AREA).exception("A inclusão não pôde começar.", dev, code="SVC-INSERT-CRASH")
            self._finish_insert(scan_ports.insert_payload(False, 0, str(exc)))
            raise
        return codes.STARTED

    def dismiss_notice(self) -> str:
        """Apaga o aviso da última operação (para todos: o estado é do servidor)."""
        with self._lock:
            self._state.notice = None
        self._publish("NOTICE_DISMISSED")
        return codes.OK

    def snapshot(self) -> dict[str, Any]:
        """Devolve o retrato da varredura (sem as linhas)."""
        with self._lock:
            return scan_to_dict(self._state)

    def rows(self) -> list[dict[str, Any]]:
        """Devolve as linhas da tabela para a tela, na ordem atual."""
        with self._lock:
            return [row_view(index, record) for index, record in enumerate(self._state.results)]

    def columns(self) -> list[dict[str, Any]]:
        """Devolve as 9 colunas da tabela com título, ordem e seta."""
        with self._lock:
            return column_views(self._state)

    def is_busy(self) -> bool:
        """Diz se há varredura ou inclusão em curso (a marca, até a thread soltar)."""
        with self._lock:
            return self._state.busy

    def join(self, timeout: float | None = None) -> bool:
        """Espera a thread da última operação; True se ela terminou (ou se nunca houve uma)."""
        with self._lock:
            thread = self._thread
        if thread is None or thread is threading.current_thread():
            return True
        thread.join(timeout)
        return not thread.is_alive()

    def _refusal(self, rev: int | None) -> str:
        """Devolve por que a tabela não pode mudar agora ("" se pode). Chamado com a trava presa."""
        if self._state.busy:
            return codes.BUSY
        if rev is not None and rev != self._state.rev:
            return codes.STALE
        return "" if self._state.results else codes.EMPTY

    def _accept(self) -> str:
        """Soma a revisão depois de uma mudança de seleção ou ordem. Chamado com a trava presa."""
        self._state.rev += 1
        return codes.OK

    def _publish_if_ok(self, code: str, event: str) -> str:
        """Publica o retrato quando a mudança foi aceita e devolve o próprio código."""
        if code == codes.OK:
            self._publish(event)
        return code

    def _publish(self, event: str, *, always: bool = False, insert: dict[str, Any] | None = None) -> None:
        """Publica SCAN com o retrato de agora, em ordem; sem mudança no retrato, só publica se `always`."""
        with self._order:
            snap = self.snapshot()
            if not always and snap == self._sent:
                return
            self._sent = snap
            data: dict[str, Any] = {"event": event, "scan": snap}
            if insert is not None:
                data["insert"] = dict(insert)
            self._runtime.bus.publish(EVENT_TYPE, data)

    def _launch(self, name: str, target: Callable[..., None], args: tuple[Any, ...]) -> None:
        """Cria e inicia a thread da operação (daemon); só guarda para o join a que começou de fato."""
        thread = threading.Thread(target=target, args=args, name=name, daemon=True)
        with self._lock:  # a thread nova só precisa da trava no primeiro evento: não há espera cruzada
            thread.start()
            self._thread = thread

    def _made(self, interactive: bool) -> FactoriesLike:
        """Devolve as fábricas da operação: sem `interactive`, as que nunca abrem o OAuth."""
        return self._factories if interactive else self._factories.non_interactive()

    def _run_scan(self, text_input: str, expand_subdirs: bool, origin: str, interactive: bool) -> None:
        """Corpo da thread da varredura: roda, trata o que escapar e sempre solta a marca."""
        with log_context(run_id=uuid.uuid4().hex[:RUN_ID_LENGTH], origin=origin):
            try:
                self._scan(text_input, expand_subdirs, interactive)
            except BaseException as exc:  # nada escapa da thread: vira fase de erro, aviso e log
                self._scan_crashed(exc)
            finally:
                self._end_scan()

    def _scan(self, text_input: str, expand_subdirs: bool, interactive: bool) -> None:
        """Chama `run_scan` como a tela do legado (gui.py:697-738), com as fábricas do app."""
        settings = self._runtime.store.current()
        made = self._made(interactive)
        runner.run_scan(
            text_input,
            expand_subdirs,
            self._on_event,
            read_sheet=functools.partial(scan_ports.read_sheet, made, settings, self._watch),
            writer_factory=functools.partial(scan_ports.new_writer, made, settings),
            scanner_cls=made.scanner,
        )

    def _on_event(self, event_type: str, data: dict[str, Any]) -> None:
        """Aplica um evento da varredura ao estado e publica o retrato (roda na thread da varredura)."""
        handler = codes.SCAN_EVENTS.get(event_type)
        if handler is None:
            return
        data = scan_ports.masked_event(self._runtime.redactor, event_type, data)
        with self._lock:
            handler(self._state, data)
        self._publish(event_type)

    def _scan_crashed(self, exc: BaseException) -> None:
        """Transforma uma exceção que escapou da varredura em fase de erro, aviso e log ERROR."""
        dev = f"exception={type(exc).__name__}: {exc}"
        get_logger(LOG_AREA).exception("A varredura quebrou com erro inesperado.", dev, code="SVC-SCAN-CRASH")
        with self._lock:
            scan_state.apply_error(self._state, {"error": scan_ports.mask(self._runtime.redactor, str(exc))})
        self._publish(runner.EVENT_ERROR)

    def _end_scan(self) -> None:
        """Solta a marca da varredura e publica o SCAN_ENDED (sempre, já com busy falso)."""
        with self._lock:
            scan_state.apply_scan_ended(self._state)
            phase, total = self._state.phase, len(self._state.results)
        self._publish("SCAN_ENDED", always=True)
        dev = f"fase={phase}, linhas={total}"
        get_logger(LOG_AREA).debug("Thread da varredura terminou.", dev, code="SVC-SCAN-END")

    def _run_insert(self, items: list[Record], origin: str, interactive: bool) -> None:
        """Corpo da thread da inclusão: inclui, e sempre fecha com o INSERT_COMPLETE."""
        payload = scan_ports.insert_payload(False, 0, "")
        with log_context(run_id=uuid.uuid4().hex[:RUN_ID_LENGTH], origin=origin):
            try:
                pick = functools.partial(self._made, interactive)
                payload = scan_ports.append_rows(pick, self._runtime.store, items)
            except BaseException as exc:  # o que não é Exception não derruba a thread nem prende a marca
                dev = f"exception={type(exc).__name__}: {exc}"
                get_logger(LOG_AREA).exception("A inclusão foi interrompida.", dev, code="SVC-INSERT-CRASH")
                payload = scan_ports.insert_payload(False, 0, str(exc))
            finally:
                self._finish_insert(payload)

    def _finish_insert(self, payload: dict[str, Any]) -> None:
        """Aplica o resultado da inclusão, solta a marca e publica o INSERT_COMPLETE (sempre)."""
        payload = scan_ports.masked_payload(self._runtime.redactor, payload)
        try:
            with self._lock:
                scan_state.apply_insert_result(self._state, payload)
        except Exception as exc:  # nada escapa da thread da inclusão; a marca sai do mesmo jeito
            scan_ports.log_insert_apply_fail(exc)
        with self._lock:
            scan_state.apply_insert_ended(self._state)
        self._publish("INSERT_COMPLETE", always=True, insert=payload)

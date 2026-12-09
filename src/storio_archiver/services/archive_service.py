"""Serviço do fluxo de gravação: um fluxo por vez, estado único no servidor e parada cooperativa."""

from __future__ import annotations

import secrets
import threading
from dataclasses import replace
from typing import Any

from storio_archiver.archive import events
from storio_archiver.archive.flow import mode_label, run_backup_flow
from storio_archiver.core.events import TOPIC_STATE
from storio_archiver.logs.api import get_logger
from storio_archiver.logs.context import log_context
from storio_archiver.services import flow_texts as texts
from storio_archiver.services.console import RunConsole
from storio_archiver.services.flow_reader import ReaderTap, proves_read
from storio_archiver.services.flow_support import RunPlan, acquire_awake, release_awake
from storio_archiver.services.runtime import AwakeLike, FactoriesLike, ServiceRuntime
from storio_archiver.services.sheet_watch import SheetWatch
from storio_archiver.services.state import FlowState, begin_run, end_run, flow_to_dict, reduce_flow

MODE_LIVE = "live"
MODE_DRYRUN = "dryrun"
MODE_DRYRUN_SHEET = "dryrun_sheet"
MODES: dict[str, tuple[bool, bool]] = {  # modo -> (dry_run, sheet_write) entregue a run_backup_flow
    MODE_LIVE: (False, False),  # como a tela do legado (gui.py:949 não passa sheet_write)
    MODE_DRYRUN: (True, False),
    MODE_DRYRUN_SHEET: (True, True),
}
EVENT_TYPE = "FLOW"  # tipo publicado no barramento (tópico "state")
THREAD_NAME = "storio-fluxo"
LOG_AREA = "services"
UI_AREA = "ui"
SOURCE_FLOW = "fluxo"
FLUSH_SECONDS = 1.0
RUN_ID_BYTES = 4  # 8 caracteres hexadecimais


class ArchiveService:
    """Inicia, acompanha e para o fluxo de gravação; a tela só lê o retrato e os códigos devolvidos."""

    def __init__(
        self,
        runtime: ServiceRuntime,
        factories: FactoriesLike,
        awake: AwakeLike,
        console: RunConsole,
        watch: SheetWatch,
    ) -> None:
        """Guarda as dependências e começa ocioso; não cria thread nem assina nada."""
        self._runtime = runtime
        self._factories = factories
        self._awake = awake
        self._console = console
        self._watch = watch
        self._lock = threading.Lock()
        self._state = FlowState()
        self._thread: threading.Thread | None = None
        self._tap: ReaderTap | None = None
        self._finished = False
        self._auto_tried = False

    def start(
        self,
        mode: str,
        *,
        origin: str = "",
        interactive: bool = False,
        auto: bool = False,
        confirm_read_only: bool = False,
        ignore_schedule: bool = False,
    ) -> str:
        """Inicia o fluxo no modo dado, se não houver outro; devolve o código do resultado."""
        if mode not in MODES:
            return "invalid_mode"
        if not self._runtime.store.current().config_exists:
            return "no_config"
        needs_confirm = mode == MODE_LIVE and not auto
        with self._lock:
            read_only = needs_confirm and self._watch.read_only() is True
            refusal = self._refusal(read_only, confirm_read_only)
            if refusal:
                return refusal
            self._runtime.stop.clear()  # junto com a marca: um «Parar» logo depois não é apagado
            label = mode_label(*MODES[mode])
            self._state = begin_run(self._state, mode, label, auto, self._runtime.clock.now())
            self._finished = False
            self._tap = None
            plan = RunPlan(mode, origin, interactive, ignore_schedule)
            # A thread nasce junto com a marca: `join` nunca vê "sem thread" com um fluxo aceito.
            self._thread = threading.Thread(target=self._run, args=(plan,), name=THREAD_NAME, daemon=True)
            thread = self._thread
            snapshot = flow_to_dict(self._state)
        self._announce_start(snapshot, origin, read_only)
        self._spawn(thread)
        return "started"

    def _refusal(self, read_only: bool, confirmed: bool) -> str:
        """Confere, com a trava presa, o que impede o início: fluxo em curso ou confirmação do PEND-03."""
        if self._state.active:
            return "busy"
        if read_only and not confirmed:
            return "confirm_read_only"
        return ""

    def _announce_start(self, snapshot: dict[str, Any], origin: str, read_only: bool) -> None:
        """Depois de soltar a trava: descarrega o log antigo, limpa o console, publica e registra o início."""
        self._runtime.logging.flush(FLUSH_SECONDS)  # as linhas antigas não caem no console novo
        self._console.clear()
        self._publish("STARTING", snapshot)
        log = get_logger(LOG_AREA)
        dev = f"modo={snapshot['mode']}, origem='{origin}', automatico={snapshot['auto_started']}"
        log.info(f"Fluxo de gravação iniciado ({snapshot['mode_label']}).", dev, code="SVC-FLOW-START")
        if read_only:
            msg = "Gravação real iniciada com a planilha em somente leitura, com a confirmação extra."
            log.warning(msg, f"origem='{origin}'", code="SVC-FLOW-READONLY-ACCEPTED")

    def _spawn(self, thread: threading.Thread) -> None:
        """Põe a thread do fluxo para rodar; se ela não subir, desfaz a marca e deixa o erro subir."""
        try:
            thread.start()
        except RuntimeError as exc:
            with self._lock:
                self._thread = None
            dev = f"{type(exc).__name__}: {exc}"
            get_logger(LOG_AREA).exception(
                "A thread do fluxo não pôde ser criada.", dev, code="SVC-FLOW-CRASH"
            )
            self._release_mark()
            raise

    def _run(self, plan: RunPlan) -> None:
        """Corpo da thread do fluxo: mantém o computador acordado, roda o fluxo e sempre solta a marca."""
        with log_context(run_id=secrets.token_hex(RUN_ID_BYTES), origin=plan.origin):
            try:
                acquire_awake(self._awake)
                try:
                    self._run_flow(plan)
                except Exception as exc:
                    self._on_crash(exc)
                except BaseException as exc:
                    self._on_abort(exc)
            finally:
                self._finish_thread()

    def _run_flow(self, plan: RunPlan) -> None:
        """Monta as dependências (com o leitor embrulhado) e chama o fluxo do M1 como ele é."""
        made = self._factories if plan.interactive else self._factories.non_interactive()
        deps = made.flow_deps()
        tap = ReaderTap(deps.reader_factory)
        deps.reader_factory = tap
        with self._lock:
            self._tap = tap
        dry_run, sheet_write = MODES[plan.mode]
        run_backup_flow(dry_run, self._on_event, sheet_write, plan.ignore_schedule, deps=deps)

    def _on_crash(self, exc: Exception) -> None:
        """Exceção no fluxo: registra com o texto do legado e garante o FINISHED crítico (gui.py:950-952)."""
        get_logger(LOG_AREA).exception(
            texts.CRASH_MESSAGE.format(error=exc), texts.CRASH_DETAIL.format(error=exc), code="SVC-FLOW-CRASH"
        )
        self._finish_as_critical()

    def _on_abort(self, exc: BaseException) -> None:
        """Interrupção que não é Exception (ex.: no fechamento do cliente P5): registra e não deixa subir."""
        dev = f"{type(exc).__name__}: {exc}"
        get_logger(LOG_AREA).exception("O fluxo foi interrompido à força.", dev, code="SVC-FLOW-ABORT")
        self._finish_as_critical()

    def _finish_as_critical(self) -> None:
        """Se o fluxo morreu sem FINISHED, entrega um com erro crítico e as contagens da tela mais um erro."""
        with self._lock:
            if self._finished:
                return
            state = self._state
        payload = events.finished_payload(
            state.success_count, state.error_count + 1, events.STATUS_CRITICAL_ERROR
        )
        self._on_event(events.FINISHED, payload)

    def _finish_thread(self) -> None:
        """Fim da thread: devolve o pedido de manter acordado, solta a marca e publica ENDED."""
        release_awake(self._awake)
        self._release_mark()
        get_logger(LOG_AREA).debug("Thread do fluxo terminou.", code="SVC-FLOW-END")

    def _release_mark(self) -> None:
        """Solta a marca "há fluxo" e publica ENDED; só depois disto um novo início é aceito."""
        with self._lock:
            self._state = end_run(self._state)
            snapshot = flow_to_dict(self._state)
        self._publish("ENDED", snapshot)

    def _on_event(self, event_type: str, data: dict[str, Any]) -> None:
        """Recebe um evento na thread do fluxo; nunca levanta para dentro dele."""
        try:
            self._apply_event(event_type, data)
        except Exception as exc:
            dev = f"evento={event_type!r}, erro={type(exc).__name__}: {exc}"
            get_logger(LOG_AREA).exception(
                "Um evento do fluxo foi descartado.", dev, code="SVC-FLOW-EVENT-FAIL"
            )

    def _apply_event(self, event_type: str, data: dict[str, Any]) -> None:
        """Aplica o evento ao estado sob a trava e publica, fora dela, se o retrato mudou."""
        processar_logado = bool(self._runtime.store.current().processar_logado)
        now = self._runtime.clock.now()
        with self._lock:
            before = self._state
            after = reduce_flow(before, event_type, data, processar_logado=processar_logado, now=now)
            self._state = after
            if event_type == events.FINISHED:
                self._finished = True
            tap = self._tap
        self._note_sheet(tap, event_type, data)
        if after != before:
            self._publish(event_type, flow_to_dict(after))

    def _note_sheet(self, tap: ReaderTap | None, event_type: str, data: dict[str, Any]) -> None:
        """Avisa o SheetWatch: somente leitura a qualquer evento; leitura boa só nos eventos que a provam."""
        read_only = tap.read_only() if tap is not None else None
        if read_only is True:
            self._watch.note(True, SOURCE_FLOW)
        elif read_only is False and isinstance(data, dict) and proves_read(event_type, data):
            self._watch.note(False, SOURCE_FLOW)

    def _publish(self, event: str, snapshot: dict[str, Any]) -> None:
        """Publica o retrato inteiro do fluxo no tópico de estado (sempre fora da trava)."""
        self._runtime.bus.publish(EVENT_TYPE, {"event": event, "flow": snapshot}, TOPIC_STATE)

    def request_stop(self, origin: str = "") -> str:
        """Pede a parada no próximo ponto seguro; não interrompe o item nem fala com o P5."""
        with self._lock:
            state = self._state
            if not state.active or state.phase == texts.PHASE_IDLE:
                return "idle"
            if state.stop_requested:
                return "already_stopping"
            self._runtime.stop.request(texts.STOP_REASON.format(origin=origin))
            text = texts.STOP_AFTER_ITEM if state.item_active else texts.STOP_SAFE_POINT
            self._state = replace(state, stop_requested=True, stop_text=text)
            snapshot = flow_to_dict(self._state)
        self._publish("STOP_REQUESTED", snapshot)
        dev = f"origem='{origin}', item_em_andamento={snapshot['item_active']}"
        get_logger(LOG_AREA).warning(f"Parada pedida. {text}", dev, code="SVC-FLOW-STOP")
        return "stopping"

    def dismiss_result(self, origin: str = "") -> str:
        """Apaga o resultado final guardado (para todos: o estado é do servidor)."""
        with self._lock:
            if self._state.result is None:
                return "nothing"
            self._state = replace(self._state, result=None)
            snapshot = flow_to_dict(self._state)
        self._publish("DISMISSED", snapshot)
        return "dismissed"

    def auto_start(self, origin: str = "agendador") -> str:
        """Início automático, no máximo uma vez por processo: só com config.ini e agendador ligado."""
        with self._lock:
            if self._auto_tried:
                return "already_tried"
            self._auto_tried = True
        settings = self._runtime.store.current()
        if not settings.config_exists:
            msg = "Início automático não realizado: configuração não encontrada."
            get_logger(LOG_AREA).warning(msg, f"origem='{origin}'", code="SVC-AUTOSTART-SKIP")
            return "no_config"
        if not settings.scheduler_enabled:
            return "scheduler_off"
        interactive = self._runtime.mode == "window"
        code = self.start(MODE_LIVE, origin=origin, auto=True, interactive=interactive)
        if code == "started":  # depois do início de propósito: a limpeza do console não apaga a mensagem
            get_logger(UI_AREA).success(texts.AUTOSTART_MESSAGE, f"origem='{origin}'", code="SVC-AUTOSTART")
        return code

    def snapshot(self) -> dict[str, Any]:
        """Devolve o retrato atual do fluxo."""
        with self._lock:
            return flow_to_dict(self._state)

    def console_lines(self) -> list[dict[str, Any]]:
        """Devolve as linhas do console da execução atual."""
        return self._console.lines()

    def is_running(self) -> bool:
        """Diz se a marca "há fluxo" está presa (o mesmo que flow.busy)."""
        with self._lock:
            return self._state.active

    def is_recording(self) -> bool:
        """Diz se há um item em andamento."""
        with self._lock:
            return self._state.item_active

    def join(self, timeout: float | None = None) -> bool:
        """Espera a thread do fluxo; devolve True se ela terminou (ou se nunca existiu)."""
        with self._lock:
            thread = self._thread
        if thread is None or thread is threading.current_thread():
            return True
        try:
            thread.join(timeout)
        except RuntimeError:
            return False  # a thread foi criada e ainda não começou: o fluxo não terminou
        return not thread.is_alive()

    def close(self) -> None:
        """Solta o console do barramento (encerramento do app); pode ser chamado mais de uma vez."""
        self._console.detach()

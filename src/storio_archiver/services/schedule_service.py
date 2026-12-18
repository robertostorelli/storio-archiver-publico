"""Agendador pela tela: programar a gravação ao ligar, confirmar ao desligar e publicar a frase de estado."""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from storio_archiver.core.events import TOPIC_STATE, Event
from storio_archiver.logs.api import get_logger
from storio_archiver.services.archive_service import MODE_LIVE
from storio_archiver.services.runtime import ServiceRuntime
from storio_archiver.services.schedule_status import schedule_status
from storio_archiver.services.settings_support import (
    INVALID,
    NO_CONFIG,
    SAVED,
    UNCHANGED,
    WRITE_FAILED,
    clean_times,
)

LOG_AREA = "services"
EVENT_TYPE = "SCHEDULE"
WATCHED = ("FLOW", "SETTINGS")
CHOICE_SAVE = "salvar"
CHOICE_PROGRAM = "programar"
CHOICE_SAVE_ONLY = "so_salvar"
CHOICE_CANCEL = "cancelar_programacao"
CHOICE_RUN_NOW = "gravar_agora"
CHOICES = (CHOICE_SAVE, CHOICE_PROGRAM, CHOICE_SAVE_ONLY, CHOICE_CANCEL, CHOICE_RUN_NOW)
ASK_ARM = "ask_arm"
ASK_DISABLE = "ask_disable"
ARMED = "armed"
SAVED_ONLY = "saved_only"
CANCELLED = "cancelled"
RUN_NOW = "run_now"
SAVED_RUNNING = "saved_running"
CONFIRM_READ_ONLY = "confirm_read_only"
FAILED = (NO_CONFIG, INVALID)
RANK = (NO_CONFIG, INVALID, WRITE_FAILED, SAVED, UNCHANGED)


@dataclass(frozen=True)
class ScheduleRequest:
    """O que o formulário do agendador mandou: caixa, horários, a escolha e as confirmações."""

    enabled: bool
    start: str
    end: str
    choice: str = CHOICE_SAVE
    origin: str = ""
    interactive: bool = False
    confirmed: bool = False
    aware_read_only: bool = False


def worst_code(*codes: str) -> str:
    """Escolhe, entre os códigos de duas gravações, o que a pessoa precisa saber primeiro."""
    for code in RANK:
        if code in codes:
            return code
    return codes[0] if codes else UNCHANGED


class ScheduleService:
    """Liga o formulário do agendador ao fluxo: arma, cancela e segue, sempre com confirmação na tela."""

    def __init__(self, runtime: ServiceRuntime, archive: Any, settings: Any, watch: Any) -> None:
        """Guarda as dependências; não assina nada (isso é no attach)."""
        self._runtime = runtime
        self._archive = archive
        self._settings = settings
        self._watch = watch
        self._lock = threading.Lock()
        self._last: dict[str, Any] | None = None
        self._unsubscribe: Callable[[], None] | None = None

    def status(self) -> dict[str, Any]:
        """Devolve o retrato do agendador calculado agora."""
        return schedule_status(self._archive.snapshot(), self._settings.snapshot(), self._runtime.clock.now())

    def attach(self) -> None:
        """Assina o barramento: cada FLOW ou SETTINGS recalcula e publica SCHEDULE se mudou."""
        with self._lock:
            if self._unsubscribe is None:
                self._unsubscribe = self._runtime.bus.subscribe(self._on_event)

    def detach(self) -> None:
        """Cancela a assinatura; pode ser chamado mais de uma vez."""
        with self._lock:
            unsubscribe, self._unsubscribe = self._unsubscribe, None
        if unsubscribe is not None:
            unsubscribe()

    def _on_event(self, event: Event) -> None:
        """Ouvinte do barramento: só os eventos de fluxo e de configuração interessam."""
        if event.type not in WATCHED:
            return
        current = self.status()
        with self._lock:
            if current == self._last:
                return
            self._last = current
        self._runtime.bus.publish(EVENT_TYPE, {"schedule": current}, TOPIC_STATE)

    def save(self, request: ScheduleRequest) -> str:
        """Salva o formulário do agendador e, conforme o caso, pede confirmação, arma, cancela ou segue."""
        if clean_times(request.start, request.end) is None:
            return self._persist(request)
        status = self.status()
        busy = bool(self._archive.snapshot().get("busy"))
        if request.enabled and not busy:
            return self._arm_choice(request)
        if not request.enabled and status["enabled"] and status["waiting"]:
            return self._disable_choice(request)
        code = self._persist(request)
        if busy and status["enabled"] and not request.enabled and code not in FAILED:
            return SAVED_RUNNING
        return code

    def _arm_choice(self, request: ScheduleRequest) -> str:
        """Ligado e nada rodando: programar (com confirmação), só salvar, ou perguntar."""
        if request.choice == CHOICE_SAVE_ONLY:
            code = self._persist(request)
            if code in FAILED:
                return code
            self._log("info", "Agendador salvo sem programar a gravação.", request, "SVC-SCHED-SAVE-ONLY")
            return SAVED_ONLY
        if request.choice != CHOICE_PROGRAM or not request.confirmed:
            return ASK_ARM
        code = self._persist(request)
        if code in FAILED:
            return code
        return self.arm(request)

    def arm(self, request: ScheduleRequest) -> str:
        """Inicia o fluxo real em modo agendador (como o início automático, mas pela tela) e registra."""
        options = {"origin": request.origin, "interactive": request.interactive}
        code = self._archive.start(MODE_LIVE, confirm_read_only=request.aware_read_only, **options)
        if code != "started":
            return str(code)
        self._log("info", "Gravação programada pela tela.", request, "SVC-SCHED-ARM")
        return ARMED

    def _disable_choice(self, request: ScheduleRequest) -> str:
        """Desligar com gravação programada esperando: cancelar a programação ou gravar agora (confirmado)."""
        if request.choice == CHOICE_CANCEL:
            # a parada vem antes: com a caixa desligada primeiro, a espera seguiria direto para a gravação
            self._archive.request_stop(request.origin)
            code = self._persist(request)
            self._log(
                "warning", "Programação cancelada ao desligar o agendador.", request, "SVC-SCHED-CANCEL"
            )
            return CANCELLED
        if request.choice != CHOICE_RUN_NOW or not request.confirmed:
            return ASK_DISABLE
        if self._watch.read_only() is True and not request.aware_read_only:
            return CONFIRM_READ_ONLY
        code = self._persist(request)
        if code in FAILED:
            return code
        msg = "Agendador desligado com gravação programada: a gravação real segue agora."
        self._log("warning", msg, request, "SVC-SCHED-RUN-NOW")
        return RUN_NOW

    def stop(self, origin: str = "") -> str:
        """Parar pela tela: durante a espera do agendador, vira "cancelar a programação"."""
        waiting = bool(self.status()["waiting"])
        code = str(self._archive.request_stop(origin))
        if waiting and code == "stopping":
            request = ScheduleRequest(True, "", "", CHOICE_CANCEL, origin)
            self._log("warning", "Programação cancelada pela tela.", request, "SVC-SCHED-CANCEL")
            return CANCELLED
        return code

    def _persist(self, request: ScheduleRequest) -> str:
        """Grava a caixa (com a linha [CONFIG] do legado, se mudou) e a janela de uma vez."""
        settings = self._settings
        codes = []
        if request.enabled != bool(settings.snapshot().get("scheduler_enabled")):
            codes.append(settings.set_scheduler_enabled(request.enabled, request.origin))
        codes.append(settings.save_scheduler(request.enabled, request.start, request.end, request.origin))
        return worst_code(*[str(code) for code in codes])

    def _log(self, level: str, message: str, request: ScheduleRequest, code: str) -> None:
        """Registra a decisão com a origem, a janela e a hora do pedido."""
        status = self.status()
        now = self._runtime.clock.now().isoformat(timespec="seconds")
        dev = (
            f"origem='{request.origin}', janela={status['start']}-{status['end']}, "
            f"estado={status['state']}, pedido_em={now}"
        )
        getattr(get_logger(LOG_AREA), level)(message, dev, code=code)

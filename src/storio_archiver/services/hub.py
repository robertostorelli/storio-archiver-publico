"""O que a web recebe: os serviços juntos, o retrato único do app e o encerramento."""

from __future__ import annotations

import copy
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from storio_archiver.core.events import TOPIC_STATE
from storio_archiver.core.stop import StopToken
from storio_archiver.logs.api import get_logger
from storio_archiver.services.archive_service import ArchiveService
from storio_archiver.services.runtime import ServiceRuntime
from storio_archiver.services.scan_state import ScanState, scan_to_dict
from storio_archiver.services.schedule_status import schedule_status
from storio_archiver.services.settings_support import base_snapshot
from storio_archiver.services.sheet_watch import SheetWatch
from storio_archiver.services.state import FlowState, flow_to_dict

WARNINGS_EVENT = "WARNINGS"
LOG_AREA = "services"
STOP_ORIGIN = "encerramento"
WINDOW_MODE = "window"
PARTS = ("flow", "scan", "settings", "connection")
CONNECTION_DEFAULT: dict[str, Any] = {
    "mode": "",
    "text": "",
    "last_status": "",
    "last_command_time": "",
    "action": "",
}
SETTINGS_EXTRA: dict[str, Any] = {
    "https_ready": False,
    "https_fingerprint": "",
    "lan_addresses": [],
    "log_levels": {},
    "log_revert": {},
    "write_failed": False,
}
SETTINGS_BLANK: dict[str, Any] = {
    "config_exists": False,
    "portable": False,
    "p5_ip": "",
    "p5_volume": "",
    "use_ssh": False,
    "ssh_text": "",
    "spreadsheet_page": "",
    "spreadsheet_id": "",
    "processar_logado": False,
    "scheduler_enabled": False,
    "scheduler_start": "",
    "scheduler_end": "",
    "debug": False,
    "language": "",
    "ui_scale": 100,
    "port": 0,
    "lan_access": False,
    "lan_allow_control": False,
    "password_set": False,
    "https": False,
}


def default_part(name: str, runtime: ServiceRuntime) -> dict[str, Any]:
    """Devolve o padrão de uma parte do retrato (todas as chaves do retrato real); nunca levanta."""
    if name == "flow":
        return flow_to_dict(FlowState())
    if name == "scan":
        return scan_to_dict(ScanState())
    if name == "connection":
        return dict(CONNECTION_DEFAULT)
    try:
        base = base_snapshot(runtime.store.current(), runtime.paths.portable)
    except Exception:
        base = dict(SETTINGS_BLANK)
    return base | copy.deepcopy(SETTINGS_EXTRA)


@dataclass
class Services:
    """Os serviços desta execução, entregues à web em `runtime.services`."""

    runtime: ServiceRuntime
    archive: ArchiveService
    scan: Any  # ScanService (área B)
    settings: Any  # SettingsService (área C)
    monitor: Any  # MonitorService (área C)
    logs: Any  # LogService (área C)
    watch: SheetWatch
    quit: StopToken  # pedido de encerramento do app (não é a parada do fluxo)
    schedule: Any = None  # ScheduleService (agendador pela tela)
    listeners: list[dict[str, Any]] = field(default_factory=list)
    closed: bool = field(default=False, init=False, repr=False)  # o encerramento já rodou
    _last_good: dict[str, dict[str, Any]] = field(default_factory=dict, init=False, repr=False)

    def snapshot(self) -> dict[str, Any]:
        """Devolve o retrato único do app; parte que falhar vira a última leitura boa (ou o padrão)."""
        degraded: list[str] = []
        flow = self._part("flow", self.archive.snapshot, degraded)
        scan = self._part("scan", self.scan.snapshot, degraded)
        settings = self._part("settings", self.settings.snapshot, degraded)
        connection = self._part("connection", self.monitor.connection, degraded)
        return {
            "flow": flow,
            "scan": scan,
            "settings": settings,
            "connection": connection,
            "schedule": self._schedule(flow, settings),
            "warnings": self._warnings(flow, settings),
            "listeners": [dict(listener) for listener in self.listeners],
            "degraded": degraded,
        }

    def _schedule(self, flow: dict[str, Any], settings: dict[str, Any]) -> dict[str, Any]:
        """Calcula o retrato do agendador com os retratos já lidos e a hora de agora (nunca levanta)."""
        try:
            return schedule_status(flow, settings, self.runtime.clock.now())
        except Exception as exc:
            dev = f"parte=schedule, erro={type(exc).__name__}: {exc}"
            get_logger(LOG_AREA).exception(
                "Uma parte do retrato do app falhou.", dev, code="SVC-SNAPSHOT-FAIL"
            )
            return {}

    def warnings(self) -> dict[str, Any]:
        """Devolve os quatro avisos: PEND-01, PEND-02, PEND-03 e configuração ausente."""
        flow = self._part("flow", self.archive.snapshot, [])
        settings = self._part("settings", self.settings.snapshot, [])
        return self._warnings(flow, settings)

    def _warnings(self, flow: dict[str, Any], settings: dict[str, Any]) -> dict[str, Any]:
        """Monta os avisos a partir dos retratos do fluxo e das configurações já lidos."""
        if "config_exists" in settings:
            config_exists = bool(settings["config_exists"])
        else:  # o retrato das configurações falhou: vale o que a configuração viva diz
            config_exists = bool(self.runtime.store.current().config_exists)
        return {
            "pend01": True,
            "pend02": bool(flow.get("inferred_jobs")),
            "pend03": self.watch.read_only(),
            "config_missing": not config_exists,
        }

    def _part(self, name: str, read: Callable[[], Any], degraded: list[str]) -> dict[str, Any]:
        """Lê uma parte do retrato sem deixar erro subir; a que falha entra em `degraded`."""
        try:
            data = read()
            if not isinstance(data, dict):
                raise TypeError(type(data).__name__)
        except Exception as exc:
            dev = f"parte={name}, erro={type(exc).__name__}: {exc}"
            get_logger(LOG_AREA).exception(
                "Uma parte do retrato do app falhou.", dev, code="SVC-SNAPSHOT-FAIL"
            )
            degraded.append(name)
            last = self._last_good.get(name)
            return copy.deepcopy(last) if last is not None else default_part(name, self.runtime)
        self._last_good[name] = copy.deepcopy(data)
        return data

    def publish_warnings(self) -> None:
        """Publica os avisos no tópico de estado (ouvinte do SheetWatch); nunca levanta."""
        try:
            self.runtime.bus.publish(WARNINGS_EVENT, {"warnings": self.warnings()}, TOPIC_STATE)
        except Exception:
            return

    def set_listeners(self, listeners: list[dict[str, Any]]) -> None:
        """Guarda as escutas que subiram de verdade (esquema, endereço, porta real e se atende a rede)."""
        self.listeners = [dict(listener) for listener in listeners]

    def interactive(self, is_local: bool) -> bool:
        """Diz se a ação pode abrir o OAuth no navegador: só o papel local, e só no modo janela."""
        return bool(is_local) and self.runtime.mode == WINDOW_MODE

    def shutdown(self, timeout: float = 5.0) -> None:
        """Pede a parada do fluxo, espera as threads até o prazo e solta as assinaturas."""
        if self.closed:
            return
        self.closed = True
        deadline = time.monotonic() + max(0.0, timeout)
        self._quiet("parada do fluxo", self._stop_flow)
        if not self._safely(self.archive.is_recording):  # no meio de um item, não espera o item
            self._quiet("espera do fluxo", self._join, self.archive, deadline)
        self._quiet("espera da varredura", self._join, self.scan, deadline)
        self._quiet("configurações", self.settings.detach)
        if self.schedule is not None:
            self._quiet("agendador", self.schedule.detach)
        self._quiet("console", self.archive.close)

    def _stop_flow(self) -> None:
        """Registra o encerramento com fluxo ativo e pede a parada dele."""
        if self.archive.is_running():
            dev = f"item_em_andamento={self.archive.is_recording()}"
            msg = "Storio-Archiver encerrado com gravação em andamento."
            get_logger(LOG_AREA).warning(msg, dev, code="APP-CLOSE-WITH-FLOW")
        self.archive.request_stop(STOP_ORIGIN)

    def _join(self, part: Any, deadline: float) -> None:
        """Espera a thread de uma parte até o prazo comum."""
        part.join(max(0.0, deadline - time.monotonic()))

    def _safely(self, read: Callable[[], Any]) -> bool:
        """Lê um valor booleano de uma parte; erro vale como falso."""
        try:
            return bool(read())
        except Exception:
            return False

    def _quiet(self, name: str, action: Callable[..., Any], *args: Any) -> None:
        """Roda um passo do encerramento sem deixar erro subir (o encerramento sempre termina)."""
        try:
            action(*args)
        except Exception as exc:
            dev = f"passo={name}, erro={type(exc).__name__}: {exc}"
            get_logger(LOG_AREA).debug("Passo do encerramento falhou (ignorado).", dev)

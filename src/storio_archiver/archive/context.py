"""Contexto de uma execução do fluxo e de um ciclo: modo, dependências, diário, eventos e contagens."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from storio_archiver.archive import events
from storio_archiver.archive.deps import FlowDeps, config_path_text
from storio_archiver.archive.flowlog import FlowLog, FlowMasker, payload_keys
from storio_archiver.archive.sheet_updater import SheetUpdater
from storio_archiver.config.model import Settings
from storio_archiver.p5.client import P5Client
from storio_archiver.sheets.client import SheetClient

# Chaves vivas que o fluxo acompanha: mudar qualquer uma na tela vale para o fluxo em andamento.
LIVE_KEYS: tuple[str, ...] = ("scheduler_enabled", "scheduler_start", "scheduler_end", "processar_logado")
CODE_CONFIG_SEEN = "FLOW-CONFIG-SEEN"
CODE_EVENT = "FLOW-EVENT"
CODE_STATE = "FLOW-STATE"
RUN_ID_LENGTH = 12


class Step(Enum):
    """Resultado de uma etapa do ciclo: seguir, recomeçar o ciclo (o `continue` do legado) ou encerrar."""

    PROCEED = "seguir"
    NEXT_CYCLE = "proximo_ciclo"
    END = "encerrar"


@dataclass(frozen=True)
class LogLine:
    """Uma mensagem herdada do legado: texto simples, detalhe técnico, nível e código estável."""

    msg: str
    dev: str
    level: str
    code: str


class ConfigWatch:
    """Lembra as chaves vivas vistas por último e registra cada troca percebida pelo fluxo."""

    def __init__(self, log: FlowLog) -> None:
        """Começa sem nada visto (a primeira leitura só é guardada)."""
        self._log = log
        self._seen: tuple[Any, ...] | None = None

    def observe(self, settings: Settings) -> None:
        """Compara as chaves vivas com as da leitura anterior e registra o que mudou (antes -> depois)."""
        current = tuple(getattr(settings, key) for key in LIVE_KEYS)
        previous, self._seen = self._seen, current
        if previous is None or previous == current:
            return
        pairs = zip(LIVE_KEYS, previous, current, strict=True)
        changes = [f"{key}: {old!r} -> {new!r}" for key, old, new in pairs if old != new]
        msg = "Mudança de configuração percebida pelo fluxo em andamento."
        self._log.extra("debug", msg, "; ".join(changes), code=CODE_CONFIG_SEEN)


@dataclass
class FlowRun:
    """Uma execução de run_backup_flow: os argumentos do legado, as dependências e o diário."""

    dry_run: bool
    sheet_write: bool
    ignore_schedule: bool
    event_callback: events.EventCallback
    deps: FlowDeps
    log: FlowLog
    watch: ConfigWatch
    run_id: str
    config_path: str
    state: str = "iniciando"

    def settings(self) -> Settings:
        """Lê a configuração viva agora (equivale a ler config.* no legado) e registra trocas percebidas."""
        current = self.deps.store.current()
        self.watch.observe(current)
        return current

    def scheduler_on(self) -> bool:
        """Equivale a `config.SCHEDULER_ENABLED and not ignore_schedule`, lido na hora."""
        return bool(self.settings().scheduler_enabled and not self.ignore_schedule)

    def stop_requested(self) -> bool:
        """Diz se a parada foi pedida (consultado só nos pontos seguros)."""
        return self.deps.stop.requested

    def sleep(self, seconds: float) -> bool:
        """Espera pelo relógio injetado; devolve False se a parada foi pedida antes do fim."""
        return self.deps.clock.sleep(seconds, self.deps.stop)

    def emit(self, event_type: str, payload: dict) -> None:
        """Entrega um evento ao callback (como event_callback do legado) e deixa o rastro em TRACE."""
        if self.log.enabled("trace"):
            dev = f"type={event_type}, keys={payload_keys(payload)}"
            self.log.extra("trace", "Evento do fluxo emitido.", dev, code=CODE_EVENT, event=event_type)
        self.event_callback(event_type, payload)

    def emit_waiting(self, flag: str | None = None) -> None:
        """Emite WAITING_SCHEDULE lendo início, fim e a hora agora, na mesma ordem do legado."""
        settings = self.settings()
        now = self.deps.clock.now()
        payload = events.waiting_payload(settings.scheduler_start, settings.scheduler_end, now, flag)
        self.emit(events.WAITING_SCHEDULE, payload)

    def on_scan(self, files: int, size: int) -> None:
        """Repassa o progresso da leitura local como evento SCANNING (o scan_cb do legado)."""
        self.emit(events.SCANNING, events.scanning_payload(files, size))

    def on_progress(self, progress_data: dict) -> None:
        """Repassa o progresso do job como evento JOB_PROGRESS (o prog_cb do legado), sem copiar o dict."""
        self.emit(events.JOB_PROGRESS, progress_data)

    def set_state(self, state: str) -> None:
        """Troca o estado do fluxo e registra a mudança (só quando o valor muda)."""
        previous, self.state = self.state, state
        if previous != state:
            dev = f"{previous} -> {state}"
            self.log.extra("debug", "Estado do fluxo mudou.", dev, code=CODE_STATE, flow_state=state)


@dataclass
class CycleState:
    """O que vale durante um ciclo: leitor e cliente P5 novos, escritor da planilha e contagens."""

    reader: SheetClient
    writer: P5Client
    updater: SheetUpdater
    p5_config: dict[str, Any]
    plan_id: str = Settings.p5_plan_id
    client_name: str = Settings.p5_client
    success_count: int = 0
    error_count: int = 0
    skipped_count: int = 0
    total: int = 0
    stopped: bool = field(default=False)


def new_run(
    dry_run: bool,
    event_callback: events.EventCallback,
    sheet_write: bool,
    ignore_schedule: bool,
    deps: FlowDeps,
) -> FlowRun:
    """Monta o contexto de uma execução, com run_id novo, diário mascarado e vigia da configuração."""
    log = FlowLog(event_callback, FlowMasker(deps.store))
    return FlowRun(
        dry_run=dry_run,
        sheet_write=sheet_write,
        ignore_schedule=ignore_schedule,
        event_callback=event_callback,
        deps=deps,
        log=log,
        watch=ConfigWatch(log),
        run_id=uuid.uuid4().hex[:RUN_ID_LENGTH],
        config_path=config_path_text(deps),
    )

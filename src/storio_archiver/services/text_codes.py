"""Códigos e parâmetros dos textos de estado, tirados do próprio texto em português (módulo puro)."""

from __future__ import annotations

import re
from typing import Any

from storio_archiver.archive.flow import MODE_DRYRUN, MODE_DRYRUN_SHEET, MODE_LIVE
from storio_archiver.p5.ops.connection import ACTION as CONNECT_ACTION
from storio_archiver.p5.tracker import IDLE_ACTION
from storio_archiver.scanner.summary import TABLE_HEADINGS
from storio_archiver.services import flow_texts as ft
from storio_archiver.services import scan_state as ss
from storio_archiver.services import schedule_status as sch
from storio_archiver.services.monitor_service import NO_ACTIVITY_TEXT, NO_JOB_TEXT
from storio_archiver.services.settings_texts import SSH_OFF_TEXT

Segment = tuple[str, dict[str, str]]

CATALOG_ACTION = "Consultando catálogo P5 para {total} item(ns)"  # scanner/catalog.py::action_text
JOB_ACTION = "Monitorando Job {job_id} ({status} - {pct}%)"  # p5/tracker.py, com {pct} já formatado
TAPE_ACTION = "Validando fita e espaço em disco no Plano {plan}"  # p5/ops/tape_space.py
SUBMIT_ACTION = "Submetendo arquivamento da pasta '{folder}' no Plano {plan}"  # p5/ops/submit.py
INSERT_DONE_TEXT = (  # services/scan_state.py::apply_insert_result
    "Sucesso! {count} pasta(s) foram adicionadas à planilha com status 'AutoLogagem'.\n\n"
    "O fluxo de gravação automática já pode iniciar o arquivamento dessas pastas!"
)

TEMPLATES: dict[str, str] = {
    "flow.item_title.idle": ft.TITLE_IDLE,
    "flow.item_title.scheduler": ft.TITLE_SCHEDULER,
    "flow.item_title.item": ft.TITLE_ITEM,
    "flow.status_text.idle": ft.STATUS_IDLE,
    "flow.status_text.finished": ft.STATUS_FINISHED,
    "flow.status_text.item": ft.STATUS_ITEM,
    "flow.status_text.scanning": ft.STATUS_SCANNING,
    "flow.status_text.job": ft.STATUS_JOB,
    "flow.status_text.progress": ft.STATUS_PROGRESS,
    "flow.status_text.tape_wait": ft.STATUS_TAPE_WAIT,
    "flow.status_text.drive_busy": ft.STATUS_DRIVE_BUSY,
    "flow.wait.outside": ft.WAIT_TEXTS[ft.WAIT_OUTSIDE],
    "flow.wait.paused": ft.WAIT_TEXTS[ft.WAIT_PAUSED],
    "flow.wait.idle": ft.WAIT_TEXTS[ft.WAIT_IDLE],
    "flow.wait.retry": ft.WAIT_TEXTS[ft.WAIT_RETRY],
    "flow.size_text.value": ft.SIZE_TEXT,
    "flow.speed_text.waiting": ft.SPEED_WAITING,
    "flow.speed_text.tape_wait": ft.SPEED_TAPE_WAIT,
    "flow.speed_text.drive_busy": ft.SPEED_DRIVE_BUSY,
    "flow.eta_text.idle": ft.ETA_IDLE,
    "flow.eta_text.done": ft.ETA_DONE,
    "flow.eta_text.waiting": ft.ETA_WAITING,
    "flow.eta_text.tape_wait": ft.ETA_TAPE_WAIT,
    "flow.eta_text.drive_busy": ft.ETA_DRIVE_BUSY,
    "flow.stop_text.after_item": ft.STOP_AFTER_ITEM,
    "flow.stop_text.safe_point": ft.STOP_SAFE_POINT,
    "flow.mode_label.live": MODE_LIVE,
    "flow.mode_label.dryrun": MODE_DRYRUN,
    "flow.mode_label.dryrun_sheet": MODE_DRYRUN_SHEET,
    "flow.inferred.line": ft.INFERRED_LINE,
    "flow.result.title.success": ft.TITLE_SUCCESS,
    "flow.result.title.no_work": ft.TITLE_NO_WORK,
    "flow.result.title.stopped": ft.TITLE_STOPPED,
    "flow.result.title.critical": ft.TITLE_CRITICAL,
    "flow.result.text.success": ft.TEXT_SUCCESS,
    "flow.result.text.no_work_logado": ft.TEXT_NO_WORK.format(status_desc=ft.STATUS_DESC_LOGADO),
    "flow.result.text.no_work": ft.TEXT_NO_WORK.format(status_desc=ft.STATUS_DESC_DEFAULT),
    "flow.result.text.stopped": ft.TEXT_STOPPED,
    "flow.result.text.critical": ft.TEXT_CRITICAL,
    "schedule.text.off": sch.TEXT_OFF,
    "schedule.text.off_running": sch.TEXT_OFF_RUNNING,
    "schedule.text.unarmed": sch.TEXT_UNARMED,
    "schedule.text.unarmed_inside": sch.TEXT_UNARMED_INSIDE,
    "schedule.text.armed_today": sch.TEXT_ARMED_TODAY,
    "schedule.text.armed_tomorrow": sch.TEXT_ARMED_TOMORROW,
    "schedule.text.recording": sch.TEXT_RECORDING,
    "schedule.text.recording_always": sch.TEXT_RECORDING_ALWAYS,
    "schedule.text.finishing": sch.TEXT_FINISHING,
    "schedule.text.watching": sch.TEXT_WATCHING,
    "schedule.text.watching_always": sch.TEXT_WATCHING_ALWAYS,
    "schedule.text.retry": sch.TEXT_RETRY,
    "schedule.text.retry_always": sch.TEXT_RETRY_ALWAYS,
    "schedule.text.stopping": sch.TEXT_STOPPING,
    "schedule.window.overnight": sch.WINDOW_OVERNIGHT,
    "schedule.window.same_day": sch.WINDOW_SAME_DAY,
    "schedule.window.always": sch.WINDOW_ALWAYS,
    "scan.status_text.ready": ss.STATUS_READY,
    "scan.status_text.connecting": ss.STATUS_CONNECTING,
    "scan.status_text.querying": "Consultando catálogo do Archiware P5...",
    "scan.status_text.finished": "Varredura e comparação finalizadas!",
    "scan.status_text.catalog": CATALOG_ACTION + "...",
    "scan.status_text.sizes": "Calculando tamanhos em disco para {total} pastas...",
    "scan.status_text.crossing": "Cruzando [{index}/{total}]: {name}",
    "scan.status_text.summary": (
        "Varredura concluída: {total} pastas analisadas | {logged} já arquivadas/logadas | "
        "{pending} pendentes ({in_sheet} na planilha)."
    ),
    "scan.status_text.error": "Erro na varredura: {error}",
    "scan.status_text.inserting": "Inserindo {n} linhas na planilha...",
    "scan.status_text.inserted": "{count} linhas inseridas com status AutoLogagem com sucesso.",
    "scan.status_text.insert_failed": "Falha na inserção: {message}",
    "scan.selection_text": "Selecionadas: {selected} / {total}",
    "scan.export_text.selected": "{n} item(ns) selecionado(s)",
    "scan.export_text.all": "todos os {n} itens da varredura",
    "scan.notice.title.scan_error": ss.TITLE_SCAN_ERROR,
    "scan.notice.title.insert_done": ss.TITLE_INSERT_DONE,
    "scan.notice.title.insert_error": ss.TITLE_INSERT_ERROR,
    "scan.notice.text.scan_error": "Não foi possível completar a varredura:\n{error}",
    "scan.notice.text.insert_done": INSERT_DONE_TEXT,
    "scan.notice.text.insert_error": "Falha ao adicionar linhas na planilha:\n\n{message}",
    "settings.ssh_text.off": SSH_OFF_TEXT,
    "settings.ssh_text.on": "Ativa ({user}@{host})",
    "connection.action.idle": IDLE_ACTION,
    "connection.action.catalog": CATALOG_ACTION,
    "connection.action.job": JOB_ACTION,
    "connection.action.connect": CONNECT_ACTION,
    "connection.action.tape": TAPE_ACTION,
    "connection.action.submit": SUBMIT_ACTION,
    "monitor.action_text.idle": "Ação: " + IDLE_ACTION,
    "monitor.action_text.catalog": "Ação: " + CATALOG_ACTION,
    "monitor.action_text.job": "Ação: " + JOB_ACTION,
    "monitor.action_text.connect": "Ação: " + CONNECT_ACTION,
    "monitor.action_text.tape": "Ação: " + TAPE_ACTION,
    "monitor.action_text.submit": "Ação: " + SUBMIT_ACTION,
    "monitor.action_text.other": "Ação: {action}",
    "monitor.server_text": "Servidor: {ip} | Volume: {volume}",
    "monitor.activity_text.waiting": NO_ACTIVITY_TEXT,
    "monitor.activity_text.last": "Última atividade: {time} | Status: {status}",
    "monitor.job_text.none": NO_JOB_TEXT,
    "monitor.job_text.active": (
        "Job Ativo: #{id} | Status: {status} | Progresso: {pct}% | Velocidade: {speed} MB/s"
    ),
}

_STATUS = ("flow.status_text.idle", "flow.status_text.finished", "flow.status_text.item")
_STATUS_MORE = (
    "flow.status_text.scanning",
    "flow.status_text.job",
    "flow.status_text.progress",
    "flow.status_text.tape_wait",
    "flow.status_text.drive_busy",
)
_WAIT = ("flow.wait.outside", "flow.wait.paused", "flow.wait.idle", "flow.wait.retry")
_SSH = ("settings.ssh_text.off", "settings.ssh_text.on")
_ACTION = tuple(
    f"connection.action.{name}" for name in ("idle", "catalog", "job", "connect", "tape", "submit")
)


def _codes(prefix: str) -> tuple[str, ...]:
    """Devolve os códigos que começam com o prefixo, na ordem de TEMPLATES."""
    return tuple(code for code in TEMPLATES if code.startswith(prefix))


FIELDS: dict[str, tuple[str, ...]] = {
    "flow.item_title": _codes("flow.item_title."),
    "flow.status_text": _STATUS + _STATUS_MORE + _WAIT,
    "flow.waiting.text": _WAIT,
    "flow.size_text": ("flow.size_text.value",),
    "flow.speed_text": _codes("flow.speed_text."),
    "flow.eta_text": _codes("flow.eta_text."),
    "flow.stop_text": _codes("flow.stop_text."),
    "flow.mode_label": _codes("flow.mode_label."),
    "flow.inferred_text": ("flow.inferred.line",),
    "flow.result.title": _codes("flow.result.title."),
    "flow.result.text": _codes("flow.result.text."),
    "schedule.text": _codes("schedule.text."),
    "schedule.window_text": _codes("schedule.window."),
    "scan.status_text": _codes("scan.status_text."),
    "scan.selection_text": ("scan.selection_text",),
    "scan.export_text": _codes("scan.export_text."),
    "scan.notice.title": _codes("scan.notice.title."),
    "scan.notice.text": _codes("scan.notice.text."),
    "settings.ssh_text": _SSH,
    "connection.text": _SSH,
    "connection.action": _ACTION,
    "monitor.action_text": _codes("monitor.action_text."),
    "monitor.server_text": ("monitor.server_text",),
    "monitor.activity_text": _codes("monitor.activity_text."),
    "monitor.job_text": _codes("monitor.job_text."),
}
MULTILINE: frozenset[str] = frozenset({"flow.inferred_text"})
_FIELD_RE = re.compile(r"\{(\w+)\}")


def _pattern(template: str) -> re.Pattern[str]:
    """Converte um modelo em regex: cada {nome} vira um grupo (o repetido casa igual) e o resto é literal."""
    seen: set[str] = set()
    out = []
    for i, piece in enumerate(_FIELD_RE.split(template)):
        if i % 2 == 0:
            out.append(re.escape(piece))
        else:
            out.append(f"(?P={piece})" if piece in seen else f"(?P<{piece}>.+?)")
            seen.add(piece)
    return re.compile("".join(out), re.DOTALL)


PATTERNS: dict[str, re.Pattern[str]] = {code: _pattern(text) for code, text in TEMPLATES.items()}


def _match_one(codes: tuple[str, ...], text: str) -> Segment | None:
    """Devolve o primeiro código cujo modelo casa com o texto inteiro."""
    for code in codes:
        found = PATTERNS[code].fullmatch(text)
        if found is not None:
            return code, dict(found.groupdict())
    return None


def match(field: str, text: str) -> list[Segment]:
    """Devolve os segmentos (código, parâmetros) do texto; lista vazia se nenhum modelo casa."""
    codes = FIELDS.get(field, ())
    if not codes or not isinstance(text, str) or not text:
        return []
    lines = text.split("\n") if field in MULTILINE else [text]
    segments = [_match_one(codes, line) for line in lines]
    if any(segment is None for segment in segments):
        return []
    return [segment for segment in segments if segment is not None]


def render_pt(segments: list[Segment]) -> str:
    """Junta os modelos em português preenchidos com os parâmetros, um por linha."""
    return "\n".join(TEMPLATES[code].format(**params) for code, params in segments)


def read_path(value: Any, path: str) -> Any:
    """Lê "result.title" dentro de um dicionário; caminho que não existe devolve None."""
    for piece in path.split("."):
        if not isinstance(value, dict):
            return None
        value = value.get(piece)
    return value


def describe(part: str, value: dict[str, Any]) -> dict[str, list[list[Any]]]:
    """Devolve, para cada campo da parte que casa com um modelo, a lista de [código, parâmetros]."""
    out: dict[str, list[list[Any]]] = {}
    prefix = part + "."
    for field in FIELDS:
        if not field.startswith(prefix):
            continue
        rest = field[len(prefix) :]
        segments = match(field, read_path(value, rest))
        if segments:
            out[rest] = [[code, params] for code, params in segments]
    return out


def table_headings() -> tuple[str, ...]:
    """Devolve os títulos das colunas da varredura que a tela traduz (todos menos o "Sel")."""
    return tuple(title for key, title in TABLE_HEADINGS.items() if key != "sel")

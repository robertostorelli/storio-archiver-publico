"""Dublê dos serviços dos testes da web: todos os métodos do contrato, códigos ajustáveis e retratos."""

from __future__ import annotations

import copy
from datetime import datetime
from pathlib import Path
from typing import Any

from storio_archiver.core.stop import StopToken
from storio_archiver.services.schedule_service import ScheduleService
from storio_archiver.services.schedule_status import schedule_status

NOON = datetime(2026, 1, 1, 12, 0, 0)  # a hora padrão do FakeClock
FLOW_DEFAULTS: dict[str, Any] = {
    "active": False,
    "busy": False,
    "phase": "idle",
    "mode": "",
    "mode_label": "",
    "run_no": 0,
    "auto_started": False,
    "started_at": "",
    "stop_requested": False,
    "stop_text": "",
    "item_active": False,
    "total_items": 0,
    "item_index": 0,
    "item_path": "",
    "item_title": "Item Atual: Nenhum em execução",
    "status_text": "Aguardando início do processo...",
    "step": "",
    "step_failed": "",
    "item_pct": 0.0,
    "overall_done": 0,
    "overall_pct": 0,
    "overall_text": "0 / 0 (0%)",
    "size_bytes": 0,
    "file_count": 0,
    "size_text": "-- / --",
    "speed_mb": 0.0,
    "speed_text": "0.0 MB/s",
    "eta_seconds": 0.0,
    "eta_text": "Aguardando...",
    "elapsed_seconds": 0.0,
    "job_id": "",
    "job_id_inferred": False,
    "inferred_jobs": [],
    "inferred_text": "",
    "success_count": 0,
    "error_count": 0,
    "alert_count": 0,
    "last_item_status": "",
    "tape_wait": None,
    "waiting": None,
    "result": None,
}
SCAN_DEFAULTS: dict[str, Any] = {
    "phase": "idle",
    "busy": False,
    "inserting": False,
    "scan_no": 0,
    "rev": 0,
    "progress_pct": 0,
    "status_text": "Pronto para escanear.",
    "text_input": "",
    "expand_subdirs": True,
    "total": 0,
    "selected": 0,
    "selection_text": "Selecionadas: 0 / 0",
    "can_insert": False,
    "export_text": "",
    "sort_column": "",
    "sort_descending": False,
    "counts": {"total": 0, "logged": 0, "pending": 0, "in_sheet": 0},
    "unproven": 0,
    "notice": None,
}
SETTINGS_DEFAULTS: dict[str, Any] = {
    "config_exists": False,
    "portable": False,
    "p5_ip": "192.0.2.10",
    "p5_volume": "VOLUME-TESTE",
    "use_ssh": False,
    "ssh_text": "Inativa (Local / AWSock)",
    "spreadsheet_page": "Fila",
    "spreadsheet_id": "abcd****",
    "processar_logado": False,
    "scheduler_enabled": False,
    "scheduler_start": "21:00",
    "scheduler_end": "06:00",
    "debug": False,
    "language": "pt-BR",
    "ui_scale": 100,
    "port": 8765,
    "lan_access": False,
    "lan_allow_control": False,
    "password_set": False,
    "https": False,
    "https_ready": False,
    "https_fingerprint": "",
    "lan_addresses": [],
    "log_levels": {"ingest": "DEBUG", "jsonl": "DEBUG", "transcript": "DEBUG", "screen": "DEBUG"},
    "log_revert": {},
    "write_failed": False,
}
MONITOR_DEFAULTS: dict[str, Any] = {
    "action_text": "Ação: Ocioso (Aguardando tarefas)",
    "server_text": "Servidor: 192.0.2.10 | Volume: VOLUME-TESTE",
    "activity_text": "Aguardando primeira execução de comando P5...",
    "job_text": "Nenhum Job de arquivamento gravando no momento.",
    "commands_text": "# Nenhum comando executado ainda nesta sessão.\n"
    "# Os comandos aparecerão aqui assim que a varredura ou gravação for iniciada.\n",
    "commands_plain": "# Nenhum comando executado ainda nesta sessão.\n"
    "# Os comandos aparecerão aqui assim que a varredura ou gravação for iniciada.",
    "output_text": "# Nenhuma saída registrada ainda.\n",
    "history_text": "# Histórico vazio.\n",
    "history_count": 0,
    "last_command_time": "",
    "last_status": "",
    "active_job_id": "",
    "fingerprint": "0123456789ab",
}
CONNECTION_DEFAULTS: dict[str, Any] = {
    "mode": "local",
    "text": "Inativa (Local / AWSock)",
    "last_status": "",
    "last_command_time": "",
    "action": "Ocioso (Aguardando tarefas)",
}
DEFAULTS: dict[str, Any] = {
    "flow": lambda: copy.deepcopy(FLOW_DEFAULTS),
    "scan": lambda: copy.deepcopy(SCAN_DEFAULTS),
    "settings": lambda: copy.deepcopy(SETTINGS_DEFAULTS) | {"ssh_text": "", "p5_ip": "", "p5_volume": ""},
    "connection": lambda: dict.fromkeys(CONNECTION_DEFAULTS, ""),
}
COLUMNS: tuple[tuple[str, str], ...] = (
    ("sel", "[✓] Sel"),
    ("folder", "Pasta / Projeto"),
    ("p5_status", "Status no P5"),
    ("sheet_status", "Status na Planilha"),
    ("archive_date", "Data Archive"),
    ("archive_size", "Tam. Archive"),
    ("tape", "Fita / Job"),
    ("size", "Tam. Origem"),
    ("path", "Caminho Completo (Windows)"),
)


class Recorder:
    """Base dos dublês: anota cada chamada e devolve o código configurado para o método."""

    defaults: dict[str, Any] = {}

    def __init__(self) -> None:
        """Começa sem chamadas e com os códigos padrão da classe."""
        self.calls: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
        self.codes: dict[str, Any] = dict(self.defaults)

    def _note(self, name: str, *args: Any, **kwargs: Any) -> Any:
        """Anota a chamada e devolve o código ajustado para ela (levanta se o código for uma exceção)."""
        self.calls.append((name, args, kwargs))
        code = self.codes.get(name)
        if isinstance(code, BaseException):
            raise code
        return copy.deepcopy(code)

    def called(self, name: str) -> list[tuple[tuple[Any, ...], dict[str, Any]]]:
        """Lista os argumentos de cada chamada feita ao método `name`."""
        return [(args, kwargs) for called, args, kwargs in self.calls if called == name]


class FakeArchive(Recorder):
    """Dublê do ArchiveService."""

    defaults = {"start": "started", "request_stop": "stopping", "dismiss_result": "dismissed"}
    defaults |= {"auto_start": "scheduler_off"}

    def __init__(self) -> None:
        """Começa ocioso, sem linhas de console."""
        super().__init__()
        self.flow: dict[str, Any] = copy.deepcopy(FLOW_DEFAULTS)
        self.lines: list[dict[str, Any]] = []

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
        """Anota o pedido de início."""
        options = {"origin": origin, "interactive": interactive, "auto": auto}
        options |= {"confirm_read_only": confirm_read_only, "ignore_schedule": ignore_schedule}
        return str(self._note("start", mode, **options))

    def request_stop(self, origin: str = "") -> str:
        """Anota o pedido de parada e, se aceito, marca o texto de parada no retrato."""
        code = str(self._note("request_stop", origin))
        if code == "stopping":
            self.flow.update(stop_requested=True, stop_text="Parando no próximo ponto seguro...")
        return code

    def dismiss_result(self, origin: str = "") -> str:
        """Anota o pedido de dispensar o resultado."""
        return str(self._note("dismiss_result", origin))

    def auto_start(self, origin: str = "agendador") -> str:
        """Anota o início automático."""
        return str(self._note("auto_start", origin))

    def snapshot(self) -> dict[str, Any]:
        """Devolve uma cópia do retrato do fluxo."""
        return copy.deepcopy(self.flow)

    def console_lines(self) -> list[dict[str, Any]]:
        """Devolve as linhas do console guardadas."""
        return [dict(line) for line in self.lines]

    def is_running(self) -> bool:
        """Diz se há fluxo (a marca busy do retrato)."""
        return bool(self.flow.get("busy"))

    def is_recording(self) -> bool:
        """Diz se há item em andamento."""
        return bool(self.flow.get("item_active"))

    def join(self, timeout: float | None = None) -> bool:
        """Não há thread: sempre terminou."""
        return True


class FakeScan(Recorder):
    """Dublê do ScanService."""

    defaults = {"start": "started", "clear_input": "ok", "toggle": "ok", "select": "ok", "sort": "ok"}
    defaults |= {"insert_selected": "started", "dismiss_notice": "ok", "export_tsv": None}
    defaults |= {"export_csv": None}

    def __init__(self) -> None:
        """Começa sem varredura e sem linhas."""
        super().__init__()
        self.scan: dict[str, Any] = copy.deepcopy(SCAN_DEFAULTS)
        self.table: list[dict[str, Any]] = []
        self.sorted: dict[str, str] = {}

    def start(
        self, text_input: str, expand_subdirs: bool, *, origin: str = "", interactive: bool = False
    ) -> str:
        """Anota o pedido de varredura."""
        return str(self._note("start", text_input, expand_subdirs, origin=origin, interactive=interactive))

    def clear_input(self) -> str:
        """Anota o pedido de esvaziar o campo."""
        return str(self._note("clear_input"))

    def toggle(self, index: int, rev: int) -> str:
        """Anota a troca de uma linha."""
        return str(self._note("toggle", index, rev))

    def select(self, which: str, rev: int | None = None) -> str:
        """Anota um seletor em grupo."""
        return str(self._note("select", which, rev))

    def sort(self, column: str) -> str:
        """Anota o pedido de ordenar."""
        return str(self._note("sort", column))

    def export_csv(self, origin: str = "") -> tuple[str, bytes, int] | None:
        """Anota a exportação e devolve o que foi configurado (ou levanta)."""
        return self._note("export_csv", origin)

    def export_tsv(self) -> str | None:
        """Devolve o texto tabulado configurado."""
        return self._note("export_tsv")

    def insert_selected(self, rev: int, *, origin: str = "", interactive: bool = False) -> str:
        """Anota a inclusão na planilha."""
        return str(self._note("insert_selected", rev, origin=origin, interactive=interactive))

    def dismiss_notice(self) -> str:
        """Anota o pedido de dispensar o aviso."""
        return str(self._note("dismiss_notice"))

    def snapshot(self) -> dict[str, Any]:
        """Devolve uma cópia do retrato da varredura."""
        return copy.deepcopy(self.scan)

    def rows(self) -> list[dict[str, Any]]:
        """Devolve as linhas da tabela."""
        return copy.deepcopy(self.table)

    def columns(self) -> list[dict[str, Any]]:
        """Devolve as 9 colunas, com a ordem configurada em `sorted` (chave -> ascending|descending)."""
        views = []
        for key, title in COLUMNS:
            sort = self.sorted.get(key, "")
            arrow = {"ascending": " ▲", "descending": " ▼"}.get(sort, "")
            views.append({"key": key, "title": title, "sort": sort, "arrow": arrow})
        return views

    def is_busy(self) -> bool:
        """Diz se há varredura ou inclusão."""
        return bool(self.scan.get("busy"))

    def join(self, timeout: float | None = None) -> bool:
        """Não há thread: sempre terminou."""
        return True


class FakeSettings(Recorder):
    """Dublê do SettingsService; o retrato acompanha a configuração viva do dublê do runtime."""

    defaults = {name: "saved" for name in ("set_processar_logado", "set_scheduler_enabled", "save_scheduler")}
    defaults |= {
        name: "saved" for name in ("save_times_on_start", "set_debug", "set_language", "set_ui_scale")
    }
    defaults |= {name: "saved" for name in ("set_lan", "set_password_hash", "clear_password", "set_https")}
    defaults |= {"set_log_level": "saved", "reset_log_level": "saved", "open_data_folder": "ok"}
    defaults |= {"tls_files": None}
    defaults |= {"import_from_bufalos": {"code": "imported", "copied": ["config.ini"], "detail": ""}}

    def __init__(self, store: Any = None, config_file: Path | None = None) -> None:
        """Guarda de onde ler a configuração viva e o caminho do config.ini (para config_exists)."""
        super().__init__()
        self.store = store
        self.config_file = config_file
        self.extra: dict[str, Any] = {}
        self.attached = False

    def snapshot(self) -> dict[str, Any]:
        """Devolve o retrato com todas as chaves; as da web vêm da configuração viva."""
        data = copy.deepcopy(SETTINGS_DEFAULTS)
        if self.config_file is not None:
            data["config_exists"] = self.config_file.is_file()
        if self.store is not None:
            data.update(live_keys(self.store.current()))
        data.update(copy.deepcopy(self.extra))
        return data

    def set_processar_logado(self, enabled: bool, origin: str = "") -> str:
        """Anota a troca do Processar Logado."""
        return str(self._note("set_processar_logado", enabled, origin))

    def set_scheduler_enabled(self, enabled: bool, origin: str = "") -> str:
        """Anota a troca do agendador."""
        return str(self._note("set_scheduler_enabled", enabled, origin))

    def save_scheduler(self, enabled: bool, start: str, end: str, origin: str = "") -> str:
        """Anota o horário salvo."""
        return str(self._note("save_scheduler", enabled, start, end, origin))

    def save_times_on_start(self, enabled: bool, start: str, end: str) -> str:
        """Anota o horário salvo ao iniciar."""
        return str(self._note("save_times_on_start", enabled, start, end))

    def set_debug(self, enabled: bool, origin: str = "") -> str:
        """Anota a troca do debug."""
        return str(self._note("set_debug", enabled, origin))

    def set_language(self, language: str, origin: str = "") -> str:
        """Anota a troca do idioma padrão."""
        return str(self._note("set_language", language, origin))

    def set_ui_scale(self, scale: int, origin: str = "") -> str:
        """Anota a troca do tamanho."""
        return str(self._note("set_ui_scale", scale, origin))

    def set_lan(self, access: bool, allow_control: bool, origin: str = "") -> str:
        """Anota a troca da rede."""
        return str(self._note("set_lan", access, allow_control, origin))

    def set_password_hash(self, hashed: str, origin: str = "") -> str:
        """Anota a senha nova (só o hash chega aqui)."""
        return str(self._note("set_password_hash", hashed, origin))

    def clear_password(self, origin: str = "") -> str:
        """Anota a remoção da senha."""
        return str(self._note("clear_password", origin))

    def set_https(self, enabled: bool, origin: str = "") -> str:
        """Anota a troca do HTTPS."""
        return str(self._note("set_https", enabled, origin))

    def set_log_level(
        self, destination: str, level: str, persist: bool = False, origin: str = "", revert_minutes: int = 0
    ) -> str:
        """Anota a troca do nível de log (com o prazo de volta, quando houver)."""
        if revert_minutes:
            return str(self._note("set_log_level", destination, level, persist, origin, revert_minutes))
        return str(self._note("set_log_level", destination, level, persist, origin))

    def reset_log_level(self, destination: str, origin: str = "") -> str:
        """Anota o pedido de voltar o destino ao padrão."""
        return str(self._note("reset_log_level", destination, origin))

    def open_data_folder(self, origin: str = "") -> str:
        """Anota o pedido de abrir a pasta de dados."""
        return str(self._note("open_data_folder", origin))

    def import_from_bufalos(self, source: str, origin: str = "") -> dict[str, Any]:
        """Anota a importação e devolve o resultado configurado."""
        return dict(self._note("import_from_bufalos", source, origin))

    def tls_files(self) -> Any:
        """Devolve o certificado configurado (None = sem HTTPS)."""
        return self._note("tls_files")

    def attach(self) -> None:
        """Marca que passou a acompanhar a configuração."""
        self.attached = True

    def detach(self) -> None:
        """Marca que deixou de acompanhar a configuração."""
        self.attached = False

    def publish(self) -> None:
        """Anota o pedido de publicar o retrato."""
        self._note("publish")


def live_keys(settings: Any) -> dict[str, Any]:
    """Copia da configuração viva do dublê as chaves do retrato que a web também lê do store."""
    return {
        "debug": bool(settings.debug),
        "language": settings.web_language,
        "ui_scale": settings.web_ui_scale,
        "port": settings.web_port,
        "lan_access": bool(settings.web_lan_access),
        "lan_allow_control": bool(settings.web_lan_allow_control),
        "password_set": bool(settings.web_password_hash),
        "https": bool(settings.web_https),
    }


class FakeMonitor(Recorder):
    """Dublê do MonitorService."""

    def __init__(self) -> None:
        """Começa com o retrato de antes do primeiro comando."""
        super().__init__()
        self.data: dict[str, Any] = copy.deepcopy(MONITOR_DEFAULTS)
        self.link: dict[str, Any] = copy.deepcopy(CONNECTION_DEFAULTS)

    def snapshot(self) -> dict[str, Any]:
        """Devolve o retrato do Monitor P5."""
        self.calls.append(("snapshot", (), {}))
        return copy.deepcopy(self.data)

    def connection(self) -> dict[str, Any]:
        """Devolve o resumo da conexão."""
        return copy.deepcopy(self.link)


class FakeLogs(Recorder):
    """Dublê do LogService; o .zip de suporte é gravado de verdade na pasta informada."""

    def __init__(self, folder: Path | None = None) -> None:
        """Guarda onde gravar o .zip e começa com um histórico vazio."""
        super().__init__()
        self.folder = folder
        self.file_list: list[dict[str, Any]] = [{"index": 0, "name": "ingest.log", "size": 0, "modified": ""}]
        self.page: dict[str, Any] = {"lines": [], "page": 1, "pages": 1, "total": 0}
        self.text = "linha 1 do log\nlinha 2 do log\n"

    def files(self) -> list[dict[str, Any]]:
        """Devolve os arquivos de log (só nomes)."""
        return copy.deepcopy(self.file_list)

    def history(self, file_index: int = 0, level: str = "", query: str = "", page: int = 1) -> dict[str, Any]:
        """Anota o pedido e devolve a página configurada com os filtros que valeram."""
        self.calls.append(("history", (file_index, level, query, page), {}))
        data = copy.deepcopy(self.page)
        return {"file_index": file_index, "level": level, "query": query, **data}

    def full_text(self, file_index: int = 0) -> str:
        """Anota o pedido e devolve o texto configurado do log inteiro."""
        self.calls.append(("full_text", (file_index,), {}))
        return self.text

    def support_zip(self, origin: str = "") -> tuple[str, Path]:
        """Grava um .zip mínimo e devolve (nome sugerido, arquivo)."""
        self.calls.append(("support_zip", (origin,), {}))
        folder = self.folder or Path(".")
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "storio-archiver-suporte-20260101-120000.zip"
        path.write_bytes(b"PK\x05\x06" + bytes(18))
        return path.name, path


class FakeWatch:
    """Dublê do SheetWatch: só o valor da última leitura."""

    def __init__(self) -> None:
        """Começa sem leitura feita."""
        self.value: bool | None = None

    def note(self, read_only: bool, source: str) -> None:
        """Guarda o valor visto."""
        self.value = read_only

    def read_only(self) -> bool | None:
        """Devolve o valor visto (None = ainda não leu)."""
        return self.value

    def snapshot(self) -> dict[str, Any]:
        """Devolve o retrato do aviso."""
        return {"read_only": self.value, "source": "", "seen_at": ""}

    def set_listener(self, on_change: Any) -> None:
        """Aceita o ouvinte e não faz nada com ele."""


class FakeServices:
    """Dublê de services.hub.Services com os mesmos campos e métodos."""

    def __init__(
        self,
        mode: str = "window",
        store: Any = None,
        config_file: Path | None = None,
        folder: Path | None = None,
    ) -> None:
        """Monta as cinco partes, o aviso da planilha e o pedido de encerramento."""
        self.runtime: Any = None
        self.mode = mode
        self.archive = FakeArchive()
        self.scan = FakeScan()
        self.settings = FakeSettings(store, config_file)
        self.monitor = FakeMonitor()
        self.logs = FakeLogs(folder)
        self.watch = FakeWatch()
        self.quit = StopToken()
        self.listeners: list[dict[str, Any]] = []
        self.published = 0
        self.closed = False
        self.fail_parts: set[str] = set()
        self._schedule: ScheduleService | None = None

    @property
    def schedule(self) -> ScheduleService:
        """O ScheduleService de verdade, sobre os dublês do fluxo, das configurações e do aviso."""
        if self._schedule is None:
            self._schedule = ScheduleService(self.runtime, self.archive, self.settings, self.watch)
        return self._schedule

    def snapshot(self) -> dict[str, Any]:
        """Devolve o retrato único, como Services.snapshot(); parte em `fail_parts` vira o padrão."""
        parts = {
            "flow": self.archive.snapshot,
            "scan": self.scan.snapshot,
            "settings": self.settings.snapshot,
            "connection": self.monitor.connection,
        }
        data = {name: DEFAULTS[name]() if name in self.fail_parts else read() for name, read in parts.items()}
        now = self.runtime.clock.now() if self.runtime is not None else NOON
        data["schedule"] = schedule_status(data["flow"], data["settings"], now)
        data["warnings"] = self._warnings(data["flow"], data["settings"])
        data["listeners"] = [dict(item) for item in self.listeners]
        data["degraded"] = [name for name in parts if name in self.fail_parts]
        return data

    def warnings(self) -> dict[str, Any]:
        """Devolve os quatro avisos."""
        return self._warnings(self.archive.snapshot(), self.settings.snapshot())

    def _warnings(self, flow: dict[str, Any], settings: dict[str, Any]) -> dict[str, Any]:
        """Monta os avisos a partir dos retratos."""
        return {
            "pend01": True,
            "pend02": bool(flow.get("inferred_jobs")),
            "pend03": self.watch.read_only(),
            "config_missing": not settings.get("config_exists"),
        }

    def publish_warnings(self) -> None:
        """Conta as publicações pedidas."""
        self.published += 1

    def set_listeners(self, listeners: list[dict[str, Any]]) -> None:
        """Guarda as escutas informadas."""
        self.listeners = [dict(item) for item in listeners]

    def interactive(self, is_local: bool) -> bool:
        """Só a janela local pode abrir o consentimento do Google."""
        return bool(is_local and self.mode == "window")

    def shutdown(self, timeout: float = 5.0) -> None:
        """Marca o encerramento."""
        self.closed = True


def carregar_retrato(services: FakeServices, app: dict[str, Any]) -> None:
    """Põe no dublê um retrato inteiro (ex.: estados_exemplo.retrato): fluxo, varredura e avisos."""
    services.archive.flow = copy.deepcopy(app["flow"])
    services.scan.scan = copy.deepcopy(app["scan"])
    services.settings.extra.update(copy.deepcopy(app["settings"]))
    services.monitor.link = copy.deepcopy(app["connection"])
    services.watch.value = app["warnings"].get("pend03")
    services.fail_parts = set(app.get("degraded") or [])

"""Estado do momento: o que /api/state devolve e os dados que as páginas leem ao abrir."""

from __future__ import annotations

from typing import Any

from storio_archiver.web.i18n import N_
from storio_archiver.web.runtime import RuntimeLike
from storio_archiver.web.security import Access
from storio_archiver.web.sse import cursor_seq
from storio_archiver.web.state_texts import with_texts

LOG_LEVELS = ("TRACE", "DEBUG", "INFO", "SUCCESS", "WARNING", "ERROR", "CRITICAL")
PAGE_ROWS = 500


def app_snapshot(runtime: RuntimeLike) -> dict[str, Any]:
    """Devolve o retrato único dos serviços ({} enquanto eles ainda não foram montados)."""
    services = getattr(runtime, "services", None)
    return services.snapshot() if services is not None else {}


def page_snapshot(runtime: RuntimeLike) -> tuple[str, dict[str, Any]]:
    """Lê o cursor e depois o retrato, nessa ordem (o cliente retoma do cursor sem perder nada)."""
    cursor = runtime.bus.cursor()
    return cursor, app_snapshot(runtime)


def build_state(runtime: RuntimeLike, access: Access) -> dict[str, Any]:
    """Monta o JSON de /api/state: versão, cursor, hora, o que este acesso pode e o retrato."""
    settings = runtime.store.current()
    cursor = runtime.bus.cursor()
    return {
        "version": runtime.version,
        "boot_id": runtime.bus.boot_id,
        "cursor": cursor,
        "mode": runtime.mode,
        "role": access.role,
        "can_control": access.can_control,
        "language": access.lang,
        "now": runtime.clock.now().isoformat(timespec="seconds"),
        "debug": bool(settings.debug),
        "config_exists": runtime.paths.config_file.is_file(),
        "app": with_texts(app_snapshot(runtime)),
    }


def lan_label(settings: Any) -> str:
    """Descreve em português (chave de tradução) como está o acesso pela rede."""
    if not settings.web_lan_access:
        return N_("Desligado")
    if settings.web_lan_allow_control:
        return N_("Ligado, com controle")
    return N_("Ligado, somente acompanhar")


def log_level(value: object) -> str:
    """Normaliza o nível de uma linha de log; desconhecido vira INFO."""
    name = str(value or "").upper()
    return name if name in LOG_LEVELS else "INFO"


def console_lines(runtime: RuntimeLike, cursor: str) -> list[dict[str, str]]:
    """Devolve as linhas do console da execução atual publicadas até o cursor da página."""
    upto = cursor_seq(cursor)
    lines = []
    for item in runtime.services.archive.console_lines():
        if int(item.get("seq", 0)) <= upto:
            lines.append({"line": str(item.get("line", "")), "level": log_level(item.get("level"))})
    return lines


def device_context(runtime: RuntimeLike) -> dict[str, Any]:
    """Monta os caminhos deste aparelho (só o papel local os vê)."""
    return {
        "pasta_dados": str(runtime.paths.data_dir),
        "pasta_logs": str(runtime.paths.logs_dir),
        "arquivo_config": str(runtime.paths.config_file),
        "boot_id": runtime.bus.boot_id,
    }


def as_int(value: str, default: int | None = None) -> int | None:
    """Lê um inteiro de um campo de formulário; vazio ou torto devolve o padrão."""
    text = (value or "").strip()
    if text.lstrip("-").isdigit() and len(text) <= 12:
        return int(text)
    return default


def page_slice(total: int, page: int, size: int = PAGE_ROWS) -> tuple[int, int, int]:
    """Devolve (página válida, total de páginas, início da fatia) para uma lista paginada."""
    pages = max(1, (total + size - 1) // size)
    current = min(max(1, page), pages)
    return current, pages, (current - 1) * size

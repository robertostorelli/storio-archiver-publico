"""Formato do que o serviço de varredura recebe (runtime, fábricas, aviso da planilha) e as chamadas dele.

As funções daqui são as que a thread da varredura e a da inclusão executam: ficam no nível do módulo para
serem entregues a `run_scan` por `functools.partial`, sem função aninhada.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol

from storio_archiver.config.model import Settings
from storio_archiver.config.store import ConfigStore
from storio_archiver.core.clock import Clock
from storio_archiver.core.events import EventBus
from storio_archiver.logs.api import get_logger
from storio_archiver.scanner.runner import EVENT_ERROR

LOG_AREA = "services"
SOURCE_SCAN = "varredura"


class SheetNoteLike(Protocol):
    """Quem guarda o último estado visto da planilha (services.sheet_watch.SheetWatch atende)."""

    def note(self, read_only: bool, source: str) -> None:
        """Anota se a última leitura da planilha veio em somente leitura."""
        ...


class RedactorLike(Protocol):
    """O mascarador de segredos (config.redaction.Redactor atende)."""

    def redact(self, text: str) -> str:
        """Devolve o texto com os segredos mascarados."""
        ...


class ServiceRuntime(Protocol):
    """O runtime do app como a varredura o enxerga (app.bootstrap.Runtime atende)."""

    store: ConfigStore
    bus: EventBus
    clock: Clock
    redactor: RedactorLike


class FactoriesLike(Protocol):
    """As fábricas do app como a varredura as enxerga (app.factories.AppFactories atende)."""

    def reader_factory(self, settings: Settings) -> Any:
        """Cria o leitor da planilha com a configuração dada."""
        ...

    def writer_factory(self, p5_config: dict[str, Any], dry_run: bool) -> Any:
        """Cria um cliente P5 novo."""
        ...

    def scanner(self, writer: Any, dry_run: bool) -> Any:
        """Cria a varredura com o cliente P5 dado."""
        ...

    def non_interactive(self) -> FactoriesLike:
        """Devolve as mesmas fábricas sem permissão para abrir o OAuth no navegador."""
        ...


def note_sheet(watch: SheetNoteLike | None, reader: Any) -> None:
    """Avisa quem acompanha a planilha (PEND-03) depois de uma leitura que devolveu dados; nunca levanta."""
    if watch is None:
        return
    try:
        watch.note(bool(getattr(reader, "read_only", False)), SOURCE_SCAN)
    except Exception as exc:
        dev = f"erro={type(exc).__name__}: {exc}"
        get_logger(LOG_AREA).warning(
            "Não foi possível anotar o estado da planilha.", dev, code="SVC-SCAN-WATCH-FAIL"
        )


def read_sheet(factories: FactoriesLike, settings: Settings, watch: SheetNoteLike | None) -> Any:
    """Cria o leitor, lê a planilha (gui.py:699-704) e só avisa o estado dela se a leitura trouxe dados."""
    reader = factories.reader_factory(settings)
    data = reader.read_data()
    if data is not None:
        note_sheet(watch, reader)
    return data


def new_writer(factories: FactoriesLike, settings: Settings) -> Any:
    """Cria o cliente P5 da varredura com dry_run=False, como a tela do legado (gui.py:706-722)."""
    return factories.writer_factory(settings.p5_config(), False)


def insert_payload(success: Any, count: Any, msg: Any) -> dict[str, Any]:
    """Monta as três chaves do INSERT_COMPLETE do legado (gui.py:768-770)."""
    return {"success": success, "count": count, "msg": msg}


def mask(redactor: RedactorLike, text: Any) -> Any:
    """Mascara segredos (ID da planilha, senhas) de um texto que vai para a tela; o que não é texto passa."""
    return redactor.redact(text) if isinstance(text, str) else text


def masked_event(redactor: RedactorLike, event_type: str, data: dict[str, Any]) -> dict[str, Any]:
    """Devolve o evento com o erro mascarado (SCAN_ERROR); os outros passam sem cópia."""
    if event_type != EVENT_ERROR or "error" not in data:
        return data
    return {**data, "error": mask(redactor, data["error"])}


def masked_payload(redactor: RedactorLike, payload: dict[str, Any]) -> dict[str, Any]:
    """Devolve o INSERT_COMPLETE com a mensagem mascarada: ela vai para a tela e para a rede."""
    return {**payload, "msg": mask(redactor, payload.get("msg", ""))}


def log_insert_apply_fail(exc: BaseException) -> None:
    """Registra a falha ao aplicar o resultado da inclusão (a marca é solta mesmo assim)."""
    dev = f"exception={type(exc).__name__}: {exc}"
    get_logger(LOG_AREA).exception("A inclusão na planilha quebrou.", dev, code="SVC-INSERT-CRASH")


def append_rows(
    pick: Callable[[], FactoriesLike], store: ConfigStore, items: list[dict[str, Any]]
) -> dict[str, Any]:
    """Inclui as linhas na planilha e devolve o INSERT_COMPLETE; exceção vira falha (gui.py:760-770)."""
    log = get_logger(LOG_AREA)
    try:
        reader = pick().reader_factory(store.current())
        success, count, msg = reader.append_autologagem_rows(items)
    except Exception as e:
        log.exception(
            "A inclusão na planilha quebrou.", f"exception={e}", code="SVC-INSERT-CRASH", rows=len(items)
        )
        return insert_payload(False, 0, str(e))
    dev = f"sucesso={success}, incluidas={count}, pedidas={len(items)}"
    if success:
        log.success("Linhas incluídas na planilha.", dev, code="SVC-INSERT-DONE", rows=count)
    else:
        log.warning("A planilha recusou a inclusão.", dev, code="SVC-INSERT-FAIL", rows=len(items))
    return insert_payload(success, count, msg)

"""Testes do aviso de fita: o P5 pede fita ("Volumes required") e o monitor avisa log e tela."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from storio_archiver.p5.ops import monitor, tape_wait
from storio_archiver.p5.ops.monitor import MonitorRun

REQUEST = (
    "Mounting pool archive-manual for writing  Volumes required in pool archive-manual -> next check at 14:51"
)
INVENTORY = (
    "sg1: taking inventory sg1: found volume 10180 (archive-manual.0125) from Mon May 18 14:45:19 -03 2026"
)
LABEL = "sg1: taking inventory sg1: position to label"
BUSY = (
    "Mounting pool archive-manual for writing all streams and/or drives currently in use "
    "Cannot obtain stream to mount pool archive-manual -> next check at 16:15"
)
LOADING = (
    "Mounting pool archive-manual for writing Volume archive-manual.0133/10188 is being loaded into drive sg1"
)
SAVING = "Connected to host 'localhost'  Save progress in   drive (sg1) - volume (archive-manual.0133/10188)"


class FakeLog:
    """Guarda as linhas registradas como (nível, código, mensagem)."""

    def __init__(self) -> None:
        """Começa sem linhas."""
        self.lines: list[tuple[str, str, str]] = []

    def inherited(self, level: str, msg: str, dev: str = "", *, code: str = "", **fields: Any) -> None:
        """Registra uma linha herdada do legado."""
        self.lines.append((level, code, msg))

    def extra(self, level: str, msg: str, dev: str = "", *, code: str = "", **fields: Any) -> None:
        """Registra uma linha nova."""
        self.lines.append((level, code, msg))

    def codes(self) -> list[str]:
        """Devolve só os códigos, na ordem."""
        return [code for _, code, _ in self.lines]


class FakeClock:
    """Relógio parado que o teste avança na mão."""

    def __init__(self) -> None:
        """Começa no instante 1000."""
        self.now = 1000.0

    def time(self) -> float:
        """Devolve o instante atual."""
        return self.now

    def sleep(self, seconds: float) -> None:
        """Avança o relógio."""
        self.now += seconds


def _ctx(outputs: list[str]) -> Any:
    """Monta um contexto falso que devolve as saídas do P5 na ordem."""
    replies = iter(outputs)
    tracker = SimpleNamespace(update_job=lambda *args: None)
    return SimpleNamespace(
        config={},
        dry_run=False,
        clock=FakeClock(),
        tracker=tracker,
        log=FakeLog(),
        run=lambda commands: (True, next(replies)),
        set_job_state=lambda state: None,
    )


def _run(ctx: Any, payloads: list[dict[str, Any]]) -> MonitorRun:
    """Cria o estado do monitor de um job de 69 GB."""
    return MonitorRun("12144", 69 * 1024**3, 100, 120.0, 0.05, payloads.append, ctx.clock.time())


def _line(report: str, status: str = "running") -> str:
    """Saída do P5 com a linha P5_MON como a do P5 real (KB e arquivos vazios)."""
    return f"P5_MON|{status}|||{report}\n"


def _poll(reports: list[str]) -> tuple[Any, list[dict[str, Any]]]:
    """Roda um ciclo do monitor por relatório, 5 s entre eles."""
    ctx = _ctx([_line(report) for report in reports])
    payloads: list[dict[str, Any]] = []
    run = _run(ctx, payloads)
    for _ in reports:
        monitor._poll_once(ctx, run)
        ctx.clock.sleep(5)
    return ctx, payloads


def test_read_report_classifies_each_p5_message() -> None:
    """Cada mensagem real do P5 vira pedido de fita, drive ocupado, escrita ou neutra."""
    assert tape_wait.read_report(REQUEST) == tape_wait.Reading("tape", "archive-manual", "", "")
    assert tape_wait.read_report(BUSY).kind == "drive"
    assert tape_wait.read_report(BUSY).pool == "archive-manual"
    found = tape_wait.read_report(INVENTORY)
    assert (found.kind, found.drive, found.volume) == ("neutral", "sg1", "10180 (archive-manual.0125)")
    assert tape_wait.read_report(LABEL).kind == "neutral"
    assert tape_wait.read_report(LOADING).kind == "neutral"
    assert tape_wait.read_report(SAVING).kind == "writing"


def test_wait_survives_inventory_lines_and_reminds_every_10_min() -> None:
    """O P5 alterna pedido e checagem a cada 5 min: o aviso não liga e desliga, só lembra a cada 10 min."""
    cycle = [LABEL, INVENTORY, REQUEST] + [REQUEST] * 57  # 5 min por volta, como no P5 real
    ctx, payloads = _poll([INVENTORY] + cycle * 3)
    codes = ctx.log.codes()
    assert codes.count("P5-MON-TAPE-WAIT") == 2
    assert "P5-MON-TAPE-OK" not in codes
    assert payloads[-1]["tape_wait"] == {
        "kind": "tape",
        "pool": "archive-manual",
        "drive": "sg1",
        "volume": "10180 (archive-manual.0125)",
        "minutes": 14,
    }


def test_drive_busy_warns_at_once_then_writing_ends_the_wait() -> None:
    """Trocar de "sem fita" para "drive ocupado" avisa na hora; gravar encerra a espera."""
    ctx, payloads = _poll([REQUEST, INVENTORY, BUSY, LOADING, SAVING])
    codes = ctx.log.codes()
    assert codes.count("P5-MON-TAPE-WAIT") == 1
    assert codes.count("P5-MON-DRIVE-BUSY") == 1
    assert payloads[3]["tape_wait"]["kind"] == "drive"
    assert "P5-MON-TAPE-OK" in codes
    assert "tape_wait" not in payloads[-1]


def test_completed_job_ends_the_wait() -> None:
    """Job concluído encerra a espera mesmo sem linha de escrita."""
    ctx = _ctx([_line(REQUEST), _line("<empty>", "completed")])
    payloads: list[dict[str, Any]] = []
    run = _run(ctx, payloads)
    monitor._poll_once(ctx, run)
    monitor._poll_once(ctx, run)
    assert "P5-MON-TAPE-OK" in ctx.log.codes()
    assert "tape_wait" not in payloads[-1]


def test_payload_keeps_legacy_keys_without_request() -> None:
    """Sem espera o progresso tem só as chaves do legado."""
    ctx, payloads = _poll(["Connected to host 'localhost'", SAVING])
    assert list(payloads[-1]) == ["job_id", "status", "pct", "elapsed", "eta", "speed"]
    assert "P5-MON-TAPE-WAIT" not in ctx.log.codes()

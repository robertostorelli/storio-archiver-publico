"""Testes do aviso de fita: o P5 pede fita ("Volumes required") e o monitor avisa log e tela."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from storio_archiver.p5.ops import monitor, tape_wait
from storio_archiver.p5.ops.monitor import MonitorRun

REPORT = (
    "Mounting pool archive-manual for writing / "
    "Volumes required in pool archive-manual -> next check at 15:40 "
    "sg1: taking inventory sg1: found volume 10180 (archive-manual.0125) from Mon May 18"
)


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


def _line(kb: int, report: str = REPORT) -> str:
    """Saída do P5 com a linha P5_MON de um job gravando."""
    return f"P5_MON|running|{kb}|0|{report}\n"


def test_find_request_reads_pool_drive_and_volume() -> None:
    """O pedido traz o pool, o drive e a fita que está no drive."""
    found = tape_wait.find_request(REPORT)
    assert found == tape_wait.TapeRequest("archive-manual", "sg1", "10180 (archive-manual.0125)", 1)


def test_find_request_without_request_or_volume() -> None:
    """Sem "Volumes required" não há pedido; sem inventário, drive e fita ficam "?"."""
    assert tape_wait.find_request("Writing 10 files") is None
    found = tape_wait.find_request("Volumes required in pool meu pool")
    assert found is not None
    assert (found.pool, found.drive, found.volume) == ("meu pool", "?", "?")


def test_monitor_warns_once_reminds_and_reports_recovery() -> None:
    """Avisa ao começar, lembra a cada 10 min, e registra quando a gravação volta."""
    outputs = [_line(0)] * 121 + [_line(2048)]
    ctx = _ctx(outputs)
    payloads: list[dict[str, Any]] = []
    run = _run(ctx, payloads)
    for _ in range(121):
        monitor._poll_once(ctx, run)
        ctx.clock.sleep(5)
    assert ctx.log.codes().count("P5-MON-TAPE-WAIT") == 2
    assert payloads[-1]["tape_wait"] == {
        "pool": "archive-manual",
        "drive": "sg1",
        "volume": "10180 (archive-manual.0125)",
        "minutes": 10,
    }
    monitor._poll_once(ctx, run)
    assert "P5-MON-TAPE-OK" in ctx.log.codes()
    assert "tape_wait" not in payloads[-1]


def test_old_request_in_report_does_not_return_while_writing() -> None:
    """Depois de atendido, o mesmo pedido que ficou no relatório não volta a acusar espera."""
    ctx = _ctx([_line(0), _line(2048), _line(2048), _line(4096)])
    payloads: list[dict[str, Any]] = []
    run = _run(ctx, payloads)
    for _ in range(4):
        monitor._poll_once(ctx, run)
    assert ctx.log.codes().count("P5-MON-TAPE-WAIT") == 1
    assert all("tape_wait" not in data for data in payloads[1:])


def test_payload_keeps_legacy_keys_without_request() -> None:
    """Sem pedido de fita o progresso tem só as chaves do legado."""
    ctx = _ctx([_line(1024, "Writing"), _line(2048, "Writing")])
    payloads: list[dict[str, Any]] = []
    run = _run(ctx, payloads)
    monitor._poll_once(ctx, run)
    monitor._poll_once(ctx, run)
    assert list(payloads[-1]) == ["job_id", "status", "pct", "elapsed", "eta", "speed"]
    assert "P5-MON-TAPE-WAIT" not in ctx.log.codes()

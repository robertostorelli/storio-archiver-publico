"""Testes do console da execução atual e do aviso de planilha em somente leitura (PEND-03)."""

from __future__ import annotations

import threading
from datetime import datetime
from typing import Any

from services_support import log_line

from storio_archiver.core.clock import FakeClock
from storio_archiver.core.events import EventBus
from storio_archiver.services.console import CONSOLE_LIMIT, RunConsole
from storio_archiver.services.sheet_watch import SheetWatch


def test_console_guarda_a_execucao_atual_e_limita_a_2000() -> None:
    bus = EventBus(FakeClock())
    console = RunConsole(bus)
    assert CONSOLE_LIMIT == 2000 and console.lines() == [] and console.start_seq() == 0
    console.attach()
    first = log_line(bus, "28-11-2026 - 21-00-05 -> [INFO] antes do início | [DEV: ...]", "info")
    assert console.lines() == [
        {
            "seq": first.seq,
            "line": "28-11-2026 - 21-00-05 -> [INFO] antes do início | [DEV: ...]",
            "level": "INFO",
        }
    ]
    for number in range(2100):
        log_line(bus, f"linha {number}", "SUCCESS" if number % 2 else "warning")
    lines = console.lines()
    assert len(lines) == 2000
    assert [line["line"] for line in (lines[0], lines[-1])] == ["linha 100", "linha 2099"]
    assert {line["level"] for line in lines} == {"SUCCESS", "WARNING"}
    assert [line["seq"] for line in lines] == sorted(line["seq"] for line in lines)
    cleared_at = console.clear()  # o início de uma execução
    assert console.lines() == [] and cleared_at == lines[-1]["seq"] == console.start_seq()
    after = log_line(bus, "linha da execução nova")
    assert console.lines() == [{"seq": after.seq, "line": "linha da execução nova", "level": "INFO"}]
    assert after.seq > console.start_seq()


def test_console_so_guarda_linhas_de_log() -> None:
    bus = EventBus(FakeClock())
    console = RunConsole(bus, limit=3)
    console.attach()
    bus.publish("FLOW", {"event": "START", "flow": {}})
    bus.publish("TICK", {"now": "x"}, "tick")
    bus.publish("OUTRO", {"line": "não é linha de log"}, "log")
    bus.publish("LOG_LINE", {"line": "tópico errado"}, "state")
    assert console.lines() == []
    bus.publish("LOG_LINE", {"level": None}, "log")  # payload incompleto não quebra
    assert console.lines()[0]["line"] == "" and console.lines()[0]["level"] == "INFO"
    for number in range(5):
        log_line(bus, f"linha {number}")
    assert [line["line"] for line in console.lines()] == ["linha 2", "linha 3", "linha 4"]


def test_console_nao_assina_no_init_e_assina_uma_vez() -> None:
    bus = EventBus(FakeClock())
    console = RunConsole(bus)
    log_line(bus, "sem assinatura")
    assert console.lines() == []
    console.attach()
    console.attach()
    log_line(bus, "uma vez")
    assert [line["line"] for line in console.lines()] == ["uma vez"]
    console.detach()
    console.detach()
    log_line(bus, "depois de soltar")
    assert [line["line"] for line in console.lines()] == ["uma vez"]
    console.attach()
    log_line(bus, "de volta")
    assert [line["line"] for line in console.lines()] == ["uma vez", "de volta"]


def test_console_devolve_copias() -> None:
    bus = EventBus(FakeClock())
    console = RunConsole(bus)
    console.attach()
    log_line(bus, "original")
    console.lines()[0]["line"] = "mexida"
    assert console.lines()[0]["line"] == "original"


def test_console_nunca_levanta_e_nao_conta_erro_no_barramento() -> None:
    bus = EventBus(FakeClock())
    console = RunConsole(bus)
    console.attach()
    bus.publish("LOG_LINE", {"line": object(), "level": 7}, "log")
    console._on_event(None)  # type: ignore[arg-type]  # chamada torta: é engolida
    assert bus.dropped_errors == 0 and len(console.lines()) == 1


def test_console_com_varias_threads_gravando_e_limpando() -> None:
    bus = EventBus(FakeClock())
    console = RunConsole(bus, limit=50)
    console.attach()
    errors: list[BaseException] = []

    def write() -> None:
        try:
            for number in range(300):
                log_line(bus, f"linha {number}")
        except BaseException as exc:  # pragma: no cover - só em caso de falha
            errors.append(exc)

    def clear() -> None:
        try:
            for _ in range(100):
                start = console.clear()
                assert all(line["seq"] > start for line in console.lines())
        except BaseException as exc:  # pragma: no cover - só em caso de falha
            errors.append(exc)

    threads = [threading.Thread(target=write) for _ in range(4)] + [threading.Thread(target=clear)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
    assert not errors and len(console.lines()) <= 50
    seqs = [line["seq"] for line in console.lines()]
    assert all(seq > console.start_seq() for seq in seqs) and len(set(seqs)) == len(seqs)


# ------------------------------------------------------------------------------------ SheetWatch


def test_aviso_de_somente_leitura_guarda_o_ultimo_valor() -> None:
    clock = FakeClock(datetime(2026, 11, 28, 21, 0, 7))
    watch = SheetWatch(clock)
    assert watch.read_only() is None
    assert watch.snapshot() == {"read_only": None, "source": "", "seen_at": ""}
    watch.note(True, "fluxo")
    assert watch.read_only() is True
    assert watch.snapshot() == {"read_only": True, "source": "fluxo", "seen_at": "2026-11-28T21:00:07"}
    clock.advance(60)
    watch.note(False, "varredura")
    assert watch.snapshot() == {"read_only": False, "source": "varredura", "seen_at": "2026-11-28T21:01:07"}


def test_ouvinte_so_e_chamado_quando_o_valor_muda_e_fora_da_trava() -> None:
    watch = SheetWatch(FakeClock())
    seen: list[Any] = []
    watch.set_listener(
        lambda: seen.append(watch.snapshot()["read_only"])
    )  # lê o watch: prova "fora da trava"
    watch.note(False, "fluxo")  # de None para False também é mudança
    watch.note(False, "varredura")
    watch.note(True, "fluxo")
    watch.note(True, "fluxo")
    watch.note(False, "fluxo")
    assert seen == [False, True, False]
    assert watch.snapshot()["source"] == "fluxo"


def test_erro_do_ouvinte_e_engolido() -> None:
    watch = SheetWatch(FakeClock())

    def broken() -> None:
        raise RuntimeError("tela quebrada")

    watch.set_listener(broken)
    watch.note(True, "fluxo")
    assert watch.read_only() is True
    watch.note(1, "fluxo")  # type: ignore[arg-type]  # valor "verdadeiro" vira True, sem mudança
    assert watch.read_only() is True

"""ScheduleService: publica SCHEDULE ao vivo, arma, cancela antes de desligar e registra cada decisão."""

from __future__ import annotations

import logging
from datetime import datetime
from types import SimpleNamespace
from typing import Any

import pytest

from storio_archiver.core.clock import FakeClock
from storio_archiver.core.events import EventBus
from storio_archiver.services.schedule_service import ScheduleRequest, ScheduleService, worst_code
from storio_archiver.web.state_texts import event_with_texts


class Flow:
    """Dublê do ArchiveService: retrato ajustável e as chamadas em ordem."""

    def __init__(self, log: list[str]) -> None:
        """Começa ocioso."""
        self.flow: dict[str, Any] = {"busy": False, "phase": "idle", "item_active": False, "waiting": None}
        self.log = log
        self.code = "started"

    def snapshot(self) -> dict[str, Any]:
        """Retrato do fluxo."""
        return dict(self.flow)

    def start(self, mode: str, **options: Any) -> str:
        """Anota o início."""
        self.log.append(f"start:{mode}:{options['origin']}")
        return self.code

    def request_stop(self, origin: str = "") -> str:
        """Anota a parada."""
        self.log.append("stop")
        return "stopping"


class Config:
    """Dublê do SettingsService: guarda a caixa e a janela."""

    def __init__(self, log: list[str]) -> None:
        """Começa desligado, 21:00–06:00."""
        self.data = {"scheduler_enabled": False, "scheduler_start": "21:00", "scheduler_end": "06:00"}
        self.log = log

    def snapshot(self) -> dict[str, Any]:
        """Retrato das configurações."""
        return dict(self.data)

    def set_scheduler_enabled(self, enabled: bool, origin: str = "") -> str:
        """Troca a caixa."""
        self.log.append(f"enabled:{enabled}")
        self.data["scheduler_enabled"] = enabled
        return "saved"

    def save_scheduler(self, enabled: bool, start: str, end: str, origin: str = "") -> str:
        """Grava a janela."""
        self.data.update(scheduler_enabled=enabled, scheduler_start=start, scheduler_end=end)
        return "saved"


def codes(caplog: pytest.LogCaptureFixture) -> str:
    """Junta código e detalhe de cada registro capturado."""
    return " ".join(f"{getattr(r, 'code', '')} {getattr(r, 'dev', '')}" for r in caplog.records)


def make(read_only: bool | None = None) -> tuple[ScheduleService, SimpleNamespace, list[str]]:
    """Monta o serviço com barramento real e relógio às 12:00."""
    log: list[str] = []
    clock = FakeClock(datetime(2026, 12, 18, 12, 0))
    runtime = SimpleNamespace(clock=clock, bus=EventBus(clock))
    parts = SimpleNamespace(flow=Flow(log), config=Config(log), runtime=runtime)
    watch = SimpleNamespace(read_only=lambda: read_only)
    return ScheduleService(runtime, parts.flow, parts.config, watch), parts, log


def request(enabled: bool, choice: str = "salvar", confirmed: bool = False) -> ScheduleRequest:
    """Pedido da tela com a janela padrão."""
    return ScheduleRequest(enabled, "21:00", "06:00", choice, "janela", True, confirmed)


def test_publica_schedule_quando_fluxo_ou_configuracao_mudam() -> None:
    """FLOW e SETTINGS recalculam; SCHEDULE só sai quando o retrato muda; o evento ganha i18n."""
    service, parts, _log = make()
    service.attach()
    bus = parts.runtime.bus
    bus.publish("FLOW", {"flow": parts.flow.snapshot()})
    bus.publish("FLOW", {"flow": parts.flow.snapshot()})
    parts.config.data["scheduler_enabled"] = True
    bus.publish("SETTINGS", {"settings": parts.config.snapshot()})
    bus.publish("SCAN", {"scan": {}})
    events = [event for event in bus.since(None)[0] if event.type == "SCHEDULE"]
    assert [event.data["schedule"]["state"] for event in events] == ["off", "unarmed"]
    texts = event_with_texts(events[-1].to_dict())["data"]["schedule"]["i18n"]
    assert texts["text"] == [["schedule.text.unarmed", {}]]
    service.detach()
    service.detach()
    bus.publish("FLOW", {"flow": {}})
    assert len([e for e in bus.since(None)[0] if e.type == "SCHEDULE"]) == 2


def test_arma_so_com_confirmacao_e_registra(caplog: pytest.LogCaptureFixture) -> None:
    """Ligar sem confirmação pergunta; programar confirmado salva, inicia o live e registra SVC-SCHED-ARM."""
    service, parts, log = make()
    assert service.save(request(True)) == "ask_arm" and log == []
    with caplog.at_level(logging.DEBUG):
        assert service.save(request(True, "programar", True)) == "armed"
    assert log == ["enabled:True", "start:live:janela"]
    assert "SVC-SCHED-ARM" in codes(caplog) and "origem='janela'" in codes(caplog)
    parts.flow.code = "busy"
    parts.config.data["scheduler_enabled"] = False
    assert service.save(request(True, "programar", True)) == "busy"


def test_cancelar_para_antes_de_desligar(caplog: pytest.LogCaptureFixture) -> None:
    """Desligar na espera: pergunta; cancelar pede a parada antes de desligar a caixa (a espera não segue)."""
    service, parts, log = make()
    parts.config.data["scheduler_enabled"] = True
    parts.flow.flow.update(busy=True, phase="waiting", waiting={"variant": "outside"})
    assert service.save(request(False)) == "ask_disable" and log == []
    with caplog.at_level(logging.DEBUG):
        assert service.save(request(False, "cancelar_programacao")) == "cancelled"
    assert log == ["stop", "enabled:False"] and "SVC-SCHED-CANCEL" in codes(caplog)


def test_gravar_agora_com_e_sem_somente_leitura(caplog: pytest.LogCaptureFixture) -> None:
    """Gravar agora: só confirmado; com PEND-03 precisa do aviso extra; registra SVC-SCHED-RUN-NOW."""
    service, parts, log = make(read_only=True)
    parts.config.data["scheduler_enabled"] = True
    parts.flow.flow.update(busy=True, phase="waiting", waiting={"variant": "outside"})
    assert service.save(request(False, "gravar_agora")) == "ask_disable"
    assert service.save(request(False, "gravar_agora", True)) == "confirm_read_only" and log == []
    aware = ScheduleRequest(False, "21:00", "06:00", "gravar_agora", "janela", True, True, True)
    with caplog.at_level(logging.DEBUG):
        assert service.save(aware) == "run_now"
    assert log == ["enabled:False"] and "SVC-SCHED-RUN-NOW" in codes(caplog)


def test_so_salvar_parar_e_horario_invalido(caplog: pytest.LogCaptureFixture) -> None:
    """Só salvar registra SVC-SCHED-SAVE-ONLY; Parar na espera vira cancelado; horário torto não pergunta."""
    service, parts, log = make()
    with caplog.at_level(logging.DEBUG):
        assert service.save(request(True, "so_salvar")) == "saved_only"
    assert "SVC-SCHED-SAVE-ONLY" in codes(caplog) and log == ["enabled:True"]
    parts.flow.flow.update(busy=True, phase="waiting", waiting={"variant": "outside"})
    assert service.stop("janela") == "cancelled"
    parts.flow.flow.update(item_active=True, phase="running")
    assert service.stop("janela") == "stopping"
    bad = ScheduleRequest(True, "25:00", "", "salvar", "janela")
    assert service.save(bad) == "saved"  # o dublê não confere; o real devolve invalid sem perguntar


def test_pior_codigo() -> None:
    """Entre duas gravações, o que a pessoa precisa saber primeiro."""
    assert worst_code("saved", "write_failed") == "write_failed"
    assert worst_code("unchanged", "saved") == "saved" and worst_code() == "unchanged"

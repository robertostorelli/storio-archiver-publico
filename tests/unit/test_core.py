"""Testes da base: parada, relógio, eventos e caminhos."""

from __future__ import annotations

import threading
from pathlib import Path

from storio_archiver.core import paths as paths_mod
from storio_archiver.core.clock import FakeClock, SystemClock
from storio_archiver.core.events import TOPIC_LOG, EventBus
from storio_archiver.core.stop import StopToken


def test_stop_token_guarda_motivo_e_limpa():
    token = StopToken()
    assert not token.requested
    token.request("usuário pediu")
    assert token.requested and token.reason == "usuário pediu"
    assert token.wait(0.01) is True
    token.clear()
    assert not token.requested and token.reason == ""


def test_relogio_falso_registra_esperas_e_avanca():
    clock = FakeClock()
    antes = clock.time()
    assert clock.sleep(300) is True
    assert clock.sleeps == [300] and clock.time() - antes == 300


def test_relogio_falso_respeita_parada():
    clock, token = FakeClock(), StopToken()
    token.request()
    antes = clock.time()
    assert clock.sleep(5, token) is False
    assert clock.time() == antes


def test_relogio_real_e_interrompido_pela_parada():
    clock, token = SystemClock(), StopToken()
    threading.Timer(0.05, token.request).start()
    assert clock.sleep(5, token) is False


def test_relogio_real_dorme_o_total():
    assert SystemClock().sleep(0.02) is True


def test_eventos_cursor_e_ordem():
    bus = EventBus(FakeClock())
    inicio = bus.cursor()
    bus.publish("START", {"total_items": 2})
    bus.publish("LOG_LINE", {"line": "x"}, topic=TOPIC_LOG)
    eventos, cursor, reset = bus.since(inicio)
    assert [e.type for e in eventos] == ["START", "LOG_LINE"] and not reset
    assert bus.since(cursor)[0] == []
    so_estado, _, _ = bus.since(inicio, topics=["state"])
    assert [e.type for e in so_estado] == ["START"]


def test_eventos_cursor_invalido_pede_reset():
    bus = EventBus(FakeClock())
    bus.publish("A")
    eventos, cursor, reset = bus.since("outro:3")
    assert reset and [e.type for e in eventos] == ["A"] and cursor.startswith(bus.boot_id)
    assert bus.since(None)[2] is True


def test_eventos_buffer_cheio_pede_reset_so_se_perdeu():
    bus = EventBus(FakeClock(), capacity_state=3, capacity_log=3)
    inicio = bus.cursor()
    for i in range(3):
        bus.publish(f"E{i}")
    assert bus.since(inicio)[2] is False
    meio = bus.cursor()
    bus.publish("E3")
    assert bus.since(inicio)[2] is True
    assert bus.since(meio)[2] is False


def test_eventos_log_nao_expulsa_estado():
    bus = EventBus(FakeClock(), capacity_state=5, capacity_log=2)
    inicio = bus.cursor()
    bus.publish("START")
    for i in range(10):
        bus.publish("LOG_LINE", {"n": i}, topic=TOPIC_LOG)
    estado, _, reset = bus.since(inicio, topics=["state"])
    assert [e.type for e in estado] == ["START"] and not reset


def test_assinante_com_erro_nao_derruba_quem_publica():
    bus = EventBus(FakeClock())
    recebidos = []
    bus.subscribe(lambda e: 1 / 0)
    cancelar = bus.subscribe(recebidos.append)
    bus.publish("A")
    cancelar()
    bus.publish("B")
    assert [e.type for e in recebidos] == ["A"] and bus.dropped_errors == 2


def test_pasta_de_dados_ordem_de_busca(tmp_path: Path):
    por_cli, portatil = paths_mod.resolve_data_dir(str(tmp_path / "a"), {})
    assert por_cli == (tmp_path / "a").resolve() and not portatil
    por_env, _ = paths_mod.resolve_data_dir(None, {"STORIO_ARCHIVER_HOME": str(tmp_path / "b")})
    assert por_env == (tmp_path / "b").resolve()
    dev, portatil = paths_mod.resolve_data_dir(None, {})
    assert dev == paths_mod.dev_root() and portatil


def test_montar_caminhos_nao_cria_nada(tmp_path: Path):
    alvo = tmp_path / "dados"
    caminhos = paths_mod.build_paths(str(alvo), {})
    assert not alvo.exists()
    assert caminhos.config_file == alvo.resolve() / "config.ini"
    assert caminhos.resource_dir.name == "web"
    paths_mod.ensure_dirs(caminhos)
    assert caminhos.logs_dir.is_dir()


def test_resolver_relativo(tmp_path: Path):
    assert paths_mod.resolve_relative(tmp_path, "chave.json") == tmp_path / "chave.json"
    absoluto = tmp_path / "x" / "k.json"
    assert paths_mod.resolve_relative(Path("/outro"), str(absoluto)) == absoluto

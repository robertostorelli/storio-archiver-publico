"""Eventos ao vivo: /api/events com cursor, reset e tópicos; SSE com retomada; servidor real em thread."""

from __future__ import annotations

import asyncio
import json
import shutil
import socket
import subprocess
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from apoio_web import LOCAL_TOKEN, login_local, make_runtime
from fastapi.testclient import TestClient

from storio_archiver.core.clock import FakeClock
from storio_archiver.core.events import EventBus
from storio_archiver.web.server import ServerHandle, pick_port, run_server
from storio_archiver.web.sse import PING, StreamHub, TooManyStreams, cursor_seq, parse_topics, sse_event

READ_TIMEOUT = 10.0


def publish_three(runtime: SimpleNamespace) -> None:
    """Publica um evento de estado, uma linha de log e um relógio."""
    runtime.bus.publish("START", {"n": 1})
    runtime.bus.publish("LOG_LINE", {"line": "linha de exemplo", "level": "INFO"}, topic="log")
    runtime.bus.publish("TICK", {"now": "2026-11-27T14:05:09"}, topic="tick")


def test_eventos_sem_cursor_pedem_reset(runtime: SimpleNamespace, client: TestClient) -> None:
    """Sem cursor, a resposta traz os últimos eventos, o cursor novo e reset=True."""
    login_local(client)
    publish_three(runtime)
    body = client.get("/api/events").json()
    assert set(body) == {"events", "cursor", "reset"}
    assert body["reset"] is True
    assert [event["type"] for event in body["events"]] == ["START", "LOG_LINE", "TICK"]
    assert body["cursor"] == f"{runtime.bus.boot_id}:3"


def test_eventos_depois_do_cursor(runtime: SimpleNamespace, client: TestClient) -> None:
    """Com cursor válido, só chegam os eventos novos e não há reset."""
    login_local(client)
    publish_three(runtime)
    cursor = client.get("/api/events").json()["cursor"]
    assert client.get("/api/events", params={"since": cursor}).json() == {
        "events": [],
        "cursor": cursor,
        "reset": False,
    }
    runtime.bus.publish("FINISHED", {"status": "ok"})
    body = client.get("/api/events", params={"since": cursor}).json()
    assert body["reset"] is False
    assert [(event["seq"], event["type"]) for event in body["events"]] == [(4, "FINISHED")]
    assert body["events"][0] == {
        "seq": 4,
        "topic": "state",
        "type": "FINISHED",
        "data": {"status": "ok"},
        "ts": body["events"][0]["ts"],
    }


def test_eventos_filtram_por_topico(runtime: SimpleNamespace, client: TestClient) -> None:
    """topics=log,tick devolve só esses tópicos."""
    login_local(client)
    publish_three(runtime)
    since = f"{runtime.bus.boot_id}:0"
    only_log = client.get("/api/events", params={"since": since, "topics": "log"}).json()
    assert [event["topic"] for event in only_log["events"]] == ["log"]
    two = client.get("/api/events", params={"since": since, "topics": " tick , log "}).json()
    assert [event["topic"] for event in two["events"]] == ["log", "tick"]
    assert parse_topics("") is None and parse_topics("b,a,,a") == ("a", "b")


def test_cursor_de_outra_execucao_pede_reset(runtime: SimpleNamespace, client: TestClient) -> None:
    """Cursor de outro boot_id, ou torto, devolve reset=True."""
    login_local(client)
    publish_three(runtime)
    for cursor in ("outroboot0000:2", "sem-dois-pontos", f"{runtime.bus.boot_id}:abc"):
        assert client.get("/api/events", params={"since": cursor}).json()["reset"] is True, cursor


def test_cursor_que_saiu_do_buffer_pede_reset(tmp_path: Path) -> None:
    """Quando o evento seguinte ao cursor já foi descartado, o cliente recebe reset."""
    from apoio_web import client_for

    from storio_archiver.web.server import create_app

    runtime = make_runtime(tmp_path)
    runtime.bus = EventBus(runtime.clock, capacity_state=3)
    client = client_for(create_app(runtime))
    login_local(client)
    runtime.bus.publish("A")
    cursor = runtime.bus.cursor()
    for name in "BCDEF":
        runtime.bus.publish(name)
    body = client.get("/api/events", params={"since": cursor}).json()
    assert body["reset"] is True
    assert [event["type"] for event in body["events"]] == ["D", "E", "F"]


async def collect(
    hub: StreamHub, cursor: str | None, count: int, topics: tuple[str, ...] | None = None
) -> list[str]:
    """Lê `count` mensagens do gerador SSE e fecha."""
    stream = hub.open(cursor, topics).stream()
    chunks: list[str] = []
    try:
        async for chunk in stream:
            chunks.append(chunk)
            if len(chunks) >= count:
                break
    finally:
        await stream.aclose()
    return chunks


def test_sse_recupera_o_que_veio_depois_do_cursor() -> None:
    """O gerador manda retry, depois os eventos perdidos com id=<boot_id:seq>, e limpa a assinatura."""
    bus = EventBus(FakeClock())
    hub = StreamHub(bus, heartbeat=0.05)
    bus.publish("A")
    bus.publish("B")
    chunks = asyncio.run(collect(hub, f"{bus.boot_id}:1", 3))
    assert chunks[0] == "retry: 3000\n\n"
    assert chunks[1].startswith(f"id: {bus.boot_id}:2\ndata: ")
    assert json.loads(chunks[1].split("data: ", 1)[1])["type"] == "B"
    assert chunks[2] == PING
    assert hub.count() == 0 and bus._subscribers == []


def test_sse_avisa_reset_quando_o_cursor_nao_vale() -> None:
    """Cursor de outra execução gera "event: reset" com o cursor novo."""
    bus = EventBus(FakeClock())
    bus.publish("A")
    chunks = asyncio.run(collect(StreamHub(bus, heartbeat=0.05), "outroboot0000:9", 3))
    assert chunks[1].startswith("event: reset\ndata: ")
    assert json.loads(chunks[1].split("data: ", 1)[1]) == {"cursor": f"{bus.boot_id}:1"}
    assert chunks[2].startswith(f"id: {bus.boot_id}:1\n")


async def flood(hub: StreamHub, bus: EventBus, total: int) -> list[int]:
    """Abre um cliente, publica mais eventos do que a fila comporta e devolve as sequências recebidas."""
    stream = hub.open(None, None).stream()
    assert await anext(stream) == "retry: 3000\n\n"
    for index in range(total):
        bus.publish("N", {"i": index})
    seqs: list[int] = []
    async for chunk in stream:
        if chunk.startswith("id: "):
            seqs.append(cursor_seq(chunk.split("\n", 1)[0]))
        if len(seqs) >= total:
            break
    await stream.aclose()
    return seqs


def test_sse_com_fila_cheia_retoma_pelo_cursor_sem_perder_nem_repetir() -> None:
    """Cliente lento: a fila limitada transborda e o gerador relê do barramento, em ordem."""
    bus = EventBus(FakeClock())
    hub = StreamHub(bus, heartbeat=0.05, queue_size=4)
    assert asyncio.run(flood(hub, bus, 50)) == list(range(1, 51))
    assert hub.count() == 0


def test_sse_limita_o_numero_de_clientes() -> None:
    """Passou do limite de conexões ao vivo, o hub recusa."""
    hub = StreamHub(EventBus(FakeClock()), max_clients=0)
    with pytest.raises(TooManyStreams):
        hub.open(None, None)


@pytest.fixture
def server(tmp_path: Path) -> Iterator[tuple[ServerHandle, SimpleNamespace]]:
    """Servidor real (uvicorn em thread) sobre o dublê, em uma porta livre do loopback."""
    runtime = make_runtime(tmp_path)
    handle = run_server(runtime, "127.0.0.1", pick_port(0, "127.0.0.1"))
    try:
        yield handle, runtime
    finally:
        handle.stop()


def read_until_data(lines: Iterator[str]) -> tuple[str, dict[str, object]]:
    """Avança nas linhas do SSE até fechar uma mensagem com dados; devolve (id, dados)."""
    event_id = ""
    for line in lines:
        if line.startswith("id: "):
            event_id = line[4:]
        if line.startswith("data: "):
            return event_id, json.loads(line[6:])
    raise AssertionError("o fluxo terminou sem dados")


def test_sse_entrega_evento_publicado(server: tuple[ServerHandle, SimpleNamespace]) -> None:
    """Pelo servidor real: o evento publicado depois de conectar chega com id e sem compressão."""
    handle, runtime = server
    with httpx.Client(base_url=handle.url, timeout=READ_TIMEOUT) as http:
        assert http.get("/api/events/stream").status_code == 401
        assert http.get(f"/entrar?token={LOCAL_TOKEN}").status_code == 303
        with http.stream("GET", "/api/events/stream") as response:
            assert response.status_code == 200
            assert response.headers["content-type"].startswith("text/event-stream")
            assert "content-encoding" not in response.headers
            assert "default-src 'self'" in response.headers["content-security-policy"]
            lines = response.iter_lines()
            assert next(lines) == "retry: 3000"
            runtime.bus.publish("TICK", {"now": "2026-11-27T14:05:09"}, topic="tick")
            event_id, data = read_until_data(lines)
    assert event_id == f"{runtime.bus.boot_id}:1"
    assert data["type"] == "TICK" and data["data"] == {"now": "2026-11-27T14:05:09"}


def test_sse_respeita_last_event_id(server: tuple[ServerHandle, SimpleNamespace]) -> None:
    """Last-Event-ID retoma de onde parou e ganha do parâmetro since."""
    handle, runtime = server
    for name in ("A", "B", "C"):
        runtime.bus.publish(name)
    boot = runtime.bus.boot_id
    with httpx.Client(base_url=handle.url, timeout=READ_TIMEOUT) as http:
        http.get(f"/entrar?token={LOCAL_TOKEN}")
        headers = {"Last-Event-ID": f"{boot}:1"}
        with http.stream(
            "GET", "/api/events/stream", params={"since": f"{boot}:3"}, headers=headers
        ) as response:
            lines = response.iter_lines()
            first = read_until_data(lines)
            second = read_until_data(lines)
    assert (first[0], first[1]["type"]) == (f"{boot}:2", "B")
    assert (second[0], second[1]["type"]) == (f"{boot}:3", "C")


def test_sse_filtra_topicos_e_manda_batimento(server: tuple[ServerHandle, SimpleNamespace]) -> None:
    """Com topics=log só passam linhas de log; parado, chega ": ping"; ao desconectar, a assinatura some."""
    handle, runtime = server
    handle.app.state.web.hub.heartbeat = 0.2
    with httpx.Client(base_url=handle.url, timeout=READ_TIMEOUT) as http:
        http.get(f"/entrar?token={LOCAL_TOKEN}")
        with http.stream("GET", "/api/events/stream", params={"topics": "log"}) as response:
            lines = response.iter_lines()
            assert next(lines) == "retry: 3000"
            runtime.bus.publish("START")
            runtime.bus.publish("LOG_LINE", {"line": "só esta", "level": "INFO"}, topic="log")
            event_id, data = read_until_data(lines)
            assert (event_id, data["topic"]) == (f"{runtime.bus.boot_id}:2", "log")
            assert any(line == ": ping" for line, _n in zip(lines, range(6), strict=False))
    deadline = time.monotonic() + 5
    while runtime.bus._subscribers and time.monotonic() < deadline:
        time.sleep(0.05)
    assert runtime.bus._subscribers == [], "o cliente desconectou e a assinatura continuou"


def test_parar_o_servidor_fecha_as_conexoes_ao_vivo(tmp_path: Path) -> None:
    """stop() encerra o fluxo aberto, termina a thread e solta a porta; os assinantes somem."""
    runtime = make_runtime(tmp_path)
    handle = run_server(runtime, "127.0.0.1", pick_port(0, "127.0.0.1"))
    ended = threading.Event()
    with httpx.Client(base_url=handle.url, timeout=READ_TIMEOUT) as http:
        http.get(f"/entrar?token={LOCAL_TOKEN}")
        with http.stream("GET", "/api/events/stream") as response:
            lines = response.iter_lines()
            assert next(lines) == "retry: 3000"
            stopper = threading.Thread(target=lambda: (handle.stop(), ended.set()))
            stopper.start()
            assert list(lines) in ([], [""])
            stopper.join(15)
    assert ended.is_set() and not handle.thread.is_alive()
    assert runtime.bus._subscribers == []
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        assert probe.connect_ex(("127.0.0.1", handle.port)) != 0


def test_pick_port_cai_para_outra_porta_livre() -> None:
    """Porta preferida livre é devolvida; ocupada, vem outra porta livre."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen(1)
        taken = busy.getsockname()[1]
        other = pick_port(taken, "127.0.0.1")
        assert other != taken and other > 0
    assert pick_port(taken, "127.0.0.1") == taken


async def lagging_client(hub: StreamHub, bus: EventBus) -> tuple[list[dict[str, object]], int]:
    """Deixa um cliente parado esperando, publica além da fila e devolve o que ele recebeu e o último seq."""
    stream = hub.open(None, None).stream()
    assert await anext(stream) == "retry: 3000\n\n"
    waiting = asyncio.ensure_future(anext(stream))
    await asyncio.sleep(0.01)
    last = 0
    for index in range(30):
        bus.publish("FLOW", {"event": "JOB_PROGRESS", "flow": {"item_pct": index}})
        bus.publish("SCAN", {"event": "SCAN_PROGRESS", "scan": {"progress_pct": index}})
        bus.publish("LOG_LINE", {"line": f"linha {index}", "level": "INFO"}, topic="log")
        last = bus.publish("TICK", {"now": f"2026-01-01T12:00:{index:02d}"}, topic="tick").seq
    chunks = [await waiting]
    received: list[dict[str, object]] = []
    while True:
        for chunk in chunks:
            if chunk.startswith("id: "):
                received.append(json.loads(chunk.split("data: ", 1)[1]))
        if any(event["seq"] == last for event in received):
            break
        chunks = [await anext(stream)]
    await stream.aclose()
    return received, last


def test_cliente_lento_recebe_so_o_ultimo_estado() -> None:
    """Fila cheia: de state e tick vai só o último de cada tipo; as linhas de log vão todas, na ordem."""
    bus = EventBus(FakeClock())
    hub = StreamHub(bus, heartbeat=5.0, queue_size=4)
    received, _last = asyncio.run(lagging_client(hub, bus))
    by_type: dict[str, list[dict[str, object]]] = {}
    for event in received:
        by_type.setdefault(str(event["type"]), []).append(event)
    assert [event["data"]["flow"]["item_pct"] for event in by_type["FLOW"]] == [29]  # type: ignore[index]
    assert [event["data"]["scan"]["progress_pct"] for event in by_type["SCAN"]] == [29]  # type: ignore[index]
    assert len(by_type["TICK"]) == 1
    assert [event["data"]["line"] for event in by_type["LOG_LINE"]] == [f"linha {i}" for i in range(30)]  # type: ignore[index]
    seqs = [int(str(event["seq"])) for event in received]
    assert seqs == sorted(seqs)
    assert hub.count() == 0


def test_api_events_nao_compacta(runtime: SimpleNamespace, client: TestClient) -> None:
    """GET /api/events devolve todos os retratos, sem compactar (até 500)."""
    login_local(client)
    cursor = runtime.bus.cursor()
    for index in range(5):
        runtime.bus.publish("FLOW", {"event": "JOB_PROGRESS", "flow": {"item_pct": index}})
    body = client.get("/api/events", params={"since": cursor}).json()
    assert [event["data"]["flow"]["item_pct"] for event in body["events"]] == [0, 1, 2, 3, 4]


def test_api_state_traz_o_retrato_unico(runtime: SimpleNamespace, client: TestClient) -> None:
    """/api/state mantém as chaves do M0 e ganha "app" com o retrato dos serviços."""
    login_local(client)
    runtime.services.archive.flow.update(phase="running", busy=True, run_no=3)
    state = client.get("/api/state").json()
    assert {"version", "boot_id", "cursor", "mode", "role", "can_control", "language", "now"} <= set(state)
    assert state["app"]["flow"]["phase"] == "running" and state["app"]["flow"]["run_no"] == 3
    assert state["app"]["warnings"] == {
        "pend01": True,
        "pend02": False,
        "pend03": None,
        "config_missing": True,
    }


def test_evento_sse_leva_i18n_sem_mudar_o_barramento() -> None:
    """O SSE serializa FLOW, SCAN e SETTINGS com "i18n" na parte; o evento guardado fica como veio."""
    bus = EventBus(FakeClock())
    event = bus.publish("FLOW", {"flow": {"status_text": "Processamento finalizado."}})
    message = sse_event(bus.boot_id, event)
    body = json.loads(message.split("data: ", 1)[1])
    assert body["data"]["flow"]["i18n"] == {"status_text": [["flow.status_text.finished", {}]]}
    assert "i18n" not in event.data["flow"]
    line = bus.publish("LOG_LINE", {"line": "x"}, topic="log")
    assert json.loads(sse_event(bus.boot_id, line).split("data: ", 1)[1])["data"] == {"line": "x"}


@pytest.mark.skipif(shutil.which("node") is None, reason="Node não está instalado")
def test_so_quatro_abas_usam_sse() -> None:
    """Com as quatro vagas presas, a quinta aba fica sem vaga (consulta); soltar uma devolve a vaga."""
    js = (
        Path(__file__).resolve().parents[2]
        / "src"
        / "storio_archiver"
        / "web"
        / "static"
        / "js"
        / "eventos.js"
    )
    code = (
        f"import {{ pedirVagaSse }} from '{js.as_uri()}';"
        "const presas = new Set();"
        "const locks = { async request(nome, opcoes, f) {"
        "  if (presas.has(nome)) return f(null);"
        "  presas.add(nome); await f({ name: nome }); presas.delete(nome); } };"
        "const vagas = []; for (let i = 0; i < 5; i += 1) vagas.push(await pedirVagaSse(locks));"
        "const quinta = vagas[4]; vagas[0](); await new Promise((r) => setTimeout(r, 0));"
        "const depois = await pedirVagaSse(locks);"
        "console.log(JSON.stringify([vagas.slice(0, 4).every(Boolean), quinta, typeof depois]));"
    )
    result = subprocess.run(
        ["node", "--input-type=module", "-e", code],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )
    assert json.loads(result.stdout) == [True, None, "function"], result.stderr

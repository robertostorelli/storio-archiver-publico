"""Revisão de segurança da web: acesso cortado no meio, corrida de tentativas e cabeçalhos de proxy."""

from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace

import pytest
from apoio_web import (
    LAN_CLIENT,
    LOCAL_TOKEN,
    PASSWORD,
    lan_client,
    login_password,
    make_runtime,
    post_form,
    quick_hash,
)
from fastapi import FastAPI
from fastapi.testclient import TestClient

from storio_archiver.core.clock import FakeClock
from storio_archiver.web.routes.api import StreamAccess
from storio_archiver.web.security import host_allowed, hostname_of
from storio_archiver.web.server import create_app
from storio_archiver.web.sessions import KIND_LOCAL, KIND_REMOTE
from storio_archiver.web.sse import StreamHub
from storio_archiver.web.throttle import FREE_ATTEMPTS, LoginThrottle

PROXY_HEADERS = {
    "X-Forwarded-For": "127.0.0.1",
    "Forwarded": "for=127.0.0.1;host=localhost",
    "X-Real-IP": "127.0.0.1",
    "X-Forwarded-Host": "localhost",
}
OTHER_PASSWORD = "outra-senha-sintetica"


def lan_app(tmp_path: Path, **settings: object) -> tuple[FastAPI, SimpleNamespace]:
    """Monta um app com acesso pela rede ligado e senha definida."""
    values = {"web_lan_access": True, "web_password_hash": quick_hash(), **settings}
    runtime = make_runtime(tmp_path, **values)
    return create_app(runtime), runtime


def test_cabecalhos_de_proxy_nao_transformam_a_rede_em_loopback(tmp_path: Path) -> None:
    """X-Forwarded-For e parentes são ignorados: quem decide é o endereço do socket."""
    closed = lan_client(create_app(make_runtime(tmp_path)))
    assert closed.get("/health", headers=PROXY_HEADERS).status_code == 403
    assert closed.get(f"/entrar?token={LOCAL_TOKEN}", headers=PROXY_HEADERS).status_code == 403
    app, _runtime = lan_app(tmp_path)
    remote = lan_client(app)
    response = remote.get(f"/entrar?token={LOCAL_TOKEN}", headers=PROXY_HEADERS)
    assert response.status_code == 403 and "set-cookie" not in response.headers
    assert app.state.web.sessions.count(KIND_LOCAL) == 0
    assert remote.get("/api/state", headers=PROXY_HEADERS).status_code == 401


def test_trocar_a_senha_derruba_as_sessoes_de_rede(tmp_path: Path) -> None:
    """Quem entrou com a senha antiga perde o acesso assim que a senha muda; a senha nova entra."""
    app, runtime = lan_app(tmp_path)
    remote = lan_client(app)
    assert login_password(remote).status_code == 303
    assert remote.get("/api/state").status_code == 200
    runtime.store.change(web_password_hash=quick_hash(OTHER_PASSWORD))
    assert remote.get("/api/state").status_code == 401
    page = remote.get("/")
    assert page.status_code == 303 and page.headers["location"] == "/entrar?expirou=1"
    assert post_form(remote, "/sair").status_code == 303
    assert login_password(remote, PASSWORD).status_code == 401
    assert login_password(remote, OTHER_PASSWORD).status_code == 303
    assert remote.get("/api/state").json()["role"] == "remote_view"


def test_apagar_a_senha_derruba_as_sessoes_de_rede(tmp_path: Path) -> None:
    """Sem senha definida ninguém da rede continua dentro, nem quem já tinha sessão."""
    app, runtime = lan_app(tmp_path)
    remote = lan_client(app)
    login_password(remote)
    runtime.store.change(web_password_hash="")
    assert remote.get("/api/state").status_code == 401


async def follow_until_cut(hub: StreamHub, alive: StreamAccess, cut: Callable[[], object]) -> list[str]:
    """Lê o SSE, corta o acesso no meio e devolve tudo o que chegou até o fluxo terminar."""
    stream = hub.open(None, None, alive).stream()
    chunks = [await anext(stream)]
    hub.bus.publish("ANTES")
    chunks.append(await anext(stream))
    cut()
    hub.bus.publish("DEPOIS")
    async for chunk in stream:
        chunks.append(chunk)
    return chunks


def stream_after(tmp_path: Path, cut_name: str) -> tuple[list[str], FastAPI]:
    """Abre o SSE de uma sessão de rede, aplica o corte pedido e devolve as mensagens recebidas."""
    app, runtime = lan_app(tmp_path)
    context = app.state.web
    session = context.sessions.create(KIND_REMOTE, LAN_CLIENT, runtime.store.current().web_password_hash)
    cuts: dict[str, Callable[[], object]] = {
        "rede": lambda: runtime.store.change(web_lan_access=False),
        "senha": lambda: runtime.store.change(web_password_hash=quick_hash(OTHER_PASSWORD)),
        "sair": lambda: context.sessions.destroy(session.id),
        "prazo": lambda: runtime.clock.advance(13 * 3600),
    }
    alive = StreamAccess(context, session.id, loopback=False)
    assert alive() is True
    hub = StreamHub(runtime.bus, heartbeat=0.05)
    return asyncio.run(follow_until_cut(hub, alive, cuts[cut_name])), app


def test_sse_aberto_fecha_quando_a_rede_e_desligada(tmp_path: Path) -> None:
    """Desligar o acesso pela rede encerra o fluxo ao vivo de quem já acompanhava, sem entregar mais nada."""
    chunks, app = stream_after(tmp_path, "rede")
    assert len(chunks) == 2 and '"type":"ANTES"' in chunks[1]
    assert not any("DEPOIS" in chunk for chunk in chunks)
    assert app.state.web.hub.count() == 0


def test_sse_aberto_fecha_quando_a_senha_muda_a_sessao_acaba_ou_vence(tmp_path: Path) -> None:
    """Troca de senha, saída e prazo absoluto também encerram o fluxo ao vivo."""
    for cut_name in ("senha", "sair", "prazo"):
        chunks, _app = stream_after(tmp_path / cut_name, cut_name)
        assert not any("DEPOIS" in chunk for chunk in chunks), cut_name


def test_sse_da_janela_local_continua_com_a_rede_desligada(tmp_path: Path) -> None:
    """Cortar a rede não derruba quem acompanha por esta máquina."""
    app, runtime = lan_app(tmp_path)
    context = app.state.web
    session = context.sessions.create(KIND_LOCAL, "127.0.0.1")
    alive = StreamAccess(context, session.id, loopback=True)
    runtime.store.change(web_lan_access=False, web_password_hash="")
    assert alive() is True
    assert StreamAccess(context, session.id, loopback=False)() is False


class SlowWrongPassword:
    """Conferência de senha lenta e sempre errada, que conta quantas vezes foi chamada."""

    def __init__(self) -> None:
        """Começa sem nenhuma conferência feita."""
        self.calls = 0

    def __call__(self) -> bool:
        """Demora um pouco (como o scrypt) e recusa."""
        self.calls += 1
        time.sleep(0.01)
        return False


class Guesser:
    """Uma thread que tenta a senha no mesmo instante que as outras."""

    def __init__(self, throttle: LoginThrottle, check: SlowWrongPassword, barrier: threading.Barrier) -> None:
        """Guarda o limitador, a conferência e a barreira de largada."""
        self.throttle = throttle
        self.check = check
        self.barrier = barrier
        self.result: tuple[bool, float] = (False, 0.0)

    def run(self) -> None:
        """Espera a largada e faz uma tentativa."""
        self.barrier.wait(5)
        self.result = self.throttle.attempt(LAN_CLIENT, self.check)


def test_tentativas_simultaneas_nao_furam_o_limite() -> None:
    """Uma rajada de senhas ao mesmo tempo é conferida uma a uma: só as tentativas livres chegam ao scrypt."""
    throttle = LoginThrottle(FakeClock())
    check = SlowWrongPassword()
    barrier = threading.Barrier(16)
    guessers = [Guesser(throttle, check, barrier) for _n in range(16)]
    threads = [threading.Thread(target=guesser.run) for guesser in guessers]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert check.calls == FREE_ATTEMPTS
    assert sum(1 for guesser in guessers if guesser.result[1] > 0) == 16 - FREE_ATTEMPTS
    assert not any(guesser.result[0] for guesser in guessers)


def test_tentativa_certa_zera_os_erros_e_bloqueada_nem_confere() -> None:
    """A senha certa limpa o histórico; durante a espera a conferência nem roda."""
    clock = FakeClock()
    throttle = LoginThrottle(clock)
    assert throttle.attempt(LAN_CLIENT, lambda: False) == (False, 0.0)
    assert throttle.attempt(LAN_CLIENT, lambda: True) == (True, 0.0)
    wrong = SlowWrongPassword()
    for _n in range(FREE_ATTEMPTS):
        assert throttle.attempt(LAN_CLIENT, wrong) == (False, 0.0)
    entered, wait = throttle.attempt(LAN_CLIENT, wrong)
    assert (entered, wait) == (False, 2.0) and wrong.calls == FREE_ATTEMPTS


@pytest.mark.parametrize(
    "host",
    ["[localhost]", "[::1", "[::1]x", "[::1]:", "localhost:", "127.0.0.1:", "::1", "localhost:80:80", "["],
)
def test_host_com_formato_torto_e_recusado(client: TestClient, host: str) -> None:
    """Colchete sem fechar, nome entre colchetes, porta vazia e IPv6 sem colchetes não passam."""
    assert hostname_of(host) == ""
    assert not host_allowed(host, "127.0.0.1")
    assert client.get("/health", headers={"Host": host}).status_code == 400


def test_host_bem_formado_continua_aceito() -> None:
    """Nome, IPv4 e IPv6 entre colchetes, com ou sem porta, continuam valendo."""
    assert hostname_of("localhost") == "localhost" and hostname_of("127.0.0.1:8765") == "127.0.0.1"
    assert hostname_of("[::1]") == "::1" and hostname_of("[::1]:8765") == "::1"
    assert host_allowed("[::ffff:192.168.50.10]:8765", "192.168.50.10")

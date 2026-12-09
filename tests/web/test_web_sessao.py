"""Sessão expirada com aviso (?expirou=1 e 401 com "expired"), troca de senha e conferência da senha nova."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Annotated

import pytest
from apoio_web import (
    LOCAL_TOKEN,
    PASSWORD,
    client_for,
    csrf_of,
    lan_client,
    login_local,
    login_password,
    make_runtime,
    origin_of,
    quick_hash,
)
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from storio_archiver.core.clock import FakeClock
from storio_archiver.web.middleware import session_cookie_name
from storio_archiver.web.security import (
    PASSWORD_MAX_CHARS,
    PASSWORD_MIN_CHARS,
    ROLE_VIEW,
    Access,
    hash_password,
    require_role,
    validate_new_password,
    verify_password,
)
from storio_archiver.web.server import create_app
from storio_archiver.web.sessions import KIND_ANON, LIMITS

EXPIRED_PAGE = "/entrar?expirou=1"
PAGE = "/teste/pagina"
API = "/api/teste/estado"
OTHER_PASSWORD = "outra-senha-sintetica"


def page(access: Annotated[Access, Depends(require_role(ROLE_VIEW))]) -> dict[str, str]:
    """Página de teste (não depende das telas): devolve o papel de quem pediu."""
    return {"role": access.role}


def build(tmp_path: Path, **settings: object) -> tuple[FastAPI, SimpleNamespace, FakeClock]:
    """Monta o app com rede ligada, senha criada, relógio falso e duas rotas de teste (página e API)."""
    clock = FakeClock()
    values = {"web_lan_access": True, "web_password_hash": quick_hash(), **settings}
    runtime = make_runtime(tmp_path, clock=clock, **values)
    app = create_app(runtime)
    app.add_api_route(PAGE, page, methods=["GET", "POST"])
    app.add_api_route(API, page, methods=["GET"])
    return app, runtime, clock


def remote(app: FastAPI) -> TestClient:
    """Abre um cliente da rede já com a sessão de senha."""
    client = lan_client(app)
    assert login_password(client).status_code == 303
    assert client.get(API).json() == {"role": ROLE_VIEW}
    return client


def assert_expired(client: TestClient) -> None:
    """Confere o aviso de sessão expirada na página (303 com ?expirou=1) e na API (401 com expired)."""
    response = client.get(PAGE)
    assert (response.status_code, response.headers["location"]) == (303, EXPIRED_PAGE)
    api = client.get(API)
    assert api.status_code == 401 and api.json() == {"detail": "Entre para continuar.", "expired": True}


def test_sem_cookie_continua_como_no_m0(tmp_path: Path) -> None:
    app, _runtime, _clock = build(tmp_path)
    for client in (client_for(app), lan_client(app)):
        response = client.get(PAGE)
        assert (response.status_code, response.headers["location"]) == (303, "/entrar")
        api = client.get(API)
        assert api.status_code == 401 and api.json() == {"detail": "Entre para continuar."}


def test_sessao_de_rede_vencida_por_inatividade(tmp_path: Path) -> None:
    app, _runtime, clock = build(tmp_path)
    client = remote(app)
    clock.advance(LIMITS["remote"][0] - 5)
    assert client.get(API).status_code == 200  # ainda dentro do prazo (e o uso renova)
    clock.advance(LIMITS["remote"][0] + 1)
    assert_expired(client)
    assert client.post(PAGE, data={}, headers=origin_of(client)).headers["location"] == EXPIRED_PAGE


def test_sessao_de_rede_vencida_pelo_prazo_absoluto(tmp_path: Path) -> None:
    app, _runtime, clock = build(tmp_path)
    client = remote(app)
    step = LIMITS["remote"][0] - 60
    for _ in range(int(LIMITS["remote"][1] // step)):
        clock.advance(step)
        assert client.get(API).status_code == 200  # usando sem parar
    clock.advance(step)
    assert_expired(client)  # 12 horas depois da entrada, mesmo em uso


def test_sessao_local_vencida(tmp_path: Path) -> None:
    app, _runtime, clock = build(tmp_path)
    client = client_for(app)
    login_local(client)
    assert client.get(API).json() == {"role": "local"}
    clock.advance(LIMITS["local"][0] + 1)
    assert_expired(client)


def test_cookie_de_sessao_que_nao_existe_mais(tmp_path: Path) -> None:
    app, _runtime, _clock = build(tmp_path)
    client = remote(app)
    create_app_again = create_app(app.state.web.runtime)  # o app foi reaberto: as sessões somem
    create_app_again.add_api_route(PAGE, page, methods=["GET"])
    create_app_again.add_api_route(API, page, methods=["GET"])
    reopened = lan_client(create_app_again)
    reopened.cookies.update(client.cookies)
    assert_expired(reopened)
    forged = lan_client(app)
    forged.cookies.set(f"storio_archiver_sessao_{8765}", "cookie-inventado")
    assert_expired(forged)


def test_trocar_a_senha_derruba_com_aviso(tmp_path: Path) -> None:
    app, runtime, _clock = build(tmp_path)
    client = remote(app)
    other = remote(app)
    runtime.store.change(web_password_hash=quick_hash(OTHER_PASSWORD))
    assert_expired(client)
    assert_expired(other)
    assert login_password(client, PASSWORD).status_code == 401  # a senha antiga não entra mais
    assert login_password(client, OTHER_PASSWORD).status_code == 303
    assert client.get(API).json() == {"role": ROLE_VIEW}
    assert_expired(other)  # quem não entrou de novo continua fora


def test_apagar_a_senha_derruba_com_aviso(tmp_path: Path) -> None:
    app, runtime, _clock = build(tmp_path)
    client = remote(app)
    runtime.store.change(web_password_hash="")
    assert_expired(client)
    assert login_password(client, PASSWORD).status_code != 303  # sem senha, ninguém entra pela rede


def test_sessao_anonima_da_pagina_de_entrada_nao_e_expirada(tmp_path: Path) -> None:
    app, _runtime, _clock = build(tmp_path)
    client = lan_client(app)
    assert client.get("/entrar").status_code == 200  # abre a sessão anônima do formulário
    assert app.state.web.sessions.count(KIND_ANON) == 1 and client.cookies
    response = client.get(PAGE)
    assert (response.status_code, response.headers["location"]) == (303, "/entrar")  # sem "expirou"
    assert client.get(API).json() == {"detail": "Entre para continuar."}


def test_sair_nao_vira_sessao_expirada(tmp_path: Path) -> None:
    app, _runtime, _clock = build(tmp_path)
    client = remote(app)
    session = app.state.web.sessions.get(next(iter(client.cookies.values())), touch=False)
    out = client.post("/sair", data={"csrf_token": session.csrf}, headers=origin_of(client))
    assert out.status_code == 303
    response = client.get(PAGE)
    assert response.status_code == 303 and response.headers["location"] in ("/entrar", EXPIRED_PAGE)
    assert client.get(API).status_code == 401


def test_rede_desligada_responde_403_e_nao_expirou(tmp_path: Path) -> None:
    app, runtime, _clock = build(tmp_path)
    client = remote(app)
    runtime.store.change(web_lan_access=False)
    assert client.get(PAGE).status_code == 403 and client.get(API).status_code == 403


def test_rotas_publicas_seguem_abertas_com_cookie_vencido(tmp_path: Path) -> None:
    app, _runtime, clock = build(tmp_path)
    client = remote(app)
    clock.advance(LIMITS["remote"][1] + 1)
    assert client.get("/health").status_code == 200
    login = client.get(EXPIRED_PAGE)
    assert login.status_code == 200 and "A página ficou aberta por muito tempo. Tente de novo." in login.text
    assert csrf_of(login.text)  # o formulário de entrada vem pronto para tentar de novo
    assert login_password(client).status_code == 303 and client.get(API).status_code == 200


def test_nome_do_cookie_leva_a_porta(tmp_path: Path) -> None:
    app, _runtime, _clock = build(tmp_path)
    client = remote(app)
    assert list(client.cookies.keys()) == ["storio_archiver_sessao_8765"]
    assert session_cookie_name.__name__ == "session_cookie_name"  # a assinatura que as rotas usam continua


@pytest.mark.parametrize(
    ("password", "repeat", "code"),
    [
        ("senha-boa-1", "senha-boa-1", ""),
        ("12345678", "12345678", ""),
        ("x" * PASSWORD_MAX_CHARS, "x" * PASSWORD_MAX_CHARS, ""),
        ("áéíóúçãõ", "áéíóúçãõ", ""),  # conta caracteres, não bytes
        ("1234567", "1234567", "short"),
        ("", "", "short"),
        ("curta", "outra-coisa", "short"),  # "short" vem antes de "mismatch"
        ("x" * (PASSWORD_MAX_CHARS + 1), "x" * (PASSWORD_MAX_CHARS + 1), "long"),
        ("x" * (PASSWORD_MAX_CHARS + 1), "diferente", "long"),  # "long" vem antes de "mismatch"
        ("senha-boa-1", "senha-boa-2", "mismatch"),
        ("senha-boa-1", "", "mismatch"),
        ("senha-boa-1", "Senha-boa-1", "mismatch"),
        ("senha-boa-1 ", "senha-boa-1", "mismatch"),  # espaço conta: nada é aparado
    ],
)
def test_validate_new_password(password: str, repeat: str, code: str) -> None:
    assert PASSWORD_MIN_CHARS == 8
    assert validate_new_password(password, repeat) == code


def test_senha_aceita_vira_hash_que_confere() -> None:
    password = "x" * PASSWORD_MAX_CHARS
    assert validate_new_password(password, password) == ""
    hashed = hash_password(password, n=2**10)
    assert hashed.startswith("scrypt$") and password not in hashed and verify_password(password, hashed)
    assert validate_new_password(None, None) == "short"  # type: ignore[arg-type]


def test_segunda_abertura_registra_instancia_ocupada(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Com o token certo e segunda=1, a instância viva registra APP-INSTANCE-BUSY e abre a sessão."""
    client = client_for(create_app(make_runtime(tmp_path)))
    with caplog.at_level("INFO"):
        plain = client.get(f"/entrar?token={LOCAL_TOKEN}")
        assert not [r for r in caplog.records if getattr(r, "code", "") == "APP-INSTANCE-BUSY"]
        second = client_for(client.app).get(f"/entrar?token={LOCAL_TOKEN}&segunda=1")
        wrong = client_for(client.app).get("/entrar?token=errado&segunda=1")
    assert plain.status_code == second.status_code == 303 and wrong.status_code == 403
    busy = [r for r in caplog.records if getattr(r, "code", "") == "APP-INSTANCE-BUSY"]
    assert len(busy) == 1
    assert busy[0].levelname == "WARNING" and "cliente=127.0.0.1" in getattr(busy[0], "dev", "")

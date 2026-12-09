"""Papéis: percorre TODAS as rotas registradas, com cada papel, sem lista fixa (rota nova entra sozinha)."""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Annotated, Any

import pytest
from apoio_web import (
    client_for,
    lan_client,
    login_local,
    login_password,
    make_runtime,
    origin_of,
    quick_hash,
)
from fastapi import APIRouter, Depends, FastAPI
from fastapi.testclient import TestClient

from storio_archiver.web.middleware import CSRF_FIELD
from storio_archiver.web.security import (
    ROLE_CONTROL,
    ROLE_LOCAL,
    ROLE_RANKS,
    ROLE_VIEW,
    Access,
    guard_of,
    require_role,
)
from storio_archiver.web.server import create_app, iter_routes

PUBLIC = {"/health", "/entrar", "/static"}
STREAM = "/api/events/stream"  # resposta sem fim: com papel suficiente o TestClient não a chama
ROLES = (ROLE_VIEW, ROLE_CONTROL, ROLE_LOCAL)
PARAM = re.compile(r"\{[^}]*\}")
HASH = quick_hash()


def view_page(access: Annotated[Access, Depends(require_role(ROLE_VIEW))]) -> dict[str, str]:
    """Rota de teste (página) que exige só acompanhar, com o papel declarado no parâmetro."""
    return {"role": access.role}


def control_action() -> dict[str, str]:
    """Rota de teste (ação) que exige controle, com o papel declarado em dependencies=[...]."""
    return {"ok": "controle"}


def local_action(access: Annotated[Access, Depends(require_role(ROLE_LOCAL))]) -> dict[str, str]:
    """Rota de teste (ação) que só o papel local faz."""
    return {"role": access.role}


def unguarded() -> dict[str, str]:
    """Rota de teste sem papel declarado (o erro que o percurso precisa pegar)."""
    return {"ok": "sem papel"}


def build_app(tmp_path: Path, **settings: Any) -> tuple[FastAPI, SimpleNamespace]:
    """Monta o app com rede ligada e senha criada, mais três rotas de teste (uma por papel mínimo)."""
    values = {"web_lan_access": True, "web_password_hash": HASH, **settings}
    runtime = make_runtime(tmp_path, **values)
    app = create_app(runtime)
    app.add_api_route("/teste/acompanhar", view_page, methods=["GET"])
    app.add_api_route(
        "/api/teste/controle",
        control_action,
        methods=["POST"],
        dependencies=[Depends(require_role(ROLE_CONTROL))],
    )
    extra = APIRouter()
    extra.add_api_route("/teste/local", local_action, methods=["POST"])
    app.include_router(extra)
    return app, runtime


def flat_routes(routes: Iterable[object]) -> Iterator[object]:
    """Achata os roteadores incluídos (atributo original_router), como web.server.iter_routes faz."""
    for route in routes:
        inner = getattr(route, "original_router", None)
        if inner is not None:
            yield from flat_routes(inner.routes)
        elif getattr(route, "path", ""):
            yield route


def cases(app: FastAPI) -> list[tuple[str, str, str | None]]:
    """Lista (caminho pronto para pedir, método, papel mínimo) do que está registrado agora."""
    found = [
        (PARAM.sub("1", route.path), method, guard_of(route))  # type: ignore[attr-defined]
        for route in flat_routes(app.routes)
        for method in sorted(getattr(route, "methods", None) or ())
    ]
    assert {(path, method) for path, method, _minimum in found} == {
        (PARAM.sub("1", path), method) for path, methods in iter_routes(app.routes) for method in methods
    }
    return found


def guarded(app: FastAPI) -> list[tuple[str, str, str]]:
    """Só as rotas com papel declarado (as públicas ficam de fora dos pedidos com sessão)."""
    return [(path, method, minimum) for path, method, minimum in cases(app) if minimum is not None]


def client_with(app: FastAPI, runtime: SimpleNamespace, role: str) -> tuple[TestClient, str]:
    """Abre cliente e sessão NOVOS com o papel pedido; devolve o cliente e o csrf_token da sessão."""
    if role == ROLE_LOCAL:
        client = client_for(app)
        login_local(client)
    else:
        runtime.store.change(web_lan_allow_control=role == ROLE_CONTROL)
        client = lan_client(app)
        assert login_password(client).status_code == 303
    sessions = app.state.web.sessions
    found = [sessions.get(value, touch=False) for value in client.cookies.values()]
    tokens = [session.csrf for session in found if session is not None and session.kind != "anon"]
    assert len(tokens) == 1, "a sessão do teste não foi aberta"
    return client, tokens[0]


def ask(client: TestClient, method: str, path: str, csrf: str = "") -> Any:
    """Faz o pedido como o navegador faria: Origin da própria página e, fora do GET, o csrf_token."""
    if method in ("GET", "HEAD", "OPTIONS"):
        return client.request(method, path, headers=origin_of(client))
    return client.request(method, path, data={CSRF_FIELD: csrf}, headers=origin_of(client))


def test_guard_of_le_o_papel_declarado(tmp_path: Path) -> None:
    app, _runtime = build_app(tmp_path)
    app.add_api_route("/teste/sem-papel", unguarded, methods=["GET"])
    by_path = {route.path: guard_of(route) for route in flat_routes(app.routes)}  # type: ignore[attr-defined]
    assert by_path["/teste/acompanhar"] == ROLE_VIEW  # Depends no parâmetro
    assert by_path["/api/teste/controle"] == ROLE_CONTROL  # dependencies=[...]
    assert by_path["/teste/local"] == ROLE_LOCAL  # em roteador incluído
    assert by_path["/teste/sem-papel"] is None
    assert by_path["/static"] is None  # Mount não tem dependant
    assert by_path["/health"] is None and by_path["/api/state"] == ROLE_VIEW
    assert guard_of(object()) is None and guard_of(None) is None


def test_toda_rota_declara_papel(tmp_path: Path) -> None:
    app, _runtime = build_app(tmp_path)
    found = cases(app)
    missing = sorted({path for path, _method, minimum in found if minimum is None} - PUBLIC)
    assert not missing, f"rota sem papel declarado: {missing}"
    assert {minimum for _path, _method, minimum in found if minimum} == set(ROLES)
    assert all(minimum in ROLE_RANKS for _path, _method, minimum in found if minimum)
    assert len(guarded(app)) >= 9  # as do M0 mais as três de teste, no mínimo


def test_rota_sem_papel_e_percebida(tmp_path: Path) -> None:
    app, _runtime = build_app(tmp_path)
    app.add_api_route("/teste/sem-papel", unguarded, methods=["GET"])
    missing = {path for path, _method, minimum in cases(app) if minimum is None} - PUBLIC
    assert missing == {"/teste/sem-papel"}


@pytest.mark.parametrize("origem", ["local", "rede"])
def test_sem_sessao_nada_devolve_conteudo(tmp_path: Path, origem: str) -> None:
    app, _runtime = build_app(tmp_path)
    for path, method, _minimum in guarded(app):
        client = client_for(app) if origem == "local" else lan_client(app)
        response = ask(client, method, path)
        if path.startswith("/api/"):
            assert response.status_code == 401, (method, path)
            assert response.json() == {"detail": "Entre para continuar."}
        else:
            assert response.status_code == 303, (method, path)
            assert response.headers["location"] == "/entrar"
        assert "set-cookie" not in response.headers


@pytest.mark.parametrize("role", ROLES)
def test_cada_rota_com_cada_papel(tmp_path: Path, role: str) -> None:
    app, runtime = build_app(tmp_path)
    checked = {"negado": 0, "aceito": 0}
    for path, method, minimum in guarded(app):
        enough = ROLE_RANKS[role] >= ROLE_RANKS[minimum]
        if enough and path == STREAM:
            continue
        client, csrf = client_with(app, runtime, role)  # cliente e sessão novos a cada par
        status = ask(client, method, path, csrf).status_code
        if enough:
            assert status not in (401, 403) and status < 500, (role, method, path, status)
            checked["aceito"] += 1
        else:
            assert status == 403, (role, method, path, status)
            checked["negado"] += 1
    assert checked["aceito"] >= 5
    assert (checked["negado"] > 0) == (role != ROLE_LOCAL)  # quem só acompanha e quem controla são barrados


def test_rede_desligada_barra_quem_vem_de_fora_mesmo_com_cookie(tmp_path: Path) -> None:
    app, runtime = build_app(tmp_path, web_lan_allow_control=True)
    client, csrf = client_with(app, runtime, ROLE_CONTROL)
    assert client.get("/api/state").status_code == 200
    runtime.store.change(web_lan_access=False)
    for path, method, _minimum in cases(app):  # todas, inclusive as públicas
        response = ask(client, method, path, csrf)
        assert response.status_code == 403, (method, path)
    assert ask(lan_client(app), "GET", "/").status_code == 403  # e sem cookie também
    local, _csrf = client_with(app, runtime, ROLE_LOCAL)
    assert local.get("/api/state").status_code == 200  # esta máquina continua entrando


def test_post_sem_csrf_ou_de_outro_site_e_recusado(tmp_path: Path) -> None:
    app, runtime = build_app(tmp_path)
    posts = [(path, method) for path, method, _minimum in guarded(app) if method == "POST"]
    assert len(posts) >= 4
    for path, method in posts:
        client, csrf = client_with(app, runtime, ROLE_LOCAL)
        assert client.request(method, path, data={}, headers=origin_of(client)).status_code == 403, path
        wrong = client.request(
            method, path, data={CSRF_FIELD: "token-de-outra-sessao"}, headers=origin_of(client)
        )
        assert wrong.status_code == 403, path
        foreign = {"Origin": "http://site-de-fora.example"}
        assert client.request(method, path, data={CSRF_FIELD: csrf}, headers=foreign).status_code == 403, path
        assert client.request(method, path, data={CSRF_FIELD: csrf}).status_code == 403, path  # sem Origin


def test_post_forjado_por_quem_so_acompanha(tmp_path: Path) -> None:
    app, runtime = build_app(tmp_path)
    client, csrf = client_with(app, runtime, ROLE_VIEW)
    assert ask(client, "POST", "/api/teste/controle", csrf).status_code == 403
    assert ask(client, "POST", "/teste/local", csrf).status_code == 403
    assert ask(client, "GET", "/teste/acompanhar").json() == {"role": ROLE_VIEW}
    control, csrf = client_with(app, runtime, ROLE_CONTROL)
    assert ask(control, "POST", "/api/teste/controle", csrf).json() == {"ok": "controle"}
    assert ask(control, "POST", "/teste/local", csrf).status_code == 403  # controle não é local
    local, csrf = client_with(app, runtime, ROLE_LOCAL)
    assert ask(local, "POST", "/teste/local", csrf).json() == {"role": ROLE_LOCAL}


def test_papel_de_rede_muda_na_requisicao_seguinte(tmp_path: Path) -> None:
    app, runtime = build_app(tmp_path)
    client, csrf = client_with(app, runtime, ROLE_CONTROL)
    assert ask(client, "POST", "/api/teste/controle", csrf).status_code == 200
    runtime.store.change(web_lan_allow_control=False)  # o dono desligou o controle pela rede
    assert ask(client, "POST", "/api/teste/controle", csrf).status_code == 403
    assert client.get("/api/state").json()["role"] == ROLE_VIEW


@pytest.mark.parametrize("control", [True, False])
def test_escala_so_para_o_papel_local(tmp_path: Path, control: bool) -> None:
    """O tamanho da interface vale só neste computador; quem entra pela rede vê sempre 100 %."""
    runtime = make_runtime(
        tmp_path,
        web_ui_scale=130,
        web_lan_access=True,
        web_lan_allow_control=control,
        web_password_hash=HASH,
    )
    app = create_app(runtime)
    local = client_for(app)
    login_local(local)
    assert 'class="escala-130' in local.get("/ajuda").text
    remote = lan_client(app)
    login_password(remote)
    page = remote.get("/ajuda")
    assert page.status_code == 200
    assert 'class="escala-100' in page.text and "escala-130" not in page.text

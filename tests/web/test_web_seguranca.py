"""Segurança da web: negação por padrão, papéis, rede, CSRF, Host, tentativas, sessão e cabeçalhos."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Annotated

import pytest
from apoio_web import (
    LAN_SERVER,
    LOCAL_TOKEN,
    PASSWORD,
    client_for,
    csrf_of,
    lan_client,
    login_local,
    login_password,
    make_runtime,
    origin_of,
    post_form,
    quick_hash,
)
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from storio_archiver.web.security import (
    CSP,
    ROLE_CONTROL,
    ROLE_LOCAL,
    Access,
    hash_password,
    host_allowed,
    hostname_of,
    is_loopback,
    origin_matches,
    require_role,
    safe_next,
    verify_password,
)
from storio_archiver.web.server import create_app, iter_routes

PUBLIC = {"/health", "/entrar", "/static"}
M0_ROUTES = {
    ("/", "GET"),
    ("/entrar", "GET"),
    ("/entrar", "POST"),
    ("/sair", "POST"),
    ("/idioma", "POST"),
    ("/health", "GET"),
    ("/api/state", "GET"),
    ("/api/events", "GET"),
    ("/api/events/stream", "GET"),
}


def control_only(access: Annotated[Access, Depends(require_role(ROLE_CONTROL))]) -> dict[str, str]:
    """Rota de teste que exige o papel de controle."""
    return {"role": access.role}


def local_only(access: Annotated[Access, Depends(require_role(ROLE_LOCAL))]) -> dict[str, str]:
    """Rota de teste que exige o papel local."""
    return {"role": access.role}


def lan_app(tmp_path: Path, **settings: object) -> tuple[FastAPI, SimpleNamespace]:
    """Monta um app com acesso pela rede ligado, senha definida e duas rotas de teste."""
    values = {"web_lan_access": True, "web_password_hash": quick_hash(), **settings}
    runtime = make_runtime(tmp_path, **values)
    app = create_app(runtime)
    app.add_api_route("/api/teste/controle", control_only, methods=["POST"])
    app.add_api_route("/api/teste/local", local_only, methods=["GET"])
    return app, runtime


def test_rotas_do_m0_estao_registradas(app: FastAPI) -> None:
    """O percurso das rotas enxerga todas as rotas do contrato do M0."""
    found = {(path, method) for path, methods in iter_routes(app.routes) for method in methods}
    assert M0_ROUTES <= found
    assert "/static" in {path for path, _methods in iter_routes(app.routes)}


def test_toda_rota_sem_sessao_e_negada(app: FastAPI, client: TestClient) -> None:
    """Sem sessão, página redireciona para /entrar e API responde 401; nada devolve conteúdo."""
    checked = 0
    for path, methods in iter_routes(app.routes):
        if path in PUBLIC:
            continue
        for method in methods:
            response = client.request(method, path, headers=origin_of(client))
            if path.startswith("/api/"):
                assert response.status_code == 401, (method, path)
            else:
                assert response.status_code == 303, (method, path)
                assert response.headers["location"] == "/entrar"
            checked += 1
    assert checked >= 6


def test_rota_desconhecida_sem_sessao_nao_revela_nada(client: TestClient) -> None:
    """Um endereço que não existe também cai na entrada (ou 401 na API)."""
    assert client.get("/nao-existe").status_code == 303
    assert client.get("/api/nao-existe").status_code == 401


def test_rotas_publicas_respondem_sem_sessao(client: TestClient) -> None:
    """/health, /entrar e /static dispensam papel; /health só devolve ok, versão e boot_id."""
    health = client.get("/health")
    assert health.status_code == 200
    assert set(health.json()) == {"ok", "version", "boot_id"}
    assert client.get("/entrar").status_code == 200
    assert client.get("/static/css/app.css").status_code == 200


def test_entrada_local_por_token(client: TestClient) -> None:
    """A janela local troca o token por cookie de sessão e ganha o papel local."""
    response = client.get(f"/entrar?token={LOCAL_TOKEN}")
    assert response.status_code == 303
    assert response.headers["location"] == "/"
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "secure" not in cookie
    assert client.get("/").status_code == 200
    state = client.get("/api/state").json()
    assert state["role"] == "local" and state["can_control"] is True


def test_token_errado_e_recusado(client: TestClient) -> None:
    """Token que não confere não abre sessão."""
    assert client.get("/entrar?token=token-errado").status_code == 403
    assert client.get("/").status_code == 303


def test_token_local_nao_vale_pela_rede(tmp_path: Path) -> None:
    """O token da janela só vale para requisição desta máquina."""
    app, _runtime = lan_app(tmp_path)
    remote = lan_client(app)
    assert remote.get(f"/entrar?token={LOCAL_TOKEN}").status_code == 403
    assert remote.get("/api/state").status_code == 401


def test_cookie_secure_em_https(app: FastAPI) -> None:
    """Em HTTPS o cookie de sessão sai com Secure."""
    secure_client = client_for(app, scheme="https")
    response = secure_client.get(f"/entrar?token={LOCAL_TOKEN}")
    assert "secure" in response.headers["set-cookie"].lower()


def test_entrada_por_senha_e_papel_de_acompanhar(tmp_path: Path) -> None:
    """Pela rede, a senha certa dá o papel de somente acompanhar."""
    app, _runtime = lan_app(tmp_path)
    remote = lan_client(app)
    response = login_password(remote)
    assert response.status_code == 303 and response.headers["location"] == "/"
    state = remote.get("/api/state").json()
    assert state["role"] == "remote_view" and state["can_control"] is False
    assert remote.get("/").status_code == 200


def test_senha_errada_nao_entra(tmp_path: Path) -> None:
    """Senha errada devolve 401 com a mensagem e não abre sessão."""
    app, _runtime = lan_app(tmp_path)
    remote = lan_client(app)
    response = login_password(remote, "senha-errada")
    assert response.status_code == 401
    assert "Senha incorreta" in response.text
    assert remote.get("/api/state").status_code == 401


def test_sem_senha_definida_ninguem_entra_por_senha(tmp_path: Path) -> None:
    """Sem hash de senha na configuração, a entrada por senha fica fechada."""
    app, _runtime = lan_app(tmp_path, web_password_hash="")
    remote = lan_client(app)
    page = remote.get("/entrar")
    assert "ainda não foi criada" in page.text and 'name="senha"' not in page.text
    assert login_password(remote, "").status_code == 401
    assert login_password(remote, PASSWORD).status_code == 401


def test_papel_acompanhar_nao_controla(tmp_path: Path) -> None:
    """remote_view recebe 403 em rota de controle; com o controle liberado, passa."""
    app, runtime = lan_app(tmp_path)
    remote = lan_client(app)
    login_password(remote)
    token = csrf_of(remote.get("/").text)
    headers = {**origin_of(remote), "X-CSRF-Token": token}
    assert remote.post("/api/teste/controle", headers=headers).status_code == 403
    runtime.store.change(web_lan_allow_control=True)
    allowed = remote.post("/api/teste/controle", headers=headers)
    assert allowed.status_code == 200 and allowed.json() == {"role": "remote_control"}
    assert remote.get("/api/teste/local").status_code == 403


def test_papel_local_alcanca_tudo(tmp_path: Path) -> None:
    """A janela local passa nas rotas de controle e nas rotas só locais."""
    app, _runtime = lan_app(tmp_path)
    local = client_for(app)
    login_local(local)
    token = csrf_of(local.get("/").text)
    headers = {**origin_of(local), "X-CSRF-Token": token}
    assert local.post("/api/teste/controle", headers=headers).json() == {"role": "local"}
    assert local.get("/api/teste/local").json() == {"role": "local"}


def test_rede_desligada_bloqueia_quem_nao_e_loopback(app: FastAPI) -> None:
    """Com web_lan_access=False, qualquer requisição de fora recebe 403, até as públicas."""
    remote = lan_client(app)
    for path in ("/", "/entrar", "/health", "/api/state", "/static/css/app.css"):
        assert remote.get(path).status_code == 403, path


def test_desligar_a_rede_derruba_sessao_remota(tmp_path: Path) -> None:
    """Desligar o acesso pela rede vale na hora para quem já estava dentro."""
    app, runtime = lan_app(tmp_path)
    remote = lan_client(app)
    login_password(remote)
    assert remote.get("/api/state").status_code == 200
    runtime.store.change(web_lan_access=False)
    assert remote.get("/api/state").status_code == 403


def test_post_sem_token_de_formulario_e_recusado(client: TestClient) -> None:
    """POST sem token, com token errado ou com token de outra sessão recebe 403."""
    login_local(client)
    assert client.post("/idioma", data={"idioma": "en-US"}, headers=origin_of(client)).status_code == 403
    wrong = {"csrf_token": "token-errado", "idioma": "en-US"}
    assert client.post("/idioma", data=wrong, headers=origin_of(client)).status_code == 403
    assert "idioma=" not in client.get("/").headers.get("set-cookie", "")


def test_post_com_token_passa_por_campo_e_por_cabecalho(client: TestClient) -> None:
    """O token vale no campo do formulário e no cabeçalho X-CSRF-Token."""
    login_local(client)
    assert post_form(client, "/idioma", idioma="en-US").status_code == 303
    token = csrf_of(client.get("/").text)
    headers = {**origin_of(client), "X-CSRF-Token": token}
    assert client.post("/idioma", data={"idioma": "pt-BR"}, headers=headers).status_code == 303


def test_post_confere_origin_e_referer(client: TestClient) -> None:
    """Sem Origin nem Referer, ou vindo de outro site, o POST é recusado; Referer da casa serve."""
    login_local(client)
    data = {"csrf_token": csrf_of(client.get("/").text), "idioma": "en-US"}
    assert client.post("/idioma", data=data).status_code == 403
    assert client.post("/idioma", data=data, headers={"Origin": "http://exemplo.invalid"}).status_code == 403
    assert client.post("/idioma", data=data, headers={"Origin": "null"}).status_code == 403
    referer = {"Referer": f"{str(client.base_url).rstrip('/')}/"}
    assert client.post("/idioma", data=data, headers=referer).status_code == 303


def test_entrar_tambem_exige_token_e_origem(tmp_path: Path) -> None:
    """O formulário de senha não aceita POST sem token nem de outra origem."""
    app, _runtime = lan_app(tmp_path)
    remote = lan_client(app)
    page = remote.get("/entrar")
    no_token = remote.post("/entrar", data={"senha": PASSWORD}, headers=origin_of(remote))
    assert no_token.status_code == 303 and no_token.headers["location"] == "/entrar?expirou=1"
    data = {"csrf_token": csrf_of(page.text), "senha": PASSWORD}
    assert remote.post("/entrar", data=data, headers={"Origin": "http://exemplo.invalid"}).status_code == 403
    assert remote.get("/api/state").status_code == 401


@pytest.mark.parametrize(
    "host", ["exemplo.invalid", "exemplo.invalid:8765", "192.168.50.99:8765", "", "a:b:c"]
)
def test_host_invalido_e_recusado(client: TestClient, host: str) -> None:
    """Host que não é localhost, 127.0.0.1, ::1 nem o IP do socket recebe 400."""
    assert client.get("/health", headers={"Host": host}).status_code == 400


@pytest.mark.parametrize("host", ["localhost:8765", "127.0.0.1:8765", "[::1]:8765", "LOCALHOST"])
def test_host_local_e_aceito(client: TestClient, host: str) -> None:
    """Os nomes desta máquina são aceitos, com ou sem porta."""
    assert client.get("/health", headers={"Host": host}).status_code == 200


def test_host_do_ip_do_socket_e_aceito(tmp_path: Path) -> None:
    """Pela rede, vale o IP local do socket que recebeu a conexão."""
    app, _runtime = lan_app(tmp_path)
    assert lan_client(app).get("/health").status_code == 200
    assert host_allowed(f"{LAN_SERVER}:8765", LAN_SERVER)
    assert not host_allowed("testserver", "testserver")


def test_limite_de_tentativas_com_espera_crescente(tmp_path: Path) -> None:
    """Depois de três erros a espera começa e dobra a cada novo erro; a senha certa não fura a espera."""
    app, runtime = lan_app(tmp_path)
    remote = lan_client(app)
    for _attempt in range(3):
        assert login_password(remote, "senha-errada").status_code == 401
    blocked = login_password(remote, PASSWORD)
    assert blocked.status_code == 429 and blocked.headers["retry-after"] == "2"
    assert "Muitas tentativas" in blocked.text
    runtime.clock.advance(2.5)
    assert login_password(remote, "senha-errada").status_code == 401
    second = login_password(remote, PASSWORD)
    assert second.status_code == 429 and second.headers["retry-after"] == "4"
    runtime.clock.advance(4.5)
    assert login_password(remote, PASSWORD).status_code == 303


def test_cabecalhos_de_seguranca_em_toda_resposta(client: TestClient) -> None:
    """CSP, nosniff e Referrer-Policy saem em página, API, estático, erro e recusa."""
    login_local(client)
    responses = [
        client.get("/"),
        client.get("/health"),
        client.get("/entrar"),
        client.get("/api/state"),
        client.get("/static/css/app.css"),
        client.get("/nao-existe"),
        client.get("/health", headers={"Host": "exemplo.invalid"}),
        client.post("/idioma", data={"idioma": "en-US"}),
    ]
    for response in responses:
        assert response.headers["content-security-policy"] == CSP, response.url
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["referrer-policy"] == "same-origin"
    assert "frame-ancestors 'none'" in CSP and "unsafe" not in CSP


def test_sessao_expira_por_inatividade_e_no_prazo_absoluto(tmp_path: Path) -> None:
    """A sessão de rede vence com 30 minutos parada e, de qualquer jeito, em 12 horas."""
    app, runtime = lan_app(tmp_path)
    remote = lan_client(app)
    login_password(remote)
    runtime.clock.advance(29 * 60)
    assert remote.get("/api/state").status_code == 200
    runtime.clock.advance(31 * 60)
    assert remote.get("/api/state").status_code == 401
    login_password(remote)
    for _step in range(25):
        runtime.clock.advance(29 * 60)
        remote.get("/api/state")
    assert remote.get("/api/state").status_code == 401


def test_sair_encerra_a_sessao(tmp_path: Path) -> None:
    """Sair apaga a sessão no servidor e leva para a entrada."""
    app, _runtime = lan_app(tmp_path)
    remote = lan_client(app)
    login_password(remote)
    response = post_form(remote, "/sair")
    assert response.status_code == 303 and response.headers["location"] == "/entrar"
    assert remote.get("/api/state").status_code == 401


def test_idioma_nao_redireciona_para_fora(client: TestClient) -> None:
    """O campo next só aceita caminho local."""
    login_local(client)
    assert post_form(client, "/idioma", idioma="en-US", next="//exemplo.invalid/x").headers["location"] == "/"
    assert (
        post_form(client, "/idioma", idioma="en-US", next="https://exemplo.invalid").headers["location"]
        == "/"
    )
    assert post_form(client, "/idioma", idioma="en-US", next="/?a=1").headers["location"] == "/?a=1"
    assert safe_next("/\\exemplo") == "/" and safe_next(None) == "/"


def test_hash_e_verificacao_de_senha() -> None:
    """O hash tem o formato scrypt$n$r$p$salt$hash, muda a cada vez e só confere com a senha certa."""
    first = hash_password("senha-sintetica-1", n=2**10)
    second = hash_password("senha-sintetica-1", n=2**10)
    parts = first.split("$")
    assert parts[:4] == ["scrypt", "1024", "8", "1"] and len(parts) == 6
    assert first != second
    assert verify_password("senha-sintetica-1", first)
    assert not verify_password("senha-sintetica-2", first)
    assert not verify_password("", first)
    assert verify_password("senha-padrão-ç", hash_password("senha-padrão-ç")) is True


@pytest.mark.parametrize(
    "stored",
    [
        "",
        "texto",
        "scrypt$1024$8$1$zz$zz",
        "scrypt$0$8$1$00$00",
        "scrypt$999999999$8$1$00$00",
        "md5$1$2$3$00$00",
    ],
)
def test_hash_malformado_nunca_confere(stored: str) -> None:
    """Hash vazio, torto ou com custo absurdo devolve False sem lançar."""
    assert verify_password("qualquer-senha", stored) is False


def test_senha_vazia_nao_gera_hash() -> None:
    """Não existe hash de senha vazia."""
    with pytest.raises(ValueError):
        hash_password("")


def test_ajudantes_de_host_e_origem() -> None:
    """Os ajudantes entendem porta, colchetes, IPv6 e origem de outro site."""
    assert hostname_of("[::1]:8765") == "::1" and hostname_of("Localhost:80") == "localhost"
    assert hostname_of("localhost:abc") == ""
    assert is_loopback("127.0.0.1") and is_loopback("::1") and is_loopback("::ffff:127.0.0.1")
    assert not is_loopback("192.168.50.77") and not is_loopback(None) and not is_loopback("testclient")
    assert origin_matches("http://127.0.0.1:8765", None, "127.0.0.1:8765")
    assert origin_matches(None, "http://127.0.0.1:8765/pagina", "127.0.0.1:8765")
    assert not origin_matches("http://127.0.0.1:9999", None, "127.0.0.1:8765")
    assert not origin_matches(None, None, "127.0.0.1:8765")
    assert not origin_matches("file:///tmp/x.html", None, "127.0.0.1:8765")


def test_papel_desconhecido_e_erro_de_programacao() -> None:
    """require_role só aceita os três papéis do contrato."""
    with pytest.raises(ValueError):
        require_role("administrador")


def test_token_local_vai_para_o_mascarador_e_nao_para_o_log(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """O token da janela é entregue ao mascarador e o log da requisição não leva a query."""
    runtime = make_runtime(tmp_path)
    hidden: list[str] = []
    runtime.redactor = SimpleNamespace(redact=str, add=hidden.append)
    client = client_for(create_app(runtime))
    with caplog.at_level("DEBUG", logger="storio.archiver.web"):
        login_local(client)
        client.get("/")
    assert hidden == [LOCAL_TOKEN]
    records = [r for r in caplog.records if getattr(r, "code", "") == "WEB-REQUEST"]
    assert len(records) == 2
    logged = " ".join(f"{r.getMessage()} {getattr(r, 'dev', '')}" for r in caplog.records)
    assert LOCAL_TOKEN not in logged and "GET /entrar status=303" in logged and "papel=local" in logged

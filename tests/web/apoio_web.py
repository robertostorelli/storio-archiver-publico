"""Apoio dos testes da web: dublê do runtime (EventBus real) e atalhos para entrar e ler páginas."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from apoio_servicos import FakeServices
from fastapi import FastAPI
from fastapi.testclient import TestClient

from storio_archiver.core.clock import FakeClock
from storio_archiver.core.events import EventBus
from storio_archiver.core.paths import build_paths
from storio_archiver.web.security import hash_password

LOCAL_TOKEN = "token-local-sintetico-0123456789"
PASSWORD = "senha-sintetica-de-teste"
LOOPBACK = "127.0.0.1"
LAN_SERVER = "192.168.50.10"
LAN_CLIENT = "192.168.50.77"
PORT = 8765
CSRF_META = re.compile(r'<meta name="csrf-token" content="([^"]*)">')
DEFAULTS = {
    "web_port": PORT,
    "web_lan_access": False,
    "web_lan_allow_control": False,
    "web_password_hash": "",
    "web_https": False,
    "web_language": "pt-BR",
    "web_ui_scale": 100,
    "debug": False,
}


class FakeStore:
    """Configuração viva de mentira: devolve o instantâneo atual e deixa trocar valores."""

    def __init__(self, **values: Any) -> None:
        """Começa com os padrões mais os valores informados."""
        self.settings = SimpleNamespace(**{**DEFAULTS, **values})

    def current(self) -> SimpleNamespace:
        """Devolve o instantâneo atual."""
        return self.settings

    def change(self, **values: Any) -> None:
        """Troca valores, como se a pessoa tivesse mexido nas Configurações."""
        self.settings = SimpleNamespace(**{**vars(self.settings), **values})


def quick_hash(password: str = PASSWORD) -> str:
    """Gera um hash scrypt barato (n pequeno) para os testes não demorarem."""
    return hash_password(password, n=2**10)


def make_runtime(data_dir: Path, clock: Any = None, mode: str = "window", **settings: Any) -> SimpleNamespace:
    """Monta o dublê do runtime com barramento real, relógio falso e os serviços de mentira."""
    clock = clock or FakeClock()
    paths = build_paths(str(data_dir), {})
    store = FakeStore(**settings)
    services = FakeServices(mode=mode, store=store, config_file=paths.config_file, folder=paths.logs_dir)
    runtime = SimpleNamespace(
        version="3.0.0.teste",
        paths=paths,
        store=store,
        bus=EventBus(clock),
        clock=clock,
        redactor=SimpleNamespace(redact=str),
        logging=SimpleNamespace(levels=dict),
        local_token=LOCAL_TOKEN,
        mode=mode,
        services=services,
    )
    services.runtime = runtime
    return runtime


def client_for(
    app: FastAPI, host: str = LOOPBACK, client_ip: str = LOOPBACK, scheme: str = "http"
) -> TestClient:
    """Cria um cliente de teste que chega de `client_ip` pedindo o Host `host`."""
    return TestClient(
        app,
        base_url=f"{scheme}://{host}:{PORT}",
        client=(client_ip, 50000),
        follow_redirects=False,
    )


def lan_client(app: FastAPI) -> TestClient:
    """Cria um cliente que chega pela rede local."""
    return client_for(app, host=LAN_SERVER, client_ip=LAN_CLIENT)


def origin_of(client: TestClient) -> dict[str, str]:
    """Devolve o cabeçalho Origin da própria página (o que o navegador mandaria)."""
    return {"Origin": str(client.base_url).rstrip("/")}


def csrf_of(html: str) -> str:
    """Extrai o token de formulário da página."""
    found = CSRF_META.search(html)
    return found.group(1) if found else ""


def login_local(client: TestClient) -> None:
    """Entra como a janela local, trocando o token pelo cookie de sessão."""
    response = client.get(f"/entrar?token={LOCAL_TOKEN}")
    assert response.status_code == 303, response.text


def login_password(client: TestClient, password: str = PASSWORD) -> Any:
    """Entra com senha pelo formulário e devolve a resposta do POST."""
    page = client.get("/entrar")
    data = {"csrf_token": csrf_of(page.text), "senha": password}
    return client.post("/entrar", data=data, headers=origin_of(client))


def post_form(client: TestClient, path: str, **fields: str) -> Any:
    """Faz um POST de formulário com o token da página inicial e o Origin corretos."""
    token = csrf_of(client.get("/").text)
    return client.post(path, data={"csrf_token": token, **fields}, headers=origin_of(client))


FORM_TOKEN = re.compile(r'name="form_token" value="([^"]*)"')


def form_token_of(html: str) -> str:
    """Extrai o primeiro token de uso único da página (qualquer um vale para qualquer formulário)."""
    found = FORM_TOKEN.search(html)
    return found.group(1) if found else ""


def act(client: TestClient, path: str, page: str = "/gravacao", accept: str = "", **fields: str) -> Any:
    """Abre a página, pega o csrf_token e um form_token dela e faz o POST da ação com o Origin certo."""
    html = client.get(page).text
    data = {"csrf_token": csrf_of(html), "form_token": form_token_of(html), **fields}
    headers = origin_of(client)
    if accept:
        headers["Accept"] = accept
    return client.post(path, data=data, headers=headers)


def local_app(runtime: SimpleNamespace) -> TestClient:
    """Cliente desta máquina já com a sessão local (o papel que alcança tudo)."""
    from storio_archiver.web.server import create_app

    client = client_for(create_app(runtime))
    login_local(client)
    return client


def lan_app(tmp_path: Path, control: bool, **settings: Any) -> tuple[SimpleNamespace, TestClient]:
    """Runtime com a rede ligada e um cliente de rede já entrado com senha (com ou sem controle)."""
    from storio_archiver.web.server import create_app

    runtime = make_runtime(
        tmp_path,
        web_lan_access=True,
        web_lan_allow_control=control,
        web_password_hash=quick_hash(),
        **settings,
    )
    client = lan_client(create_app(runtime))
    login_password(client)
    return runtime, client


def stretched(text: str) -> str:
    """Alonga um texto em 35 % (os campos {nome} ficam), para provar que a tela aguenta o inglês."""
    return text + " " + "x" * math.ceil(0.35 * len(text))


def stretched_locales(folder: Path) -> Path:
    """Escreve em `folder/en` um catálogo em que toda tradução é o português alongado em 35 %."""
    from storio_archiver.web.i18n import load_catalog

    source = Path(__file__).resolve().parents[2] / "src" / "storio_archiver" / "web" / "locales" / "en"
    catalog = {key: stretched(key) for key in load_catalog(source)}
    (folder / "en").mkdir(parents=True, exist_ok=True)
    (folder / "en" / "alongado.json").write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")
    return folder

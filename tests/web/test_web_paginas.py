"""HTML das páginas: um h1, ids únicos, nada inline, landmarks, a página inicial (Gravação) e idiomas."""

from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace

import pytest
from apoio_web import client_for, lan_client, login_local, login_password, make_runtime, post_form, quick_hash
from fastapi import FastAPI
from fastapi.testclient import TestClient

from storio_archiver.web.server import create_app
from storio_archiver.web.state_texts import with_texts
from storio_archiver.web.templating import ui_scale

VOID = {"meta", "link", "img", "input", "br", "hr", "path", "circle", "rect"}


class Outline(HTMLParser):
    """Leitor simples de HTML: guarda tags, atributos e o texto dentro de <script> e <style>."""

    def __init__(self) -> None:
        """Começa sem nada lido."""
        super().__init__(convert_charrefs=True)
        self.tags: list[tuple[str, dict[str, str | None]]] = []
        self.inline: list[tuple[str, str]] = []
        self._open: str = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Registra cada tag aberta com os atributos."""
        self.tags.append((tag, dict(attrs)))
        self._open = tag if tag in ("script", "style") else ""

    def handle_endtag(self, tag: str) -> None:
        """Fecha o acompanhamento de <script> e <style>."""
        self._open = ""

    def handle_data(self, data: str) -> None:
        """Guarda o conteúdo escrito dentro de <script> ou <style>."""
        if self._open and data.strip():
            self.inline.append((self._open, data))

    def count(self, tag: str) -> int:
        """Conta quantas vezes a tag aparece."""
        return sum(1 for name, _attrs in self.tags if name == tag)

    def attr_values(self, name: str) -> list[str]:
        """Lista os valores de um atributo em toda a página."""
        return [attrs[name] or "" for _tag, attrs in self.tags if name in attrs]


def outline(html: str) -> Outline:
    """Lê o HTML e devolve o resumo."""
    reader = Outline()
    reader.feed(html)
    return reader


def assert_clean_html(html: str, landmarks: tuple[str, ...]) -> Outline:
    """Confere as regras que valem para toda página."""
    page = outline(html)
    assert html.lstrip().lower().startswith("<!doctype html>")
    assert page.count("h1") == 1
    ids = page.attr_values("id")
    assert len(ids) == len(set(ids)), sorted(i for i in ids if ids.count(i) > 1)
    assert page.attr_values("style") == []
    assert page.count("style") == 0
    assert page.inline == []
    scripts = [attrs for tag, attrs in page.tags if tag == "script"]
    assert scripts and all(attrs.get("src", "").startswith("/static/js/") for attrs in scripts)
    assert not any(name.startswith("on") for _tag, attrs in page.tags for name in attrs)
    for tag in landmarks:
        assert page.count(tag) >= 1, tag
    assert page.count("main") == 1
    html_tag = next(attrs for tag, attrs in page.tags if tag == "html")
    assert html_tag["lang"] in ("pt-BR", "en-US")
    stylesheets = [a["href"] for t, a in page.tags if t == "link" and a.get("rel") == "stylesheet"]
    assert len(stylesheets) == 1 and stylesheets[0].startswith("/static/css/app.css")
    preloads = [a["href"] for t, a in page.tags if t == "link" and a.get("rel") == "preload"]
    assert {"/static/fonts/plexsans.woff2", "/static/fonts/sora.woff2"} <= set(preloads)
    for tag, attrs in page.tags:
        if tag == "form" and (attrs.get("method") or "").lower() == "post":
            assert 'name="csrf_token"' in html
        if tag == "img":
            assert attrs.get("alt") is not None
    return page


def home(client: TestClient) -> str:
    """Entra como janela local e devolve o HTML da página inicial (a Gravação)."""
    login_local(client)
    response = client.get("/")
    assert response.status_code == 200
    return response.text


def test_pagina_inicial_tem_html_limpo(client: TestClient) -> None:
    """Página inicial: um h1, ids únicos, sem style nem script inline, com header, nav, aside e main."""
    page = assert_clean_html(home(client), ("header", "nav", "aside", "main"))
    assert "log" in page.attr_values("role")
    assert page.count("h2") >= 7


def test_entrar_tem_html_limpo(tmp_path: Path) -> None:
    """Entrar: mesma limpeza, com e sem senha definida e com mensagem de erro."""
    app = create_app(make_runtime(tmp_path, web_lan_access=True, web_password_hash=quick_hash()))
    remote = lan_client(app)
    page = assert_clean_html(remote.get("/entrar").text, ("header", "nav", "main"))
    assert "password" in page.attr_values("type")
    wrong = login_password(remote, "senha-errada")
    assert_clean_html(wrong.text, ("main",))
    assert "alert" in outline(wrong.text).attr_values("role")
    empty = client_for(create_app(make_runtime(tmp_path)))
    assert_clean_html(empty.get("/entrar").text, ("main",))


def test_sessao_expirada_tem_titulo_proprio(tmp_path: Path) -> None:
    """Entrada com ?expirou=1: aviso amarelo com o título «Sua sessão expirou»; sem ela, nada disso."""
    app = create_app(make_runtime(tmp_path, web_lan_access=True, web_password_hash=quick_hash()))
    remote = lan_client(app)
    expired = remote.get("/entrar?expirou=1").text
    assert '<div class="aviso atencao" role="status">' in expired and "Sua sessão expirou" in expired
    assert_clean_html(expired, ("main",))
    assert "Sua sessão expirou" not in remote.get("/entrar").text


def test_erro_tem_html_limpo(client: TestClient) -> None:
    """Página de erro (404 logado e 400 de Host inválido): mesma limpeza."""
    denied = client.get("/health", headers={"Host": "exemplo.invalid"})
    assert denied.status_code == 400
    assert_clean_html(denied.text, ("main",))
    login_local(client)
    missing = client.get("/nao-existe")
    assert missing.status_code == 404
    assert_clean_html(missing.text, ("main",))
    assert "Página não encontrada" in missing.text and "Voltar ao início" in missing.text


def test_pagina_inicial_e_a_gravacao_com_os_quatro_numeros(
    runtime: SimpleNamespace, client: TestClient
) -> None:
    """ "/" mostra a Gravação: os quatro números, o item atual, o agendador, a configuração e o console."""
    runtime.bus.publish("START")
    html = home(client)
    assert "<h1>Gravação</h1>" in html and "<h1>Gravação</h1>" in client.get("/gravacao").text
    for text in (
        "Progresso geral",
        "Tamanho / arquivos",
        "Velocidade de gravação",
        "Tempo restante",
        "Item Atual: Nenhum em execução",
        "Aguardando início do processo...",
        "Agendador",
        "Configuração carregada",
        "Console de log",
        "Desconectado do servidor, tentando de novo…",
        "Atualizar",
        f'data-cursor="{runtime.bus.boot_id}:1"',
        'data-pagina="gravacao"',
    ):
        assert text in html, text
    assert len(re.findall(r'class="numero[ "]', html)) == 4
    assert 'id="faixa-desconectado" role="status">' in html and "data-tentar-agora" in html


def test_sem_configuracao_avisa_e_leva_para_configuracoes(
    runtime: SimpleNamespace, client: TestClient
) -> None:
    """Sem config.ini aparece "Configuração não encontrada" com o link; com o arquivo, o aviso se esconde."""
    html = home(client)
    assert "Configuração não encontrada" in html and 'href="/configuracoes"' in html
    assert 'data-esconde="settings.config_exists">' in html
    runtime.paths.config_file.write_text("[General]\ndebug = false\n", encoding="utf-8")
    html = client.get("/").text
    assert 'data-esconde="settings.config_exists" hidden>' in html


def test_console_mostra_linhas_escapadas_e_por_nivel(runtime: SimpleNamespace, client: TestClient) -> None:
    """As linhas do console da execução saem no HTML, escapadas, com a classe do nível."""
    archive = runtime.services.archive
    runtime.bus.publish("LOG_LINE", {"line": "x", "level": "INFO"}, topic="log")
    runtime.bus.publish("LOG_LINE", {"line": "y", "level": "INFO"}, topic="log")
    archive.lines = [
        {"seq": 1, "line": "<b>linha</b> & cia", "level": "ERROR"},
        {"seq": 2, "line": "nível estranho", "level": "x' onload='y"},
    ]
    html = home(client)
    assert '<div class="log-linha nivel-error">&lt;b&gt;linha&lt;/b&gt; &amp; cia</div>' in html
    assert '<div class="log-linha nivel-info">nível estranho</div>' in html
    assert "<b>linha</b>" not in html and "onload" not in html
    assert "2 linhas" in html and 'id="console-vazio" hidden' in html


def test_console_vazio_tem_estado_desenhado(client: TestClient) -> None:
    """Sem linhas, o console mostra o estado vazio."""
    html = home(client)
    assert "Nenhuma linha ainda" in html and 'id="console-vazio">' in html


def test_menu_e_pagina_inicial_sao_a_gravacao(client: TestClient) -> None:
    """Sem Início: o menu aponta para /gravacao, ativo em "/" e "/gravacao"; o que existe vem ligado."""
    html = home(client)
    assert '<a class="menu-item ativo" href="/gravacao" aria-current="page">' in html
    assert "menu-item desligado" not in html
    for href in ("/varredura", "/log", "/configuracoes", "/ajuda"):
        assert f'class="menu-item" href="{href}"' in html, href
    assert 'href="/"' not in html.split('<nav class="menu"')[1].split("</nav>")[0]
    assert "Monitor P5" not in html
    assert 'action="/sair"' not in html
    assert '<a class="menu-item ativo" href="/gravacao" aria-current="page">' in client.get("/gravacao").text
    assert "Início" not in html


def test_menu_com_debug_e_pela_rede(tmp_path: Path) -> None:
    """Com debug aparece o Monitor P5; quem entra pela rede vê o botão Sair e a etiqueta de só acompanhar."""
    runtime = make_runtime(tmp_path, debug=True, web_lan_access=True, web_password_hash=quick_hash())
    remote = lan_client(create_app(runtime))
    login_password(remote)
    html = remote.get("/").text
    assert "Monitor P5" in html and 'action="/sair"' in html
    assert "Rede, somente acompanhar" in html and "Somente acompanhar" in html
    assert "Ligado, somente acompanhar" in remote.get("/configuracoes").text


def test_idioma_troca_para_ingles_e_volta(client: TestClient) -> None:
    """POST /idioma grava o cookie; a página sai em inglês, com datas e textos traduzidos."""
    login_local(client)
    response = post_form(client, "/idioma", idioma="en-US")
    cookie = response.headers["set-cookie"]
    assert "idioma=en-US" in cookie and "Max-Age=31536000" in cookie
    html = client.get("/").text
    assert '<html lang="en-US"' in html
    for text in ("Recording", "Overall progress", "Scheduler", "Log console", "Idle", "Start real recording"):
        assert text in html, text
    assert "Progresso geral" not in html
    post_form(client, "/idioma", idioma="pt-BR")
    assert '<html lang="pt-BR"' in client.get("/").text


def test_idioma_padrao_vem_da_configuracao(tmp_path: Path) -> None:
    """Sem cookie, vale settings.web_language; na entrada, o link troca o idioma."""
    client = client_for(create_app(make_runtime(tmp_path, web_language="en-US")))
    assert '<html lang="en-US"' in client.get("/entrar").text
    switched = client.get("/entrar?idioma=pt-BR")
    assert switched.status_code == 303 and "idioma=pt-BR" in switched.headers["set-cookie"]
    assert '<html lang="pt-BR"' in client.get("/entrar").text
    assert 'href="/entrar?idioma=en-US"' in client.get("/entrar").text


@pytest.mark.parametrize(
    ("value", "expected"), [(90, 90), (100, 100), (115, 115), (130, 130), (150, 150), (75, 100), ("150", 100)]
)
def test_escala_da_interface(tmp_path: Path, value: object, expected: int) -> None:
    """A classe do <html> segue settings.web_ui_scale para o papel local; fora da lista vira 100."""
    assert ui_scale(value) == expected
    client = client_for(create_app(make_runtime(tmp_path, web_ui_scale=value)))
    login_local(client)
    assert f'class="escala-{expected} sem-js"' in client.get("/ajuda").text


def test_estado_do_momento(runtime: SimpleNamespace, client: TestClient) -> None:
    """/api/state devolve versão, cursor, hora do servidor e o que o acesso pode."""
    login_local(client)
    runtime.bus.publish("START")
    state = client.get("/api/state").json()
    assert state == {
        "version": runtime.version,
        "boot_id": runtime.bus.boot_id,
        "cursor": f"{runtime.bus.boot_id}:1",
        "mode": "window",
        "role": "local",
        "can_control": True,
        "language": "pt-BR",
        "now": "2026-01-01T12:00:00",
        "debug": False,
        "config_exists": False,
        "app": with_texts(runtime.services.snapshot()),
    }
    assert set(state["app"]) == {
        "flow",
        "scan",
        "settings",
        "connection",
        "schedule",
        "warnings",
        "listeners",
        "degraded",
    }
    assert state["app"]["flow"]["phase"] == "idle"


def test_estaticos_servem_css_js_fontes_e_imagens(app: FastAPI, client: TestClient) -> None:
    """Os arquivos da marca foram copiados e saem com o tipo e o cache certos."""
    expected = {
        "/static/css/app.css": "text/css",
        "/static/js/app.js": "javascript",
        "/static/js/eventos.js": "javascript",
        "/static/img/icon.png": "image/png",
        "/static/img/storio-logo-app.png": "image/png",
        "/static/fonts/sora.woff2": "font/woff2",
        "/static/fonts/plexsans.woff2": "font/woff2",
        "/static/fonts/plexmono-400.woff2": "font/woff2",
    }
    for path, kind in expected.items():
        response = client.get(path)
        assert response.status_code == 200, path
        assert kind in response.headers["content-type"], path
    assert client.get("/static/css/app.css").headers["cache-control"] == "no-cache"
    assert "max-age" in client.get("/static/fonts/sora.woff2").headers["cache-control"]
    assert client.get("/").headers.get("cache-control", "no-store") == "no-store"


# ------------------------------------------------------------------------------------- M3

PAGES = ("/gravacao", "/varredura", "/monitor", "/log", "/configuracoes", "/ajuda")
AREAS = {
    "/gravacao": (
        "gravacao",
        ("cab", "avisos", "resultado", "numeros", "item", "acoes", "agendador", "console", "config"),
    ),
    "/varredura": (
        "varredura",
        ("cab", "avisos", "aviso-varredura", "entrada", "progresso", "numeros", "acoes", "tabela"),
    ),
    "/monitor": ("monitor", ("cab", "avisos", "status", "comandos", "resposta", "historico")),
    "/log": ("log", ("cab", "avisos", "filtro", "nivel", "historico")),
    "/configuracoes": (
        "configuracoes",
        ("cab", "avisos", "aparelho", "interface", "depuracao", "rede", "senha", "https", "nivel", "demais"),
    ),
    "/ajuda": ("ajuda", ("cab", "avisos", "sumario", "manual", "novidades", "sobre", "atalhos")),
}
AREA = re.compile(r'<(?:section|div|header|nav)[^>]*class="(?:[^"]* )?area-([a-z-]+)[ "]')


def debug_client(tmp_path: Path) -> tuple[SimpleNamespace, TestClient]:
    """Runtime com debug (todas as seis páginas existem) e um cliente local já entrado."""
    runtime = make_runtime(tmp_path, debug=True)
    runtime.paths.config_file.write_text("[General]\n", encoding="utf-8")
    client = client_for(create_app(runtime))
    login_local(client)
    return runtime, client


@pytest.mark.parametrize("path", PAGES)
def test_paginas_no_bento_com_as_areas_na_ordem(tmp_path: Path, path: str) -> None:
    """PAR-148: raiz «bento pagina-<nome>» e cada bloco com area-<nome>, na ordem de leitura do contrato."""
    _runtime, client = debug_client(tmp_path)
    html = client.get(path).text
    name, areas = AREAS[path]
    assert re.search(rf'<div class="bento pagina-{name}(?: [a-z-]+)?" id="pagina"', html), path
    found = [area for area in AREA.findall(html) if area in areas]
    assert found == list(areas), path


@pytest.mark.parametrize("part", ["flow", "scan", "settings", "connection"])
def test_toda_pagina_renderiza_com_parte_degradada(tmp_path: Path, part: str) -> None:
    """Parte do retrato que falhou: as seis páginas renderizam com o padrão e mostram o aviso amarelo."""
    runtime, client = debug_client(tmp_path)
    runtime.services.fail_parts = {part}
    notice = "Parte desta página não pôde ser lida agora."
    for path in PAGES:
        response = client.get(path)
        assert response.status_code == 200, (part, path)
        found = re.search(
            r'<div class="aviso atencao" role="status" data-mostra="degraded"( hidden)?>', response.text
        )
        assert found and found.group(1) is None and notice in response.text, (part, path)
    runtime.services.fail_parts = set()
    assert 'data-mostra="degraded" hidden>' in client.get("/gravacao").text

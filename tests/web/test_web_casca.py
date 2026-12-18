"""Casca da interface (área A do M3): marca e versão, situação na barra, cabeçalho, #anuncio e #atalhos."""

from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from apoio_web import lan_app, local_app, make_runtime

from storio_archiver.web.i18n import load_catalog

LOCALES = Path(__file__).resolve().parents[2] / "src" / "storio_archiver" / "web" / "locales" / "en"
CASCA_KEYS = (
    "Situação",
    "P5",
    "Programado para {inicio}",
    "Gravando no horário",
    "Ligado, nada programado",
    "Atalhos de teclado",
    "Mostrar os atalhos",
    "Ir para a Gravação",
    "Ir para a Varredura",
    "Ir para o Log",
    "Ir para as Configurações",
    "Ir para a Ajuda",
    "Ir para o Monitor P5",
    "Ir para a busca",
    "Fechar o diálogo ou a gaveta",
    "Mover entre as linhas da tabela",
    "Primeira e última linha",
    "Marcar ou desmarcar a linha",
    "Etapa: {passo}",
    "{rotulo}: {pct}%",
    "Desatualizado",
    "Fechar",
    "Atalhos de uma tecla ligados",
)


def page(runtime: SimpleNamespace, path: str = "/ajuda") -> str:
    """Abre uma página como a janela local e devolve o HTML."""
    response = local_app(runtime).get(path)
    assert response.status_code == 200, response.text[:400]
    return response.text


def scheduler(runtime: SimpleNamespace, enabled: bool) -> None:
    """Põe o agendador e o texto do SSH no retrato de configurações do dublê."""
    runtime.services.settings.extra.update(
        scheduler_enabled=enabled,
        scheduler_start="21:00",
        scheduler_end="06:00",
        ssh_text="Ativa (operador@192.0.2.11)",
    )


def test_barra_tem_logo_archiver_e_versao(tmp_path: Path) -> None:
    """PAR-199: logo do Storio, pílula Archiver e a versão na barra; símbolo para o trilho."""
    runtime = make_runtime(tmp_path)
    html = page(runtime)
    aside = html[html.index('<aside class="lateral"') : html.index("</aside>")]
    assert 'class="marca-logo" src="/static/img/storio-logo-app.png" alt="Storio"' in aside
    assert 'class="marca-simbolo" src="/static/img/icon.png" alt="Storio"' in aside
    assert '<span class="marca-produto">Archiver</span>' in aside
    assert f'<span class="marca-versao">{runtime.version}</span>' in aside


def test_situacao_do_p5_e_do_agendador_na_barra(tmp_path: Path) -> None:
    """A caixa de estado traz o P5 (settings.ssh_text) e o agendador ligado com a janela, ao vivo."""
    runtime = make_runtime(tmp_path)
    scheduler(runtime, enabled=True)
    html = page(runtime)
    assert '<dl class="estado-situacao" aria-label="Situação">' in html
    assert re.search(r'data-texto="settings.ssh_text" data-traduz>Ativa \(operador@192.0.2.11\)</dd>', html)
    assert '<span data-mostra-igual="schedule.summary:unarmed">Ligado, nada programado</span>' in html
    armed = re.search(
        r'<span data-mostra-igual="schedule.summary:armed" hidden>(.*?)</span>\s*<span', html, re.S
    )
    assert armed and "Programado para " in armed.group(1)
    assert '<span class="mono" data-texto="settings.scheduler_start">21:00</span>' in armed.group(1)
    assert '<span data-mostra-igual="schedule.summary:off" hidden>Desligado</span>' in html


def test_agendador_desligado_e_em_ingles(tmp_path: Path) -> None:
    """Agendador desligado mostra a frase certa; em inglês a caixa usa o catálogo casca.json."""
    runtime = make_runtime(tmp_path, web_language="en-US")
    scheduler(runtime, enabled=False)
    html = page(runtime)
    assert '<span data-mostra-igual="schedule.summary:off">Off</span>' in html
    assert re.search(r'<span data-mostra-igual="schedule.summary:armed" hidden>Scheduled for <span', html)
    assert ">On, nothing scheduled<" in html and 'aria-label="Status"' in html
    assert ">Keyboard shortcuts</h2>" in html and ">Out of date<" in html


def test_somente_acompanhar_na_caixa_de_estado(tmp_path: Path) -> None:
    """Quem só acompanha vê a etiqueta na caixa de estado da barra e no cabeçalho; a janela local não."""
    _runtime, client = lan_app(tmp_path / "rede", control=False)
    html = client.get("/ajuda").text
    assert html.count("Somente acompanhar") >= 2 and "estado-somente" in html
    local = page(make_runtime(tmp_path / "local"))
    assert "estado-somente" not in local


def test_landmarks_da_casca(tmp_path: Path) -> None:
    """Um banner (a barra de topo), o menu com a navegação principal, um main e o item atual marcado."""
    html = page(make_runtime(tmp_path), "/gravacao")
    assert html.count('role="banner"') == 1 and '<header class="topo" role="banner">' in html
    assert '<aside class="lateral" id="menu" aria-label="Menu">' in html
    assert '<nav class="menu" aria-label="Principal">' in html
    assert html.count("<main") == 1 and 'id="conteudo"' in html
    assert 'href="/gravacao" aria-current="page"' in html
    assert 'aria-current="true" disabled' in html


def test_cabecalho_area_cab_com_desatualizado(tmp_path: Path) -> None:
    """O cabeçalho da página é a área cab, com um h1 e a etiqueta "Desatualizado" (escondida pelo CSS)."""
    html = page(make_runtime(tmp_path), "/gravacao")
    assert '<div class="pagina-cabecalho area-cab">' in html and html.count("<h1") == 1
    assert '<span class="etiqueta atencao etiqueta-desatualizado">' in html


def test_raiz_da_pagina_aponta_o_catalogo_de_textos(tmp_path: Path) -> None:
    """A raiz (#pagina) leva data-textos-url com a versão, para o textos.js buscar o catálogo."""
    runtime = make_runtime(tmp_path)
    html = page(runtime, "/gravacao")
    assert f'data-textos-url="/api/textos?v={runtime.version}"' in html


def test_regiao_de_anuncio_unica(tmp_path: Path) -> None:
    """Uma só região aria-live polite (#anuncio), com os modelos do passo e do percentual."""
    html = page(make_runtime(tmp_path))
    assert html.count('id="anuncio"') == 1
    assert (
        '<div id="anuncio" class="sr-only" role="status" aria-live="polite" aria-atomic="true" '
        'data-t-passo="Etapa: {passo}" data-t-percentual="{rotulo}: {pct}%"></div>'
    ) in html


@pytest.mark.parametrize("debug", [False, True])
def test_dialogo_de_atalhos(tmp_path: Path, debug: bool) -> None:
    """#atalhos tem título, a lista (g m só com debug), a caixa de desligar e o Fechar com foco."""
    html = page(make_runtime(tmp_path, debug=debug))
    dialog = html[
        html.index('<dialog id="atalhos"') : html.index("</dialog>", html.index('<dialog id="atalhos"'))
    ]
    assert (
        'aria-labelledby="atalhos-titulo"' in dialog
        and '<h2 id="atalhos-titulo">Atalhos de teclado</h2>' in dialog
    )
    assert '<dl class="atalhos">' in dialog and "Ir para a Gravação" in dialog
    assert ("Ir para o Monitor P5" in dialog) is debug
    assert "data-atalhos-ligados checked>Atalhos de uma tecla ligados</label>" in dialog
    assert 'value="fechar" autofocus>Fechar</button>' in dialog
    assert 'data-abre-dialogo="atalhos"' in html


def test_parcial_de_atalhos_e_so_a_lista() -> None:
    """_atalhos.html entra duas vezes na Ajuda: só a <dl>, sem id, sem título e sem caixa."""
    text = (LOCALES.parents[1] / "templates" / "_atalhos.html").read_text(encoding="utf-8")
    assert ' id="' not in text and "<h" not in text and "checkbox" not in text
    assert text.count('<dl class="atalhos">') == 1


def test_chaves_da_casca_traduzidas() -> None:
    """Toda chave nova da área A está em casca.json, com os mesmos campos {nome} da original."""
    catalog = load_catalog(LOCALES)
    own = (LOCALES / "casca.json").read_text(encoding="utf-8")
    for key in CASCA_KEYS:
        assert key in catalog and f'"{key}"' in own, key
        assert sorted(re.findall(r"\{(\w+)\}", key)) == sorted(re.findall(r"\{(\w+)\}", catalog[key])), key

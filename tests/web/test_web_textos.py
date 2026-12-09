"""Textos de estado em dois idiomas: i18n nos retratos, /api/textos, células, descrição de código e JS."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from apoio_servicos import carregar_retrato
from apoio_web import local_app, login_local, make_runtime
from estados_exemplo import ESTADOS, retrato
from fastapi.testclient import TestClient

from storio_archiver.services import text_codes
from storio_archiver.web.i18n import EN, PT, Translator
from storio_archiver.web.state_texts import (
    catalog,
    cell_text,
    code_description,
    event_with_texts,
    log_code,
    part_with_texts,
    state_text,
    with_texts,
)

WEB = Path(__file__).resolve().parents[2] / "src" / "storio_archiver" / "web"
JS = WEB / "static" / "js"
NODE = shutil.which("node")
TRANSLATOR = Translator(WEB / "locales")
EN_T, PT_T = TRANSLATOR.bind(EN), TRANSLATOR.bind(PT)
FLOW = {"status_text": "Item 2 de 5 sendo processado...", "eta_text": "05:12", "result": None}
LINE = "27-11-2026 - 14-05-09 -> [INFO] O app foi aberto. | [DEV: code=APP-START | versao=3]"


def test_with_texts_acrescenta_i18n_sem_mexer_no_resto() -> None:
    """Cada parte ganha "i18n"; o texto em português fica igual; repetir não muda nada."""
    app = {"flow": dict(FLOW), "scan": {}, "warnings": {"pend01": True}}
    out = with_texts(app)
    assert out["flow"]["i18n"] == {"status_text": [["flow.status_text.item", {"index": "2", "total": "5"}]]}
    assert out["flow"]["status_text"] == FLOW["status_text"] and "i18n" not in app["flow"]
    assert out["scan"] == {} and out["warnings"] == {"pend01": True}
    assert with_texts(out) == out
    assert part_with_texts("monitor", {}) == {}


def test_state_text_traduz_e_cai_para_o_cru() -> None:
    """Em inglês sai o modelo traduzido; em português, o texto do legado; sem modelo, o valor cru."""
    app = with_texts({"flow": dict(FLOW)})
    assert state_text(app, "flow.status_text", EN_T) == "Processing item 2 of 5..."
    assert state_text(app, "flow.status_text", PT_T) == FLOW["status_text"]
    assert state_text(app, "flow.eta_text", EN_T) == "05:12"
    assert state_text(app, "flow.result.title", EN_T) == ""
    assert state_text({"flow": dict(FLOW)}, "flow.status_text", EN_T) == "Processing item 2 of 5..."
    assert state_text({}, "scan.status_text", EN_T) == ""
    sizes = with_texts({"flow": {"size_text": "0.0 GB / 1 arq"}})
    assert state_text(sizes, "flow.size_text", EN_T) == "0.0 GB / 1 file(s)"  # nunca "1 files"


def test_texto_de_varias_linhas_traduz_cada_linha() -> None:
    """O inferred_text tem uma linha por item: cada uma vira um segmento."""
    text = "Item 1: A (job 10)\nItem 2: B (job 11)"
    app = with_texts({"flow": {"inferred_text": text}})
    assert len(app["flow"]["i18n"]["inferred_text"]) == 2
    assert state_text(app, "flow.inferred_text", EN_T) == text


def test_celulas_da_tabela() -> None:
    """Status exatos e prefixos traduzidos; o resto (dado da planilha, caminho) passa como veio."""
    assert cell_text("Não Logado", EN_T) == "Not logged"
    assert cell_text("Não Cadastrado", EN_T) == "Not in the sheet"
    assert cell_text("Logado (VOL01)", EN_T) == "Logged (VOL01)"
    assert cell_text("Erro P5: tempo esgotado", EN_T) == "P5 error: tempo esgotado"
    assert cell_text("AutoLogagem", EN_T) == "AutoLogagem" and cell_text("Logado", PT_T) == "Logado"


def test_codigo_da_linha_e_descricao() -> None:
    """O código sai do bloco DEV; a descrição só em inglês."""
    assert log_code(LINE) == "APP-START" and log_code("linha sem bloco") == ""
    assert code_description("APP-START", EN) == "The app started."
    assert code_description("APP-START", PT) == "" and code_description("NAO-EXISTE", EN) == ""


def test_api_textos_em_portugues_e_ingles(runtime: SimpleNamespace, client: TestClient) -> None:
    """/api/textos devolve os modelos no idioma da sessão, com cache privado; códigos só em inglês."""
    login_local(client)
    pt = client.get("/api/textos?v=1")
    assert pt.status_code == 200 and pt.headers["cache-control"] == "private, max-age=86400"
    assert pt.headers["vary"] == "Cookie"
    body = pt.json()
    assert body["lang"] == PT and body["codigos"] == {}
    assert body["textos"]["flow.status_text.item"] == text_codes.TEMPLATES["flow.status_text.item"]
    client.cookies.set("idioma", EN)
    en = client.get("/api/textos?v=1").json()
    assert (
        en["lang"] == EN and en["textos"]["flow.status_text.item"] == "Processing item {index} of {total}..."
    )
    assert en["codigos"]["APP-START"] == "The app started."
    assert set(en["textos"]) == set(text_codes.TEMPLATES)
    assert catalog(EN, EN_T) == en


def test_i18n_no_estado_e_nos_eventos(runtime: SimpleNamespace, client: TestClient) -> None:
    """/api/state e /api/events levam o i18n de flow, scan e settings; o evento do barramento não muda."""
    login_local(client)
    state = client.get("/api/state").json()["app"]
    for part in ("flow", "scan", "settings", "connection"):
        assert "i18n" in state[part], part
    assert state["flow"]["i18n"]["status_text"][0][0] == "flow.status_text.idle"
    event = runtime.bus.publish("FLOW", {"flow": dict(FLOW)})
    runtime.bus.publish("SCAN", {"scan": {"status_text": "Pronto para escanear."}})
    runtime.bus.publish("SETTINGS", {"settings": {"ssh_text": "Inativa (Local / AWSock)"}})
    found = client.get("/api/events").json()["events"]
    by_type = {item["type"]: item["data"] for item in found}
    assert by_type["FLOW"]["flow"]["i18n"]["status_text"][0][0] == "flow.status_text.item"
    assert by_type["SCAN"]["scan"]["i18n"]["status_text"][0][0] == "scan.status_text.ready"
    assert by_type["SETTINGS"]["settings"]["i18n"]["ssh_text"][0][0] == "settings.ssh_text.off"
    assert "i18n" not in event.data["flow"]
    assert event_with_texts({"type": "LOG_LINE", "data": {"line": "x"}}) == {
        "type": "LOG_LINE",
        "data": {"line": "x"},
    }


def test_i18n_no_monitor(tmp_path: Path) -> None:
    """/api/monitor leva o i18n no primeiro nível; a impressão do conteúdo não muda."""
    runtime = make_runtime(tmp_path, debug=True)
    client = local_app(runtime)
    data = client.get("/api/monitor").json()
    raw = runtime.services.monitor.data
    assert data["fingerprint"] == raw["fingerprint"] and "i18n" in data
    if text_codes.match("monitor.job_text", raw["job_text"]):
        assert data["i18n"]["job_text"][0][0].startswith("monitor.job_text.")


@pytest.mark.parametrize("name", sorted(ESTADOS))
def test_pagina_em_ingles_sem_texto_de_estado_em_portugues(tmp_path: Path, name: str) -> None:
    """Em inglês, nenhum texto de estado que tem modelo aparece em português na Gravação e na Varredura."""
    runtime = make_runtime(tmp_path, web_language=EN)
    app = retrato(name)
    carregar_retrato(runtime.services, app)
    client = local_app(runtime)
    pages = client.get("/gravacao").text + client.get("/varredura").text
    for field in text_codes.FIELDS:
        part, _, rest = field.partition(".")
        raw = text_codes.read_path(app.get(part), rest)
        segments = text_codes.match(field, raw) if isinstance(raw, str) else []
        english = state_text(app, field, EN_T)
        if segments and english != raw and len(raw) > 3:
            for line in raw.split("\n"):
                if line.strip() and line not in english:
                    assert line not in pages, f"{name}: {field}: {line!r}"


def run_node(code: str) -> object:
    """Roda um trecho de módulo ES no Node e devolve o JSON que ele imprimiu."""
    result = subprocess.run(
        [str(NODE), "--input-type=module", "-e", code],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=True,
    )
    return json.loads(result.stdout)


@pytest.mark.skipif(NODE is None, reason="Node não está instalado")
def test_textos_js_traduz_como_o_servidor() -> None:
    """textoDe usa o i18n e o catálogo; sem código ou sem catálogo, null; datas como no Python."""
    app = with_texts({"flow": dict(FLOW, inferred_text="Item 1: A (job 10)\nItem 2: B (job 11)")})
    textos = catalog(EN, EN_T)
    code = (
        f"import * as t from '{(JS / 'textos.js').as_uri()}';"
        f"const app = {json.dumps(app)}; const cat = {json.dumps(textos)};"
        "console.log(JSON.stringify(["
        "t.textoDe(app, 'flow.status_text', cat), t.textoDe(app, 'flow.eta_text', cat),"
        "t.textoDe(app, 'flow.status_text', null), t.textoDe(app, 'flow.inferred_text', cat),"
        "t.formatar('{a} e {b}', {a: 1}), t.descricaoDoCodigo(cat, 'APP-START'),"
        "t.descricaoDoCodigo(cat, 'X'), t.formatarDataHora('2026-11-27T14:05:09', 'en-US'),"
        "t.formatarDataHora('2026-11-27T14:05:09', 'pt-BR'),"
        "t.formatarDataHora('', 'pt-BR'),"
        "t.enderecoDosTextos('/api/textos?v=3', 'en-US'), t.enderecoDosTextos('/api/textos', '')]));"
    )
    assert run_node(code) == [
        "Processing item 2 of 5...",
        None,
        None,
        "Item 1: A (job 10)\nItem 2: B (job 11)",
        "1 e {b}",
        "The app started.",
        "",
        "Nov 27, 2026, 2:05 PM",
        "27/11/2026 às 14:05",
        "",
        "/api/textos?v=3&lang=en-US",
        "/api/textos",
    ]


@pytest.mark.skipif(NODE is None, reason="Node não está instalado")
def test_teclado_move_a_linha_dentro_da_tabela() -> None:
    """Setas uma linha, PageUp/PageDown dez, Home e End as pontas; outra tecla não é da tabela."""
    code = (
        f"import {{ proximaLinha }} from '{(JS / 'teclado.js').as_uri()}';"
        "const casos = [['ArrowDown', 0, 40], ['ArrowUp', 0, 40], ['PageDown', 35, 40], ['PageUp', 5, 40],"
        "['Home', 20, 40], ['End', 3, 40], ['a', 3, 40]];"
        "console.log(JSON.stringify(casos.map(([k, a, n]) => proximaLinha(k, a, n))));"
    )
    assert run_node(code) == [1, 0, 39, 0, 0, 39, None]


@pytest.mark.skipif(NODE is None, reason="Node não está instalado")
def test_sem_resposta_depois_de_30_s_mesmo_com_a_consulta_repetindo() -> None:
    """A consulta repete «reconectando» a cada 1,5 s: a conta dos 30 s não zera e o sem-resposta fica."""
    code = (
        "const marcas = []; const relogios = [];"
        "globalThis.window = { setTimeout: (f, ms) => relogios.push([f, ms]), clearTimeout: () => {} };"
        "globalThis.document = { querySelectorAll: () => [],"
        " documentElement: { setAttribute: (k, v) => marcas.push(v) } };"
        f"const {{ vigiarConexao }} = await import('{(JS / 'eventos.js').as_uri()}');"
        "const avisar = vigiarConexao({});"
        "avisar('reconectando'); avisar('reconectando'); relogios[0][0](); avisar('reconectando');"
        "const meio = [relogios.length, relogios[0][1], marcas.slice()];"
        "avisar('conectado');"
        "console.log(JSON.stringify([...meio, marcas.at(-1)]));"
    )
    assert run_node(code) == [1, 30000, ["reconectando", "sem-resposta"], "conectado"]

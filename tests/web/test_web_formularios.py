"""Formulários: token de uso único, PRG com mensagem, 409 em HTML e JSON, WEB-ACTION e JavaScript."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from apoio_web import (
    act,
    csrf_of,
    form_token_of,
    lan_app,
    local_app,
    make_runtime,
    origin_of,
)
from test_web_paginas import assert_clean_html

from storio_archiver.core.clock import FakeClock
from storio_archiver.web.forms import FORM_FIELD, Flashes, FormTokens
from storio_archiver.web.state_texts import with_texts

WEB = Path(__file__).resolve().parents[2] / "src" / "storio_archiver" / "web"
JS = WEB / "static" / "js"
REPEATED = "Esse pedido já tinha sido enviado. A página mostra como ficou."
DATA_ATTRS = re.compile(
    r"data-(texto|valor|anel|mostra|esconde|liga|desliga|marcado|campo|estado|passos|passos-falhou|recarrega"
    r'|data-hora)="([^"]*)"'
)
DATA_MARK = re.compile(r'data-marca="([^"]*)"')
TRANSLATED = re.compile(r'data-texto="([^"]*)" data-traduz')
MARK_NAME = re.compile(r"^[a-z][a-z-]*$")
RESERVED = {
    "texto",
    "valor",
    "anel",
    "mostra",
    "esconde",
    "mostra-igual",
    "liga",
    "desliga",
    "marcado",
    "campo",
}
RESERVED |= {"estado", "estado-valor", "passos", "passo", "recarrega", "preserva", "vivo", "pagina", "cursor"}
RESERVED |= {"topicos", "marca", "traduz", "conexao", "monitor"}
DATA_EQUAL = re.compile(r'data-mostra-igual="([^":]*):[^"]*"')
NODE = shutil.which("node")


@pytest.fixture
def runtime(tmp_path: Path) -> SimpleNamespace:
    """Runtime de mentira com debug ligado (todas as páginas existem)."""
    return make_runtime(tmp_path, debug=True)


def test_token_de_uso_unico_nao_repete_a_acao(runtime: SimpleNamespace) -> None:
    """O segundo POST com o mesmo form_token não chama o serviço e volta 303 com o aviso."""
    client = local_app(runtime)
    html = client.get("/gravacao").text
    data = {"csrf_token": csrf_of(html), FORM_FIELD: form_token_of(html)}
    first = client.post("/gravacao/parar", data=data, headers=origin_of(client))
    second = client.post("/gravacao/parar", data=data, headers=origin_of(client))
    assert first.status_code == second.status_code == 303
    assert second.headers["location"] == "/gravacao"
    assert len(runtime.services.archive.called("request_stop")) == 1
    page = client.get("/gravacao").text
    assert REPEATED in page and page.count(REPEATED) == 1


@pytest.mark.parametrize("token", ["", "sem-ponto", "abc.def", "x" * 300])
def test_post_sem_token_valido_nao_chama_o_servico(runtime: SimpleNamespace, token: str) -> None:
    """Token ausente, torto, adulterado ou grande demais: nenhuma ação, 303 e o aviso de pedido repetido."""
    client = local_app(runtime)
    html = client.get("/gravacao").text
    data = {"csrf_token": csrf_of(html), "form_token": token, "ativo": "1"}
    response = client.post("/gravacao/processar-logado", data=data, headers=origin_of(client))
    assert response.status_code == 303 and response.headers["location"] == "/gravacao"
    assert runtime.services.settings.called("set_processar_logado") == []
    assert REPEATED in client.get("/gravacao").text


def test_token_e_gasto_mesmo_quando_a_acao_e_recusada(runtime: SimpleNamespace) -> None:
    """Uma recusa (busy) também gasta o token: repetir não chama o serviço de novo."""
    runtime.services.archive.codes["start"] = "busy"
    client = local_app(runtime)
    html = client.get("/gravacao").text
    data = {"csrf_token": csrf_of(html), "form_token": form_token_of(html), "modo": "dryrun"}
    assert client.post("/gravacao/iniciar", data=data, headers=origin_of(client)).status_code == 409
    assert client.post("/gravacao/iniciar", data=data, headers=origin_of(client)).status_code == 303
    assert len(runtime.services.archive.called("start")) == 1


def test_form_tokens_por_sessao_assinados_e_com_prazo() -> None:
    """Token de outra sessão ou adulterado não vale; o gasto some depois do prazo; muitos emitidos valem."""
    clock = FakeClock()
    tokens = FormTokens(clock, ttl=10.0, per_session=3)
    first = tokens.issue("sessao-a")
    assert not tokens.consume("sessao-b", first)
    value, _dot, signature = first.partition(".")
    assert not tokens.consume("sessao-a", f"{value}x.{signature}")
    assert tokens.consume("sessao-a", first) and not tokens.consume("sessao-a", first)
    issued = [tokens.issue("sessao-a") for _ in range(500)]
    assert tokens.spent_count("sessao-a") == 1
    assert tokens.consume("sessao-a", issued[0]) and tokens.consume("sessao-a", issued[-1])
    clock.advance(11.0)
    assert tokens.consume("sessao-a", issued[1])
    assert tokens.spent_count("sessao-a") == 1
    assert not tokens.consume("", first) and not tokens.consume("sessao-a", None)


def test_form_tokens_teto_de_gastos_por_sessao() -> None:
    """Acima do teto, o gasto mais antigo é esquecido (a lista nunca cresce sem limite)."""
    tokens = FormTokens(FakeClock(), per_session=3)
    for _ in range(10):
        assert tokens.consume("s", tokens.issue("s"))
    assert tokens.spent_count("s") == 3


def test_form_tokens_concorrencia_um_so_vale() -> None:
    """Oito threads gastando o mesmo token ao mesmo tempo: exatamente uma consegue."""
    tokens = FormTokens(FakeClock())
    token = tokens.issue("sessao")
    barrier = threading.Barrier(8)
    results: list[bool] = []
    lock = threading.Lock()

    def worker() -> None:
        """Espera as outras threads e tenta gastar o token."""
        barrier.wait()
        ok = tokens.consume("sessao", token)
        with lock:
            results.append(ok)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(results) == [False] * 7 + [True]


def test_flashes_por_sessao_com_teto_e_nivel_conhecido() -> None:
    """Mensagens ficam por sessão, no máximo 20, saem uma vez e nível desconhecido vira info."""
    flashes = Flashes()
    for index in range(25):
        flashes.push("s", "ok", f"texto {index}")
    flashes.push("s", "estranho", "nível torto")
    flashes.push("outra", "erro", "da outra sessão", "Título")
    items = flashes.pop_all("s")
    assert len(items) == 20 and items[-1] == {
        "level": "info",
        "title": "",
        "text": "nível torto",
        "detail": "",
    }
    assert flashes.pop_all("s") == []
    assert flashes.pop_all("outra")[0]["title"] == "Título"
    flashes.push("", "ok", "sem sessão")
    flashes.push("s", "ok", "")
    assert flashes.pop_all("") == [] and flashes.pop_all("s") == []


def test_prg_a_mensagem_aparece_uma_vez(runtime: SimpleNamespace) -> None:
    """Ação aceita: 303 para a página e a mensagem sai na próxima página e só nela."""
    client = local_app(runtime)
    response = act(client, "/gravacao/processar-logado", ativo="1")
    assert response.status_code == 303 and response.headers["location"] == "/gravacao"
    first = client.get("/gravacao").text
    assert first.count("Configuração salva.") == 1
    assert 'class="aviso certo mensagem" role="status"' in first
    assert "Configuração salva." not in client.get("/gravacao").text


def test_mensagem_de_erro_usa_role_alert(runtime: SimpleNamespace) -> None:
    """Só a mensagem de nível erro usa role="alert"."""
    runtime.services.settings.codes["import_from_bufalos"] = {
        "code": "failed",
        "copied": [],
        "detail": "disco cheio",
    }
    client = local_app(runtime)
    act(client, "/configuracoes/importar", page="/configuracoes", origem="C:\\Bufalos")
    html = client.get("/configuracoes").text
    assert 'class="aviso erro mensagem" role="alert"' in html and "A importação parou no meio." in html
    assert "disco cheio" in html


def test_409_em_html_e_em_json(runtime: SimpleNamespace) -> None:
    """Ocupado: 409 com a própria página e a mensagem; com Accept JSON, {"code", "app"}."""
    runtime.services.archive.codes["start"] = "busy"
    runtime.services.archive.flow.update(busy=True, phase="running")
    client = local_app(runtime)
    page = act(client, "/gravacao/iniciar", modo="dryrun")
    assert page.status_code == 409
    assert "Já existe uma gravação em andamento." in page.text and "<h1>Gravação</h1>" in page.text
    assert_clean_html(page.text, ("main",))
    answer = act(client, "/gravacao/iniciar", accept="application/json", modo="dryrun")
    assert answer.status_code == 409
    body = answer.json()
    assert body["code"] == "busy" and body["app"]["flow"]["phase"] == "running"
    assert set(body["app"]) == {
        "flow",
        "scan",
        "settings",
        "connection",
        "schedule",
        "warnings",
        "listeners",
        "degraded",
    }


def test_web_action_registrado_sem_o_conteudo_dos_campos(
    runtime: SimpleNamespace, caplog: pytest.LogCaptureFixture
) -> None:
    """Toda ação registra WEB-ACTION com rota, papel, cliente e resultado; nunca o que foi digitado."""
    client = local_app(runtime)
    with caplog.at_level("INFO", logger="storio.archiver.web"):
        act(client, "/varredura/escanear", page="/varredura", pastas="Z:\\SEGREDO_DO_CLIENTE", subpastas="1")
        act(client, "/gravacao/parar")
    records = [r for r in caplog.records if getattr(r, "code", "") == "WEB-ACTION"]
    details = [getattr(r, "dev", "") for r in records]
    assert "acao=/varredura/escanear papel=local cliente=127.0.0.1 resultado=started" in details
    assert "acao=/gravacao/parar papel=local cliente=127.0.0.1 resultado=stopping" in details
    logged = " ".join(f"{r.getMessage()} {getattr(r, 'dev', '')}" for r in caplog.records)
    assert "SEGREDO_DO_CLIENTE" not in logged


def test_origem_e_interativo_por_papel(tmp_path: Path) -> None:
    """Pela rede, o serviço recebe origin "rede <ip>" e interactive=False; na janela, "janela" e True."""
    runtime, remote = lan_app(tmp_path, control=True)
    act(remote, "/varredura/escanear", page="/varredura", pastas="Z:\\A", subpastas="1")
    ((_args, kwargs),) = runtime.services.scan.called("start")
    assert kwargs == {"origin": "rede 192.168.50.77", "interactive": False}
    local = local_app(runtime)
    act(local, "/varredura/escanear", page="/varredura", pastas="Z:\\A")
    assert runtime.services.scan.called("start")[1] == (
        ("Z:\\A", False),
        {"origin": "janela", "interactive": True},
    )


def test_campos_de_horario_tem_padrao_e_mascara(runtime: SimpleNamespace) -> None:
    """De e Até: texto curto com padrão HH:MM, data-horario e o valor vivo do agendador."""
    html = local_app(runtime).get("/gravacao").text
    for name, path in (("inicio", "settings.scheduler_start"), ("fim", "settings.scheduler_end")):
        field = re.search(rf'<input [^>]*name="{name}"[^>]*>', html).group(0)
        for attr in (
            'type="text"',
            'inputmode="numeric"',
            'maxlength="5"',
            'pattern="([01]?[0-9]|2[0-3]):[0-5][0-9]"',
            "data-horario",
            f'data-campo="{path}"',
        ):
            assert attr in field, (name, attr)
        assert f'aria-describedby="{name}-erro"' in field, name
        hint = re.search(rf'<p class="dica erro" id="{name}-erro" hidden>([^<]*)</p>', html)
        assert hint and hint.group(1) == "Use HH:MM, de 00:00 a 23:59.", name
    source = (JS / "formularios.js").read_text(encoding="utf-8")
    assert "export function mascararHorario(campo)" in source and "formatado.length === 5" in source
    assert "'blur'" in source and "'Enter'" in source and "campo.dataset.original" in source
    assert "ArrowUp" in source and "aria-invalid" in source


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
def test_mascara_rica_do_horario() -> None:
    """Máscara do M3: 21h30, «9» vira «09:», ":" depois da hora, completa ao sair e setas com volta."""
    cases = ["", "2", "21", "210", "2100", "21:00", "21h30", "9", "930", "21.30", "ab12cd34ef", "1:5"]
    code = (
        "import { formatarHorario, completarHorario, somarHorario } "
        f"from '{(JS / 'formularios.js').as_uri()}';"
        f"const casos = {json.dumps(cases)}.map((texto) => formatarHorario(texto));"
        "const completos = ['2', '21', '21:3', '9', '21:'].map(completarHorario);"
        "const setas = [somarHorario('23:59', 'hora', 1), somarHorario('00:00', 'minuto', -1),"
        "somarHorario('10:55', 'minuto', 10), somarHorario('00:10', 'hora', -1)];"
        "console.log(JSON.stringify([casos, completos, setas, formatarHorario('21', true)]));"
    )
    expected_cases = [
        "",
        "2",
        "21:",
        "21:0",
        "21:00",
        "21:00",
        "21:30",
        "09:",
        "09:30",
        "21:30",
        "12:34",
        "01:5",
    ]
    assert run_node(code) == [
        expected_cases,
        ["02:00", "21:00", "21:30", "09:00", "21:00"],
        ["00:59", "00:59", "10:05", "23:10"],
        "21",
    ]


@pytest.mark.skipif(NODE is None, reason="Node não está instalado")
def test_caminhos_e_verdade_do_retrato_no_javascript() -> None:
    """lerCaminho separa parte ausente (undefined) de null; lista e objeto vazios são falsos."""
    code = (
        f"import {{ lerCaminho, verdadeiro, separarLote }} from '{(JS / 'vivo.js').as_uri()}';"
        "const app = {flow: {result: null, run_no: 2, jobs: [], step: 'fita'}};"
        "const lote = separarLote(["
        "{seq: 5, type: 'LOG_LINE', data: {line: 'a'}},"
        "{seq: 6, type: 'FLOW', data: {flow: {run_no: 3, step: 'conexao'}}},"
        "{seq: 7, type: 'LOG_LINE', data: {line: 'b'}},"
        "{seq: 8, type: 'FLOW', data: {flow: {run_no: 3, step: 'planilha'}}}], 2);"
        "console.log(JSON.stringify(["
        "lerCaminho(app, 'flow.step'), lerCaminho(app, 'flow.result.title'),"
        "lerCaminho(app, 'scan.rev') === undefined,"
        "[null, false, 0, '', [], {}, 'x', 1, [0], {a: 1}].map(verdadeiro),"
        "lote.app.flow.step, lote.novaExecucao, lote.linhas.map((e) => e.seq)]));"
    )
    assert run_node(code) == [
        "fita",
        None,
        True,
        [False, False, False, False, False, False, True, True, True, True],
        "planilha",
        {"seq": 6, "runNo": 3},
        [5, 7],
    ]


@pytest.mark.parametrize(
    ("path", "role"),
    [
        ("/gravacao", "local"),
        ("/gravacao/confirmar?modo=live&inicio=21:00&fim=06:00&ativo=1", "local"),
        ("/varredura", "local"),
        ("/varredura/confirmar-inclusao", "local"),
        ("/varredura/copiar", "local"),
        ("/monitor", "local"),
        ("/log", "local"),
        ("/configuracoes", "local"),
        ("/ajuda", "local"),
        ("/encerrar", "local"),
        ("/gravacao", "view"),
        ("/varredura", "view"),
        ("/configuracoes", "view"),
    ],
)
def test_paginas_tem_html_limpo_e_atributos_que_apontam_para_o_retrato(
    tmp_path: Path, path: str, role: str
) -> None:
    """Toda página: HTML limpo, um h1, e todo data-* do item 7.1 aponta para uma chave do retrato do dublê."""
    if role == "local":
        runtime = make_runtime(tmp_path, debug=True)
        client = local_app(runtime)
    else:
        runtime, client = lan_app(tmp_path, control=False, debug=True)
    services = runtime.services
    services.scan.scan.update(selected=2, total=3, rev=4)
    services.scan.codes["export_tsv"] = "a\tb\n"
    services.scan.table = [
        {"index": 0, "selected": True, "cells": ["x"] * 8, "row_class": "indexed", "unproven": True}
    ]
    response = client.get(path)
    assert response.status_code == 200, path
    assert_clean_html(response.text, ("main",))
    app = services.snapshot()
    for _kind, dotted in DATA_ATTRS.findall(response.text):
        assert resolves(app, dotted), (path, dotted)
    for dotted in DATA_EQUAL.findall(response.text):
        assert resolves(app, dotted), (path, dotted)
    assert_marks_and_texts(response.text, app, path)


def assert_marks_and_texts(html: str, app: dict[str, Any], path: str) -> None:
    """data-marca: nome livre e caminho que existe, com o data-<nome> já escrito; data-traduz tem i18n."""
    for pairs in DATA_MARK.findall(html):
        for pair in pairs.split():
            name, dotted = pair.split(":", 1)
            assert MARK_NAME.match(name) and name not in RESERVED and not name.startswith("t-"), (path, name)
            assert resolves(app, dotted), (path, dotted)
            assert f' data-{name}="' in html, (path, name)
    texts = with_texts(app)
    for dotted in TRANSLATED.findall(html):
        part = dotted.split(".")[0]
        assert isinstance(texts.get(part), dict) and "i18n" in texts[part], (path, dotted)


def resolves(app: dict[str, object], dotted: str) -> bool:
    """Diz se o caminho existe no retrato (um null no meio vale, como no JavaScript)."""
    value: object = app
    for part in dotted.split("."):
        if value is None:
            return True
        if not isinstance(value, dict) or part not in value:
            return False
        value = value[part]
    return True


class SnapshotThatPublishes:
    """Retrato que publica um evento no barramento enquanto é lido (o evento cai "no meio")."""

    def __init__(self, runtime: SimpleNamespace) -> None:
        """Guarda o runtime e o retrato original do dublê."""
        self.runtime = runtime
        self.original = runtime.services.snapshot
        self.seqs: list[int] = []

    def __call__(self) -> dict[str, object]:
        """Publica um SETTINGS e devolve o retrato de sempre."""
        self.seqs.append(self.runtime.bus.publish("SETTINGS", {"settings": {}}).seq)
        return self.original()


@pytest.mark.parametrize(
    "path",
    [
        "/gravacao",
        "/gravacao/confirmar?modo=live&inicio=21:00&fim=06:00",
        "/varredura",
        "/varredura/confirmar-inclusao",
        "/configuracoes",
        "/log",
        "/ajuda",
    ],
)
def test_pagina_le_o_cursor_antes_do_retrato(runtime: SimpleNamespace, path: str) -> None:
    """Item 3, regra 6: o data-cursor da página é anterior a um evento publicado durante o retrato."""
    client = local_app(runtime)
    runtime.services.scan.scan.update(selected=1, total=1)
    probe = SnapshotThatPublishes(runtime)
    runtime.services.snapshot = probe
    html = client.get(path).text
    cursor = re.search(r'data-cursor="[^"]*:(\d+)"', html)
    assert cursor and probe.seqs, path
    assert int(cursor.group(1)) < probe.seqs[0], (path, cursor.group(0), probe.seqs)


FAKE_FIELD = """
const dica = { hidden: true };
globalThis.document = { getElementById: (id) => (id === 'inicio-erro' ? dica : null) };
class Alvo {
  constructor() { this.ouvintes = {}; this.dataset = {}; this.value = ''; this.id = 'inicio';
    this.atributos = {}; this.selectionStart = 0; }
  setAttribute(nome, valor) { this.atributos[nome] = valor; }
  removeAttribute(nome) { delete this.atributos[nome]; }
  setSelectionRange(a) { this.selectionStart = a; }
  addEventListener(nome, f) { (this.ouvintes[nome] ||= []).push(f); }
  disparar(nome, extra = {}) {
    (this.ouvintes[nome] || []).forEach((f) => f({ preventDefault() {}, ...extra }));
  }
}
const formulario = { valido: true, envios: 0, avisos: 0,
  checkValidity() { return this.valido; }, reportValidity() { this.avisos += 1; return this.valido; },
  requestSubmit() { this.envios += 1; }, querySelector() { return null; } };
const campo = new Alvo();
campo.form = formulario;
campo.value = '21:00';
"""


@pytest.mark.skipif(NODE is None, reason="Node não está instalado")
def test_horario_recusado_pelo_navegador_nao_trava_o_envio() -> None:
    """Completa ao sair sem enviar; inválido marca aria-invalid e mostra a dica; só o Enter envia."""
    code = (
        f"import {{ mascararHorario }} from '{(JS / 'formularios.js').as_uri()}';"
        + FAKE_FIELD
        + "mascararHorario(campo);"
        "campo.value = '25:7'; campo.disparar('input'); campo.disparar('blur');"
        "const invalido = [formulario.envios, campo.value, campo.atributos['aria-invalid'], dica.hidden];"
        "campo.value = '22:3'; campo.disparar('input'); campo.disparar('blur');"
        "const completou = [formulario.envios, campo.value,"
        " campo.atributos['aria-invalid'] ?? null, dica.hidden];"
        "campo.disparar('keydown', { key: 'Enter' });"
        "console.log(JSON.stringify([invalido, completou, formulario.envios]));"
    )
    assert run_node(code) == [[0, "25:70", "true", False], [0, "22:30", None, True], 1]


@pytest.mark.skipif(NODE is None, reason="Node não está instalado")
def test_setas_mexem_no_horario_sem_enviar() -> None:
    """Seta para cima na hora soma 1; com Shift, 10 minutos; com volta; nunca envia sozinha."""
    code = (
        f"import {{ mascararHorario }} from '{(JS / 'formularios.js').as_uri()}';"
        + FAKE_FIELD
        + "campo.value = '23:55'; mascararHorario(campo);"
        "campo.selectionStart = 1; campo.disparar('keydown', { key: 'ArrowUp' }); const hora = campo.value;"
        "campo.disparar('keydown', { key: 'ArrowUp', shiftKey: true });"
        "console.log(JSON.stringify([hora, campo.value, formulario.envios]));"
    )
    assert run_node(code) == ["00:55", "00:05", 0]


@pytest.mark.skipif(NODE is None, reason="Node não está instalado")
def test_sair_do_horario_nao_envia_e_enter_salva() -> None:
    """Formulário único: sair do campo não envia nada; Enter envia pelo Salvar (caixa e horário juntos)."""
    code = (
        f"import {{ mascararHorario }} from '{(JS / 'formularios.js').as_uri()}';"
        + FAKE_FIELD
        + "mascararHorario(campo); campo.disparar('blur'); campo.disparar('keydown', { key: 'Enter' });"
        "console.log(JSON.stringify([formulario.envios, formulario.avisos]));"
    )
    assert run_node(code) == [1, 0]


FAKE_PAGE = """
class Dialogo {
  constructor() { this.ouvintes = []; this.dataset = {}; this.returnValue = ''; }
  addEventListener(nome, f) { this.ouvintes.push(f); }
  fechar(valor) { this.returnValue = valor; const fs = this.ouvintes; this.ouvintes = [];
    fs.forEach((f) => f({ target: this })); }
}
const dialogo = new Dialogo();
let recargas = 0;
globalThis.document = { querySelector: (s) => (s === 'dialog[open]' && dialogo.aberto ? dialogo : null),
  querySelectorAll: () => [] };
globalThis.window = { location: { reload() { recargas += 1; } },
  sessionStorage: { setItem() {}, getItem() { return null; }, removeItem() {} } };
"""


@pytest.mark.skipif(NODE is None, reason="Node não está instalado")
def test_recarga_espera_o_dialogo_e_nao_atropela_o_envio_confirmado() -> None:
    """Diálogo aberto: a recarga espera (uma só); confirmado, o envio segue; cancelado, recarrega."""
    code = (
        f"import {{ recarregarPreservando }} from '{(JS / 'vivo.js').as_uri()}';"
        + FAKE_PAGE
        + "dialogo.aberto = true; recarregarPreservando(); recarregarPreservando();"
        "const esperando = [recargas, dialogo.ouvintes.length];"
        "dialogo.aberto = false; dialogo.fechar('ok'); const confirmado = recargas;"
        "dialogo.aberto = true; recarregarPreservando(); dialogo.aberto = false; dialogo.fechar('cancelar');"
        "const pendente = dialogo.dataset.recargaPendente ?? null;"
        "console.log(JSON.stringify([esperando, confirmado, recargas, pendente]));"
    )
    assert run_node(code) == [[0, 2], 0, 1, None]

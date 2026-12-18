"""Agendador pela tela: programar ao ligar, confirmar ao desligar, cancelar na espera, papéis e PEND-03."""

from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
from apoio_web import act, lan_app, local_app, make_runtime
from fastapi.testclient import TestClient
from test_web_formularios import NODE, run_node

CONFIRM = "/gravacao/agendador/confirmar"
ARMED = "Gravação programada: o app vai gravar sozinho os itens da fila dentro do horário."
CANCELLED = "Programação cancelada. O app não vai gravar até você programar de novo."
SAVED_ONLY = "Agendador salvo, mas nada programado: clique em Programar gravação quando quiser gravar."
RUN_NOW = "Agendador desligado: a gravação real segue agora, sem esperar o horário."
SAVED_RUNNING = "Agendador desligado: a gravação em andamento segue a fila sem esperar horário."
WAIT = {"variant": "outside", "start": "21:00", "end": "06:00", "now": "12:00:00", "text": ""}


@pytest.fixture
def runtime(tmp_path: Path) -> SimpleNamespace:
    """Runtime de mentira (relógio às 12:00, fora da janela 21:00–06:00)."""
    return make_runtime(tmp_path)


@pytest.fixture
def client(runtime: SimpleNamespace) -> TestClient:
    """Cliente desta máquina, já entrado."""
    return local_app(runtime)


def scheduler(runtime: SimpleNamespace, enabled: bool, start: str = "21:00", end: str = "06:00") -> None:
    """Põe o agendador no retrato de configurações do dublê."""
    runtime.services.settings.extra.update(
        scheduler_enabled=enabled, scheduler_start=start, scheduler_end=end
    )


def armed(runtime: SimpleNamespace) -> None:
    """Fluxo real em espera do agendador (fora da janela, sem item)."""
    flow = {"busy": True, "active": True, "phase": "waiting", "mode": "live", "waiting": dict(WAIT)}
    runtime.services.archive.flow.update(flow)


def recording(runtime: SimpleNamespace) -> None:
    """Fluxo real com um item gravando."""
    flow = {"busy": True, "active": True, "phase": "running", "mode": "live", "item_active": True}
    runtime.services.archive.flow.update(flow)


def asked(response: object, kind: str) -> dict[str, list[str]]:
    """Confere o 303 para a confirmação do agendador e devolve os campos levados."""
    location = urlsplit(response.headers["location"])  # type: ignore[attr-defined]
    assert response.status_code == 303 and location.path == CONFIRM  # type: ignore[attr-defined]
    query = parse_qs(location.query, keep_blank_values=True)
    assert query["tipo"] == [kind]
    return query


def order(runtime: SimpleNamespace) -> list[str]:
    """Junta, em ordem, as chamadas que mexem no fluxo e no agendador (dublês anotam por conta própria)."""
    log: list[str] = []
    archive, settings = runtime.services.archive, runtime.services.settings
    for target, name in ((archive, "request_stop"), (archive, "start"), (settings, "set_scheduler_enabled")):
        original = getattr(target, name)
        setattr(target, name, lambda *a, _o=original, _n=name, **k: (log.append(_n), _o(*a, **k))[1])
    return log


def test_ligar_sem_fluxo_confirma_e_programa_sem_js(runtime: SimpleNamespace, client: TestClient) -> None:
    """Ligar a caixa e Salvar sem nada rodando: página de confirmação; Programar inicia o fluxo real."""
    services = runtime.services
    response = act(client, "/gravacao/agendador", acao="salvar", ativo="1", inicio="21:00", fim="06:00")
    assert asked(response, "programar") == {
        "tipo": ["programar"],
        "inicio": ["21:00"],
        "fim": ["06:00"],
        "ativo": ["1"],
    }
    assert services.archive.called("start") == [] and services.settings.called("save_scheduler") == []
    page = client.get(response.headers["location"]).text
    assert "<h1>Programar a gravação real?</h1>" in page
    assert (
        'os itens da fila entre <strong class="mono">21:00</strong> e <strong class="mono">06:00</strong>'
        in page
    )
    assert 'name="acao" value="programar"' in page and 'name="acao" value="so_salvar" formnovalidate' in page
    assert 'href="/gravacao">Voltar</a>' in page and 'name="ciente_somente_leitura"' not in page
    fields = {"ativo": "1", "inicio": "21:00", "fim": "06:00", "confirmado": "1"}
    done = act(client, "/gravacao/agendador", page=response.headers["location"], acao="programar", **fields)
    assert done.status_code == 303 and done.headers["location"] == "/gravacao"
    assert services.settings.called("set_scheduler_enabled") == [((True, "janela"), {})]
    assert services.settings.called("save_scheduler") == [((True, "21:00", "06:00", "janela"), {})]
    ((args, kwargs),) = services.archive.called("start")
    assert args == ("live",) and kwargs["origin"] == "janela" and kwargs["auto"] is False
    assert kwargs["interactive"] is True and kwargs["confirm_read_only"] is False
    html = client.get("/gravacao").text
    assert ARMED in html and "21:00–06:00" in html


def test_programar_sem_confirmado_so_pergunta(runtime: SimpleNamespace, client: TestClient) -> None:
    """acao=programar sem confirmado (sem o diálogo nem a página) não salva nem inicia: pergunta."""
    asked(
        act(client, "/gravacao/agendador", acao="programar", ativo="1", inicio="21:00", fim="06:00"),
        "programar",
    )
    assert runtime.services.archive.called("start") == []
    assert runtime.services.settings.called("save_scheduler") == []


def test_so_salvar_nao_programa(runtime: SimpleNamespace, client: TestClient) -> None:
    """Só salvar: grava caixa e horário e não inicia nada; a frase segue "ligado, nada programado"."""
    services = runtime.services
    act(client, "/gravacao/agendador", acao="so_salvar", ativo="1", inicio="22:00", fim="05:00")
    assert services.settings.called("save_scheduler") == [((True, "22:00", "05:00", "janela"), {})]
    assert services.archive.called("start") == []
    assert SAVED_ONLY in client.get("/gravacao").text


def test_salvar_horario_com_agendador_ligado_e_nada_rodando_oferece_programar(
    runtime: SimpleNamespace, client: TestClient
) -> None:
    """Agendador já ligado, nada rodando, muda só o horário: oferece programar (não salva calado)."""
    scheduler(runtime, True)
    response = act(client, "/gravacao/agendador", acao="salvar", ativo="1", inicio="13:05", fim="18:00")
    assert asked(response, "programar")["inicio"] == ["13:05"]
    assert runtime.services.settings.called("save_scheduler") == []


def test_ligado_com_fluxo_rodando_so_salva(runtime: SimpleNamespace, client: TestClient) -> None:
    """Com fluxo programado, mudar o horário só salva: o fluxo lê o horário novo na próxima batida."""
    scheduler(runtime, True)
    armed(runtime)
    act(client, "/gravacao/agendador", acao="salvar", ativo="1", inicio="20:00", fim="06:00")
    assert runtime.services.settings.called("save_scheduler") == [((True, "20:00", "06:00", "janela"), {})]
    assert runtime.services.archive.called("start") == []


def test_desligar_com_programacao_pede_confirmacao_e_cancela(
    runtime: SimpleNamespace, client: TestClient
) -> None:
    """Desligar com o fluxo esperando: confirmação; Cancelar a programação para o fluxo antes de desligar."""
    scheduler(runtime, True)
    armed(runtime)
    services = runtime.services
    response = act(client, "/gravacao/agendador", acao="salvar", inicio="21:00", fim="06:00")
    assert asked(response, "desligar")["ativo"] == [""]
    assert (
        services.settings.called("set_scheduler_enabled") == []
        and services.archive.called("request_stop") == []
    )
    page = client.get(response.headers["location"]).text
    assert "<h1>Desligar o agendador?</h1>" in page
    for value in ("cancelar_programacao", "gravar_agora"):
        assert f'name="acao" value="{value}"' in page, value
    calls = order(runtime)
    act(
        client,
        "/gravacao/agendador",
        acao="cancelar_programacao",
        confirmado="1",
        inicio="21:00",
        fim="06:00",
    )
    assert calls == ["request_stop", "set_scheduler_enabled"], "a parada vem antes de desligar a caixa"
    assert services.settings.called("set_scheduler_enabled")[-1] == ((False, "janela"), {})
    assert CANCELLED in client.get("/gravacao").text


def test_desligar_e_gravar_agora_segue_o_fluxo(runtime: SimpleNamespace, client: TestClient) -> None:
    """Desligar e gravar agora: precisa de confirmado; desliga a caixa e não para o fluxo (como o legado)."""
    scheduler(runtime, True)
    armed(runtime)
    services = runtime.services
    fields = {"inicio": "21:00", "fim": "06:00"}
    asked(act(client, "/gravacao/agendador", acao="gravar_agora", **fields), "desligar")
    assert services.settings.called("set_scheduler_enabled") == []
    act(client, "/gravacao/agendador", acao="gravar_agora", confirmado="1", **fields)
    assert services.settings.called("set_scheduler_enabled") == [((False, "janela"), {})]
    assert services.archive.called("request_stop") == [] and services.archive.called("start") == []
    assert RUN_NOW in client.get("/gravacao").text


def test_desligar_com_item_gravando_so_salva(runtime: SimpleNamespace, client: TestClient) -> None:
    """Desligar com um item gravando: só salva e a mensagem diz que a fila segue sem esperar horário."""
    scheduler(runtime, True)
    recording(runtime)
    act(client, "/gravacao/agendador", acao="salvar", inicio="21:00", fim="06:00")
    assert runtime.services.settings.called("set_scheduler_enabled") == [((False, "janela"), {})]
    assert runtime.services.archive.called("request_stop") == []
    assert SAVED_RUNNING in client.get("/gravacao").text


def test_parar_na_espera_vira_cancelar_programacao(runtime: SimpleNamespace, client: TestClient) -> None:
    """Na espera do agendador o Parar aparece como "Cancelar programação" e a mensagem diz o que acontece."""
    scheduler(runtime, True)
    armed(runtime)
    html = client.get("/gravacao").text
    assert '<span data-mostra="schedule.waiting">Cancelar programação</span>' in html
    assert '<span data-esconde="schedule.waiting" hidden>Parar</span>' in html
    act(client, "/gravacao/parar")
    assert CANCELLED in client.get("/gravacao").text
    recording(runtime)
    runtime.services.archive.flow["stop_requested"] = False
    act(client, "/gravacao/parar")
    assert "Parando no próximo ponto seguro..." in client.get("/gravacao").text


def test_frase_botao_e_linha_do_tempo_no_servidor(runtime: SimpleNamespace, client: TestClient) -> None:
    """Frase calculada no servidor, rótulo do botão principal e SVG com dois trechos e o "agora"."""
    html = client.get("/gravacao").text
    assert "Desligado: a gravação só começa quando você clicar em Iniciar gravação real." in html
    assert re.search(r'data-inicio="plain"[^>]*>.*?Iniciar gravação real</button>', html, re.S)
    scheduler(runtime, True)
    html = client.get("/gravacao").text
    assert (
        'data-texto="schedule.text" data-traduz>'
        "Ligado, mas nada programado: clique em Programar gravação.</p>" in html
    )
    program = re.search(r'<button [^>]*data-inicio="program"[^>]*>', html).group(0)
    assert "hidden" not in program and "Programar gravação (começa às 21:00)" in html
    assert 'data-mostra-igual="schedule.button:program"' in program
    assert '<rect class="linha-tempo-janela" x="1260" y="0" width="180" height="24" data-trecho>' in html
    assert '<rect class="linha-tempo-janela" x="0" y="0" width="360" height="24" data-trecho>' in html
    assert 'x1="720" x2="720" y1="0" y2="24" vector-effect="non-scaling-stroke" data-agora="720"' in html
    assert "9 h, passa da meia-noite" in html and "style=" not in html
    scheduler(runtime, True, "11:00", "13:00")
    inside = re.search(r'<button [^>]*data-inicio="inside"[^>]*>', client.get("/gravacao").text).group(0)
    assert "hidden" not in inside
    scheduler(runtime, True)
    armed(runtime)
    html = client.get("/gravacao").text
    assert "Programado: começa hoje às 21:00 (em 9 h)." in html
    assert re.search(r'<span data-mostra-igual="schedule.summary:armed">Programado para <span', html)


def test_dialogos_com_js_levam_as_escolhas(runtime: SimpleNamespace, client: TestClient) -> None:
    """Os diálogos do JS existem para quem controla, com as escolhas que a rota aceita."""
    html = client.get("/gravacao").text
    for value in ("programar", "so_salvar", "cancelar_programacao", "gravar_agora", "voltar"):
        assert f'value="{value}"' in html, value
    assert 'id="agendador-programar"' in html and 'id="agendador-desligar"' in html
    assert '<strong class="mono" data-dialogo-inicio>21:00</strong>' in html


def test_somente_acompanhar_ve_a_frase_e_a_linha_sem_botoes(tmp_path: Path) -> None:
    """Rede somente acompanhar: frase e linha do tempo, sem formulário, diálogos nem programação."""
    runtime, client = lan_app(tmp_path, control=False)
    scheduler(runtime, True)
    html = client.get("/gravacao").text
    assert 'id="agendador-frase"' in html and "data-linha-tempo" in html
    for absent in ('id="form-agendador"', 'id="agendador-programar"', "data-preenche-horario"):
        assert absent not in html, absent
    fields = {"acao": "programar", "confirmado": "1", "ativo": "1", "inicio": "21:00", "fim": "06:00"}
    assert act(client, "/gravacao/agendador", **fields).status_code == 403
    assert client.get(f"{CONFIRM}?tipo=programar&inicio=21:00&fim=06:00&ativo=1").status_code == 403
    assert runtime.services.archive.called("start") == []


def test_controle_pela_rede_programa_sem_oauth(tmp_path: Path) -> None:
    """Rede com controle pode programar; a origem é a rede e o início não é interativo."""
    runtime, client = lan_app(tmp_path, control=True)
    fields = {"acao": "programar", "confirmado": "1", "ativo": "1", "inicio": "21:00", "fim": "06:00"}
    act(client, "/gravacao/agendador", **fields)
    ((_args, kwargs),) = runtime.services.archive.called("start")
    assert kwargs["origin"].startswith("rede ") and kwargs["interactive"] is False


def test_pend03_pede_o_aviso_extra_ao_programar_e_ao_gravar_agora(
    runtime: SimpleNamespace, client: TestClient
) -> None:
    """Planilha em somente leitura: a confirmação pede a caixa; sem ela, volta para a confirmação."""
    services = runtime.services
    services.watch.value = True
    page = client.get(f"{CONFIRM}?tipo=programar&inicio=21:00&fim=06:00&ativo=1").text
    assert re.search(r'<input type="checkbox" name="ciente_somente_leitura" value="1" required>', page)
    services.archive.codes["start"] = "confirm_read_only"
    fields = {"ativo": "1", "inicio": "21:00", "fim": "06:00", "confirmado": "1"}
    asked(act(client, "/gravacao/agendador", acao="programar", **fields), "programar")
    services.archive.codes["start"] = "started"
    act(client, "/gravacao/agendador", acao="programar", ciente_somente_leitura="1", **fields)
    assert services.archive.called("start")[-1][1]["confirm_read_only"] is True
    scheduler(runtime, True)
    armed(runtime)
    off = {"inicio": "21:00", "fim": "06:00", "confirmado": "1"}
    before = len(services.settings.called("set_scheduler_enabled"))
    asked(act(client, "/gravacao/agendador", acao="gravar_agora", **off), "desligar")
    assert len(services.settings.called("set_scheduler_enabled")) == before
    act(client, "/gravacao/agendador", acao="gravar_agora", ciente_somente_leitura="1", **off)
    assert services.settings.called("set_scheduler_enabled")[-1] == ((False, "janela"), {})
    assert 'name="ciente_somente_leitura" value="1" disabled data-confirmado' in client.get("/gravacao").text


def test_confirmacao_vencida_volta_e_campos_tortos_sao_recusados(
    runtime: SimpleNamespace, client: TestClient
) -> None:
    """Programar com fluxo já rodando ou desligar sem espera: volta para a Gravação; tipo torto: 400."""
    armed(runtime)
    assert client.get(f"{CONFIRM}?tipo=programar").headers["location"] == "/gravacao"
    runtime.services.archive.flow.update(busy=False, phase="idle")
    assert client.get(f"{CONFIRM}?tipo=desligar").headers["location"] == "/gravacao"
    for query in ("tipo=outro", "tipo=programar&inicio=" + "1" * 40, ""):
        assert client.get(f"{CONFIRM}?{query}").status_code == 400, query


# --------------------------------------------------------------- regressões dos logs reais do dono


def test_regressao_17_12_ligar_a_caixa_oferece_programar(
    runtime: SimpleNamespace, client: TestClient
) -> None:
    """17/12: app aberto com o agendador desligado; ligar a caixa não pode só gravar true e ficar parado."""
    response = act(client, "/gravacao/agendador", acao="salvar", ativo="1", inicio="21:00", fim="06:00")
    asked(response, "programar")
    scheduler(runtime, True)  # mesmo que a pessoa escolha só salvar, a tela diz que nada está programado
    act(client, "/gravacao/agendador", acao="so_salvar", ativo="1", inicio="21:00", fim="06:00")
    html = client.get("/gravacao").text
    assert "Ligado, mas nada programado: clique em Programar gravação." in html
    assert ">Ligado, nada programado</span>" in html


def test_regressao_18_12_parar_na_espera_e_novo_horario(runtime: SimpleNamespace, client: TestClient) -> None:
    """18/12: Parar na espera vira cancelar (com aviso) e mudar o início para 13:05 oferece programar."""
    scheduler(runtime, True)
    armed(runtime)
    act(client, "/gravacao/parar")
    assert CANCELLED in client.get("/gravacao").text
    runtime.services.archive.flow.update(busy=False, active=False, phase="idle", waiting=None)
    response = act(client, "/gravacao/agendador", acao="salvar", ativo="1", inicio="13:05", fim="06:00")
    assert asked(response, "programar")["inicio"] == ["13:05"]
    fields = {"ativo": "1", "inicio": "13:05", "fim": "06:00", "confirmado": "1"}
    act(client, "/gravacao/agendador", acao="programar", **fields)
    assert runtime.services.archive.called("start")[-1][0] == ("live",)


def test_regressao_08_12_desmarcar_na_espera_nao_grava_sem_confirmacao(
    runtime: SimpleNamespace, client: TestClient
) -> None:
    """08/12: desmarcar o agendador com a gravação esperando não pode liberar o job real sem confirmação."""
    scheduler(runtime, True)
    armed(runtime)
    services = runtime.services
    asked(act(client, "/gravacao/agendador", acao="salvar", inicio="21:00", fim="06:00"), "desligar")
    services.archive.codes["start"] = "busy"
    act(client, "/gravacao/iniciar", modo="live", confirmado="1", inicio="21:00", fim="06:00")
    assert services.settings.called("set_scheduler_enabled") == []
    assert services.settings.called("save_scheduler") == []
    assert services.settings.called("save_times_on_start") == [], "início recusado não desliga a caixa"


# --------------------------------------------------------------------------- JavaScript (Node)

JS = Path(__file__).resolve().parents[2] / "src" / "storio_archiver" / "web" / "static" / "js"
FAKE_FORM = """
class Elemento { constructor(dados = {}) { Object.assign(this, dados); this.attrs = {}; this.dataset ||= {}; }
  setAttribute(n, v) { this.attrs[n] = v; } removeAttribute(n) { delete this.attrs[n]; }
  hasAttribute(n) { return n in this.attrs; } }
globalThis.HTMLFormElement = class extends Elemento {};
const ouvintes = [];
const dialogo = { returnValue: '', aberto: 0, showModal() { this.aberto += 1; },
  addEventListener(_n, f) { ouvintes.push(f); },
  querySelectorAll() { return []; } };
globalThis.document = { getElementById: (id) => (id === 'agendador-programar' || id === 'agendador-desligar'
  ? Object.assign(dialogo, { id }) : null) };
const acao = { value: 'salvar' };
const confirmado = { disabled: true };
const caixa = { checked: true };
const secao = { dataset: { ocupado: 'false', esperando: 'false' } };
const formulario = new HTMLFormElement({ envios: 0, checkValidity: () => true,
  requestSubmit() { this.envios += 1; }, closest: () => secao,
  querySelector: (s) => ({ '[data-agendador-acao]': acao, '[data-agendador-caixa]': caixa,
    '#inicio': { value: '13:05' }, '#fim': { value: '18:00' } })[s] || null,
  querySelectorAll: (s) => (s === '[data-confirmado]' ? [confirmado] : []) });
formulario.attrs['data-agendador'] = '';
const salvar = new Elemento(); salvar.attrs['data-agendador-salvar'] = '';
const iniciar = new Elemento();
const evento = (submitter) => ({ target: formulario, submitter, impedido: false,
  preventDefault() { this.impedido = true; } });
"""


@pytest.mark.skipif(NODE is None, reason="Node não está instalado")
def test_javascript_do_agendador_pergunta_antes_de_salvar() -> None:
    """Ligado e nada rodando: o Salvar abre o diálogo; Programar envia com acao e confirmado."""
    code = (
        "import { aoEnviarAgendador, perguntaDoSalvar, lerAtalho, minutoSeguinte } "
        f"from '{(JS / 'agendador.js').as_uri()}';"
        + FAKE_FORM
        + "const perguntas = [perguntaDoSalvar(true, {ocupado: 'false'}),"
        "perguntaDoSalvar(true, {ocupado: 'true'}),"
        "perguntaDoSalvar(false, {esperando: 'true'}), perguntaDoSalvar(false, {esperando: 'false'})];"
        "const pelo_inicio = evento(iniciar); aoEnviarAgendador(pelo_inicio);"
        "const pelo_salvar = evento(salvar); aoEnviarAgendador(pelo_salvar);"
        "dialogo.returnValue = 'programar'; ouvintes.splice(0).forEach((f) => f());"
        "const depois = evento(null); aoEnviarAgendador(depois);"
        "secao.dataset.ocupado = 'true'; const ocupado = evento(salvar); aoEnviarAgendador(ocupado);"
        "console.log(JSON.stringify([perguntas, pelo_inicio.impedido, pelo_salvar.impedido, dialogo.id,"
        " acao.value, confirmado.disabled, formulario.envios, depois.impedido, ocupado.impedido,"
        " lerAtalho('21:00-06:00'), lerAtalho('x'), minutoSeguinte(1439), minutoSeguinte(0, -1)]));"
    )
    assert run_node(code) == [
        ["programar", "", "desligar", ""],
        False,
        True,
        "agendador-programar",
        "programar",
        False,
        1,
        False,
        False,
        ["21:00", "06:00"],
        None,
        0,
        1439,
    ]


@pytest.mark.skipif(NODE is None, reason="Node não está instalado")
def test_javascript_do_agendador_voltar_nao_envia() -> None:
    """Desligar com programação: Voltar fecha o diálogo sem mexer em nada."""
    code = (
        f"import {{ aoEnviarAgendador }} from '{(JS / 'agendador.js').as_uri()}';"
        + FAKE_FORM
        + "caixa.checked = false; secao.dataset.esperando = 'true';"
        "const e = evento(salvar); aoEnviarAgendador(e);"
        "dialogo.returnValue = 'voltar'; ouvintes.splice(0).forEach((f) => f());"
        "console.log(JSON.stringify([e.impedido, dialogo.id, acao.value, confirmado.disabled,"
        " formulario.envios]));"
    )
    assert run_node(code) == [True, "agendador-desligar", "salvar", True, 0]

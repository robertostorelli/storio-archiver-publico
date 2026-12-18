"""Gravação: estado do fluxo na página, ações por formulário, confirmações sem JavaScript, avisos e papéis."""

from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
from apoio_servicos import carregar_retrato
from apoio_web import act, lan_app, local_app, make_runtime
from estados_exemplo import retrato
from fastapi.testclient import TestClient

STEPS = ("conexao", "planilha", "leitura_local", "fita", "envio", "gravando", "conclusao")
PEND03 = (
    "A planilha está em somente leitura. A gravação em fita acontece, mas a planilha não é atualizada: "
    "status e Job ID não são gravados, e com o agendador ligado o mesmo item pode ser gravado de novo."
)
CONFIRM_TEXT = (
    "ATENÇÃO: Você está prestes a iniciar a gravação REAL no servidor LTO Archiware P5."
    "\n\nDeseja prosseguir com a gravação LIVE?"
)


@pytest.fixture
def runtime(tmp_path: Path) -> SimpleNamespace:
    """Runtime de mentira com config.ini (a página sem o aviso de configuração ausente)."""
    made = make_runtime(tmp_path)
    made.paths.config_file.write_text("[General]\n", encoding="utf-8")
    return made


@pytest.fixture
def client(runtime: SimpleNamespace) -> TestClient:
    """Cliente local já entrado."""
    return local_app(runtime)


def tag(html: str, pattern: str) -> str:
    """Devolve a primeira tag de abertura que casa com o padrão (atributos inclusos)."""
    found = re.search(rf"<[a-z]+ [^>]*{pattern}[^>]*>", html)
    assert found, pattern
    return found.group(0)


def step_class(html: str, step: str) -> str:
    """Devolve a classe do passo na lista de passos ("" sem classe)."""
    found = re.search(rf'<li data-passo="{step}"(?: class="([a-z]+)")?>', html)
    assert found, step
    return found.group(1) or ""


def test_pagina_mostra_o_estado_do_fluxo(runtime: SimpleNamespace, client: TestClient) -> None:
    """Gravando: título do item, frase, os quatro números, anel, barra, passos, job e etiqueta da fase."""
    runtime.services.archive.flow.update(
        active=True,
        busy=True,
        phase="running",
        item_active=True,
        item_title="Item Atual: 260105_ALFA",
        status_text="Gravando para fita: 42% concluído (Decorridos: 30s)",
        overall_text="1 / 3 (33%)",
        size_text="1.20 GB / 12 arq",
        speed_text="118.4 MB/s",
        eta_text="00:37:12",
        item_pct=42.4,
        step="gravando",
        job_id="11267",
    )
    html = client.get("/gravacao").text
    for text in (
        '<h2 id="item-titulo" data-texto="flow.item_title" data-traduz>Item Atual: 260105_ALFA</h2>',
        "Gravando para fita: 42% concluído (Decorridos: 30s)",
        '<p class="numero-valor texto" data-texto="flow.overall_text">1 / 3 (33%)</p>',
        '<p class="numero-valor texto" data-texto="flow.size_text" data-traduz>1.20 GB / 12 arq</p>',
        '<p class="numero-valor texto" data-texto="flow.speed_text" data-traduz>118.4 MB/s</p>',
        '<p class="numero-valor texto" data-texto="flow.eta_text" data-traduz>00:37:12</p>',
        'stroke-dashoffset="57.6"',
        '<div class="anel-valor">42%</div>',
        'value="42.4" data-valor="flow.item_pct"',
        '<span class="mono" data-texto="flow.job_id">11267</span>',
    ):
        assert text in html, text
    assert [step_class(html, step) for step in STEPS] == ["feito"] * 5 + ["atual", ""]
    assert 'data-mostra-igual="flow.phase:running">' in html
    assert 'data-mostra-igual="flow.phase:idle" hidden>' in html


@pytest.mark.parametrize(
    ("phase", "label"),
    [
        ("idle", "Ocioso"),
        ("preparing", "Preparando"),
        ("running", "Gravando"),
        ("waiting", "Espera do agendador"),
    ],
)
def test_etiqueta_de_cada_fase(runtime: SimpleNamespace, client: TestClient, phase: str, label: str) -> None:
    """Só a etiqueta da fase atual fica visível; as outras três vêm escondidas."""
    runtime.services.archive.flow.update(phase=phase)
    html = client.get("/gravacao").text
    shown = re.findall(r'data-mostra-igual="flow\.phase:([a-z]+)">', html)
    assert shown == [phase]
    assert re.search(
        rf'data-mostra-igual="flow\.phase:{phase}">(?:<span class="ponto(?: pulsa)?"></span>)?{label}<', html
    )


def test_espera_do_agendador_mostra_o_texto_da_variante(runtime: SimpleNamespace, client: TestClient) -> None:
    """Espera: etiqueta própria e a frase da variante do legado."""
    text = "Fora da janela de gravação (21:00 às 06:00). Aguardando início às 21:00... (14:05)"
    waiting = {"variant": "outside", "start": "21:00", "end": "06:00", "now": "14:05", "text": text}
    runtime.services.archive.flow.update(phase="waiting", status_text=text, waiting=waiting)
    html = client.get("/gravacao").text
    assert f'data-texto="flow.status_text" data-traduz>{text}</p>' in html
    assert 'data-espera="outside"' in tag(html, 'id="item-atual"')
    assert re.search(r'data-mostra-igual="flow\.waiting\.variant:outside">Fora da janela<', html)
    assert 'data-texto="flow.waiting.start">21:00</span>' in html
    assert 'data-texto="flow.waiting.now">14:05</span>' in html


@pytest.mark.parametrize(
    ("level", "title"),
    [
        ("ok", "Processo concluído"),
        ("alerta", "Processo concluído"),
        ("erro", "Erro crítico"),
        ("parado", "Gravação parada"),
        ("info", "Sem pendências"),
    ],
)
def test_resultado_final_por_nivel(
    runtime: SimpleNamespace, client: TestClient, level: str, title: str
) -> None:
    """A faixa de resultado aparece com o nível em data-nivel, o título e o corpo do legado (com quebras)."""
    body = "Gravação concluída com sucesso!\n\nItens arquivados: 2\nErros encontrados: 0"
    result = {"status": "x", "level": level, "title": title, "text": body, "success_count": 2}
    runtime.services.archive.flow["result"] = result | {"error_count": 0, "finished_at": "", "mode": "live"}
    html = client.get("/gravacao").text
    section = tag(html, 'id="resultado"')
    assert 'class="area-resultado resultado"' in section and f'data-nivel="{level}"' in section
    assert 'data-marca="nivel:flow.result.level"' in section and 'role="status"' in section
    assert " hidden" not in section
    assert f'data-texto="flow.result.title" data-traduz>{title}</h2>' in html
    assert (
        'class="texto-legado" data-texto="flow.result.text" data-traduz>'
        "Gravação concluída com sucesso!\n\nItens" in html
    )


def test_erro_marca_o_passo_que_falhou(runtime: SimpleNamespace, client: TestClient) -> None:
    """Com step_failed, o passo ganha a classe falhou (os anteriores ficam feitos)."""
    runtime.services.archive.flow.update(step="fita", step_failed="fita")
    html = client.get("/gravacao").text
    assert [step_class(html, step) for step in STEPS[:5]] == ["feito", "feito", "feito", "falhou", ""]


def test_pedido_de_parada_aparece(runtime: SimpleNamespace, client: TestClient) -> None:
    """Parada pedida: a frase do stop_text aparece; sem pedido, o bloco vem escondido."""
    assert 'data-mostra="flow.stop_requested" hidden>' in client.get("/gravacao").text
    runtime.services.archive.flow.update(stop_requested=True, stop_text="Vai parar depois deste item.")
    html = client.get("/gravacao").text
    assert 'data-mostra="flow.stop_requested">' in html and "Vai parar depois deste item." in html


def test_resultado_fica_ate_dispensar(runtime: SimpleNamespace, client: TestClient) -> None:
    """Sem resultado a faixa vem escondida; com ele, Dispensar chama o serviço e volta sem mensagem."""
    assert " hidden" in tag(client.get("/gravacao").text, 'id="resultado"')
    runtime.services.archive.flow["result"] = {"level": "ok", "title": "Processo concluído", "text": "fim"}
    html = client.get("/gravacao").text
    assert 'action="/gravacao/dispensar"' in html and ">Dispensar</button>" in html
    response = act(client, "/gravacao/dispensar")
    assert response.status_code == 303 and response.headers["location"] == "/gravacao"
    assert runtime.services.archive.called("dismiss_result") == [(("janela",), {})]
    assert " mensagem" not in client.get("/gravacao").text


def test_console_mostra_as_linhas_da_execucao(runtime: SimpleNamespace, client: TestClient) -> None:
    """O console traz só as linhas com seq até o cursor da página, com a classe do nível e o run_no."""
    for _ in range(2):
        runtime.bus.publish("LOG_LINE", {"line": "x", "level": "INFO"}, topic="log")
    runtime.services.archive.flow["run_no"] = 4
    runtime.services.archive.lines = [
        {"seq": 1, "line": "21-00-05 -> [INFO] Lendo dados da planilha Google Sheets...", "level": "INFO"},
        {"seq": 2, "line": "21-00-06 -> [SUCCESS] Fita ok", "level": "SUCCESS"},
        {"seq": 3, "line": "depois do cursor", "level": "WARNING"},
    ]
    html = client.get("/gravacao").text
    assert '<div class="log-linha nivel-info">21-00-05 -&gt; [INFO] Lendo dados da planilha' in html
    assert '<div class="log-linha nivel-success">21-00-06 -&gt; [SUCCESS] Fita ok</div>' in html
    assert "depois do cursor" not in html
    assert 'data-run-no="4"' in html and 'data-limite-console="2000"' in html
    assert 'data-topicos="state,log"' in html
    for name in ("console-rolagem", "console-linhas", "console-vazio", "console-contagem"):
        assert f'id="{name}"' in html


def test_processar_logado_por_formulario(runtime: SimpleNamespace, client: TestClient) -> None:
    """Caixa marcada liga, desmarcada desliga; cada código vira a mensagem da tabela."""
    settings = runtime.services.settings
    html = client.get("/gravacao").text
    box = tag(html, 'data-marcado="settings.processar_logado"')
    assert 'data-envia-ao-mudar="#processar-logado-aplicar"' in box
    assert 'class="botao pequeno so-sem-js" id="processar-logado-aplicar"' in html
    assert act(client, "/gravacao/processar-logado", ativo="1").status_code == 303
    assert "Configuração salva." in client.get("/gravacao").text
    act(client, "/gravacao/processar-logado")
    assert settings.called("set_processar_logado") == [((True, "janela"), {}), ((False, "janela"), {})]
    for code, text in (
        ("invalid", "Valor não aceito."),
        ("no_config", "Coloque o config.ini na pasta de dados ou importe do Bufalos em Configurações."),
        ("write_failed", "Valeu agora, mas não foi possível gravar no config.ini: vale só até fechar."),
    ):
        settings.codes["set_processar_logado"] = code
        act(client, "/gravacao/processar-logado", ativo="1")
        assert text in client.get("/gravacao").text, code
    settings.codes["set_processar_logado"] = "unchanged"
    act(client, "/gravacao/processar-logado", ativo="1")
    assert " mensagem" not in client.get("/gravacao").text


def test_agendador_formulario_unico(runtime: SimpleNamespace, client: TestClient) -> None:
    """Desligado e nada rodando: Salvar grava caixa e horário juntos; horário torto avisa; ação torta: 400."""
    settings = runtime.services.settings
    form = tag(client.get("/gravacao").text, 'id="form-agendador"')
    assert 'method="post" action="/gravacao/agendador"' in form and "data-agendador" in form
    act(client, "/gravacao/agendador", inicio="22:00", fim="05:30")
    assert settings.called("set_scheduler_enabled") == []
    assert settings.called("save_scheduler") == [((False, "22:00", "05:30", "janela"), {})]
    assert "Configuração salva." in client.get("/gravacao").text
    settings.codes["save_scheduler"] = "invalid"
    act(client, "/gravacao/agendador", ativo="1", inicio="25:99", fim="")
    assert "Horário inválido. Use HH:MM, de 00:00 a 23:59." in client.get("/gravacao").text
    calls = len(settings.calls)
    assert act(client, "/gravacao/agendador", acao="alternar").status_code == 400
    assert act(client, "/gravacao/agendador", acao="apagar").status_code == 400
    assert len(settings.calls) == calls


def test_agendador_caixa_nao_envia_sozinha_e_salvar_e_o_botao(client: TestClient) -> None:
    """A caixa não envia ao mudar; Salvar é o único botão de envio do formulário; acao vai escondida."""
    html = client.get("/gravacao").text
    form = html[html.index('id="form-agendador"') : html.index("</form>", html.index('id="form-agendador"'))]
    buttons = re.findall(r"<button [^>]*>", form)
    submits = [button for button in buttons if 'type="submit"' in button]
    assert len(submits) == 1 and "data-agendador-salvar" in submits[0] and "name=" not in submits[0]
    assert "data-envia-ao-mudar" not in form and "A caixa vale quando você salva." not in html
    assert '<input type="hidden" name="acao" value="salvar" data-agendador-acao>' in form
    assert 'name="confirmado" value="1" disabled data-confirmado' in form
    assert 'data-preenche-horario="21:00-06:00"' in form and 'data-preenche-horario="00:00-06:00"' in form


def test_dois_botoes_de_inicio_com_formnovalidate(tmp_path: Path) -> None:
    """Iniciar e Simular ficam fora do formulário do agendador, enviam por ele e não validam o horário."""
    runtime = make_runtime(tmp_path, debug=True)
    html = local_app(runtime).get("/gravacao").text
    live = tag(html, 'value="live"')
    dry = tag(html, 'value="dryrun"')
    for button in (live, dry):
        for attr in (
            'form="form-agendador"',
            'formaction="/gravacao/iniciar"',
            "formnovalidate",
            'data-desliga="flow.busy"',
        ):
            assert attr in button, attr
    assert f'data-confirma="{CONFIRM_TEXT}"' in live
    assert 'data-confirma-titulo="Confirmação de execução real"' in live
    assert 'data-confirma-ok="Iniciar gravação real"' in live and "data-confirma" not in dry
    assert html.index('value="live"') < html.index('id="form-agendador"'), "Ações vem antes do agendador"


def test_simular_so_com_debug(tmp_path: Path, runtime: SimpleNamespace, client: TestClient) -> None:
    """Sem debug o botão não existe e o POST responde 400; com debug inicia direto, sem confirmação."""
    assert 'value="dryrun"' not in client.get("/gravacao").text
    assert act(client, "/gravacao/iniciar", modo="dryrun").status_code == 400
    assert runtime.services.archive.called("start") == []
    debug = make_runtime(tmp_path / "debug", debug=True)
    local = local_app(debug)
    response = act(local, "/gravacao/iniciar", modo="dryrun", inicio="21:00", fim="06:00")
    assert response.status_code == 303 and response.headers["location"] == "/gravacao"
    ((args, kwargs),) = debug.services.archive.called("start")
    assert args == ("dryrun",)
    assert kwargs == {
        "origin": "janela",
        "interactive": True,
        "auto": False,
        "confirm_read_only": False,
        "ignore_schedule": False,
    }
    assert debug.services.settings.called("save_times_on_start") == [((False, "21:00", "06:00"), {})]
    assert "Simulação iniciada." in local.get("/gravacao").text


@pytest.mark.parametrize("mode", ["outro", ""])
def test_outros_modos_sao_recusados(tmp_path: Path, mode: str) -> None:
    """Qualquer modo fora da lista: 400 sem chamar o serviço."""
    runtime = make_runtime(tmp_path, debug=True)
    client = local_app(runtime)
    assert act(client, "/gravacao/iniciar", modo=mode, confirmado="1").status_code == 400
    assert runtime.services.archive.called("start") == []


def test_gravacao_real_pede_confirmacao(runtime: SimpleNamespace, client: TestClient) -> None:
    """Sem confirmado: 303 para a confirmação, sem salvar nem iniciar; a página confirma e inicia."""
    services = runtime.services
    response = act(client, "/gravacao/iniciar", modo="live", inicio="21:30", fim="05:00", ativo="1")
    assert response.status_code == 303
    location = urlsplit(response.headers["location"])
    assert location.path == "/gravacao/confirmar"
    assert parse_qs(location.query) == {
        "modo": ["live"],
        "inicio": ["21:30"],
        "fim": ["05:00"],
        "ativo": ["1"],
    }
    assert services.archive.called("start") == [] and services.settings.called("save_times_on_start") == []
    page = client.get(response.headers["location"]).text
    assert "<h1>Confirmação de execução real</h1>" in page
    assert "ATENÇÃO: Você está prestes a iniciar a gravação REAL no servidor LTO Archiware P5." in page
    for field in ('name="modo" value="live"', 'name="confirmado" value="1"', 'name="inicio" value="21:30"'):
        assert field in page, field
    assert 'name="fim" value="05:00"' in page and 'name="ativo" value="1"' in page
    assert 'name="ciente_somente_leitura"' not in page and 'href="/gravacao">Cancelar</a>' in page
    act(
        client,
        "/gravacao/iniciar",
        page=response.headers["location"],
        modo="live",
        confirmado="1",
        inicio="21:30",
        fim="05:00",
        ativo="1",
    )
    assert services.settings.called("save_times_on_start") == [((True, "21:30", "05:00"), {})]
    ((args, kwargs),) = services.archive.called("start")
    assert args == ("live",) and kwargs["confirm_read_only"] is False and kwargs["interactive"] is True
    assert "Gravação iniciada." in client.get("/gravacao").text


def test_confirmacao_sem_ativo_nao_leva_o_campo(client: TestClient) -> None:
    """ativo só entra na confirmação se veio marcado."""
    page = client.get("/gravacao/confirmar?modo=live&inicio=21:00&fim=06:00&ativo=").text
    assert 'name="ativo"' not in page


@pytest.mark.parametrize(
    "query", ["modo=dryrun", "modo=live&inicio=" + "1" * 40, "modo=live&fim=" + "2" * 40, ""]
)
def test_confirmacao_com_campos_fora_do_esperado(client: TestClient, query: str) -> None:
    """Confirmação com modo diferente de live ou campos longos demais: 400."""
    assert client.get(f"/gravacao/confirmar?{query}").status_code == 400


def test_confirmacao_com_fluxo_em_andamento_volta(runtime: SimpleNamespace, client: TestClient) -> None:
    """Com flow.busy, a confirmação devolve 303 para a Gravação."""
    runtime.services.archive.flow["busy"] = True
    response = client.get("/gravacao/confirmar?modo=live")
    assert response.status_code == 303 and response.headers["location"] == "/gravacao"


@pytest.mark.parametrize("valor", [None, False])
def test_aviso_sem_leitura_e_aviso_falso_nao_recarregam(
    runtime: SimpleNamespace, client: TestClient, valor: bool | None
) -> None:
    """PEND-03 ainda sem leitura (null) ou falso: o HTML leva "false", e a primeira leitura não recarrega."""
    runtime.services.watch.value = valor
    html = client.get("/gravacao").text
    assert 'data-recarrega="warnings.pend03" data-recarrega-valor="false"' in html


def test_planilha_somente_leitura_pede_confirmacao_extra(
    runtime: SimpleNamespace, client: TestClient
) -> None:
    """PEND-03: aviso vermelho, caixa obrigatória na confirmação e o serviço recebe confirm_read_only."""
    services = runtime.services
    services.watch.value = True
    html = client.get("/gravacao").text
    assert 'data-mostra="warnings.pend03">' in html and PEND03 in html
    live = tag(html, 'value="live"')
    assert "Iniciar mesmo assim" in live and PEND03 in live
    assert 'name="ciente_somente_leitura" value="1" disabled data-confirmado' in html
    assert 'data-recarrega="warnings.pend03" data-recarrega-valor="true"' in html
    page = client.get("/gravacao/confirmar?modo=live&inicio=21:00&fim=06:00").text
    assert re.search(r'<input type="checkbox" name="ciente_somente_leitura" value="1" required>', page)
    assert "Entendi: a planilha não vai ser atualizada" in page and PEND03 in page
    services.archive.codes["start"] = "confirm_read_only"
    response = act(client, "/gravacao/iniciar", modo="live", confirmado="1", inicio="21:00", fim="06:00")
    assert response.status_code == 303 and response.headers["location"].startswith(
        "/gravacao/confirmar?modo=live"
    )
    services.archive.codes["start"] = "started"
    act(client, "/gravacao/iniciar", modo="live", confirmado="1", ciente_somente_leitura="1")
    assert services.archive.called("start")[-1][1]["confirm_read_only"] is True


def test_segundo_inicio_recebe_409_com_o_estado(runtime: SimpleNamespace, client: TestClient) -> None:
    """busy: 409 com a página no estado atual e a mensagem; em JSON, o código e o retrato."""
    services = runtime.services
    services.archive.codes["start"] = "busy"
    services.archive.flow.update(busy=True, phase="running", item_title="Item Atual: BETA")
    page = act(client, "/gravacao/iniciar", modo="live", confirmado="1")
    assert page.status_code == 409
    assert "Já existe uma gravação em andamento." in page.text and "Item Atual: BETA" in page.text
    assert " disabled>" in tag(page.text, 'value="live"')
    answer = act(client, "/gravacao/iniciar", accept="application/json", modo="live", confirmado="1")
    assert answer.status_code == 409 and answer.json()["app"]["flow"]["item_title"] == "Item Atual: BETA"


def test_modo_desconhecido_pelo_servico_e_horario_que_nao_gravou(
    runtime: SimpleNamespace, client: TestClient
) -> None:
    """invalid_mode vira a mensagem da tabela; write_failed ao iniciar acrescenta o aviso do config.ini."""
    services = runtime.services
    services.archive.codes["start"] = "invalid_mode"
    act(client, "/gravacao/iniciar", modo="live", confirmado="1")
    assert "Modo de gravação desconhecido." in client.get("/gravacao").text
    services.archive.codes["start"] = "started"
    services.settings.codes["save_times_on_start"] = "write_failed"
    act(client, "/gravacao/iniciar", modo="live", confirmado="1")
    html = client.get("/gravacao").text
    assert "Gravação iniciada." in html and "vale só até fechar" in html
    services.archive.codes["start"] = "no_config"
    act(client, "/gravacao/iniciar", modo="live", confirmado="1")
    assert "Configuração não encontrada" in client.get("/gravacao").text


def test_parar_mostra_o_texto_de_parada(runtime: SimpleNamespace, client: TestClient) -> None:
    """stopping e already_stopping: mensagem info com o stop_text; idle: sem mensagem."""
    html = client.get("/gravacao").text
    assert 'data-liga="flow.busy" data-esconde="flow.stop_requested" disabled>' in html
    act(client, "/gravacao/parar")
    assert "Parando no próximo ponto seguro..." in client.get("/gravacao").text
    services = runtime.services
    services.archive.codes["request_stop"] = "already_stopping"
    services.archive.flow["stop_text"] = "Vai parar depois deste item."
    act(client, "/gravacao/parar")
    assert "Vai parar depois deste item." in client.get("/gravacao").text
    services.archive.codes["request_stop"] = "idle"
    services.archive.flow.update(stop_requested=False, stop_text="")
    act(client, "/gravacao/parar")
    assert " mensagem" not in client.get("/gravacao").text
    assert [args for args, _kw in services.archive.called("request_stop")] == [("janela",)] * 3


def test_configuracao_carregada(runtime: SimpleNamespace, client: TestClient) -> None:
    """O bloco do legado mostra P5, volume, SSH, página e o ID da planilha mascarado."""
    runtime.services.settings.extra.update(spreadsheet_id="1AbC***", ssh_text="Ativa (root@192.0.2.20)")
    html = client.get("/gravacao").text
    assert '<h2 id="config-titulo">Configuração carregada</h2>' in html
    for path, value in (
        ("settings.p5_ip", "192.0.2.10"),
        ("settings.p5_volume", "VOLUME-TESTE"),
        ("settings.ssh_text", "Ativa (root@192.0.2.20)"),
        ("settings.spreadsheet_page", "Fila"),
        ("settings.spreadsheet_id", "1AbC***"),
    ):
        assert re.search(rf'data-texto="{path}"(?: data-traduz)?>{re.escape(value)}</dd>', html), path


def test_avisos_da_gravacao(runtime: SimpleNamespace, client: TestClient) -> None:
    """PEND-02 com a lista dos jobs, início automático e nenhum PEND-01 (é da Varredura)."""
    html = client.get("/gravacao").text
    assert (
        'data-mostra="flow.inferred_jobs" hidden>' in html
        and 'data-mostra="flow.auto_started" hidden>' in html
    )
    assert "Isso não prova que ela está no catálogo" not in html
    jobs = [{"index": 1, "path": "Y:\\A", "job_id": "11267"}]
    runtime.services.archive.flow.update(
        inferred_jobs=jobs, inferred_text="Item 1: A (job 11267)", auto_started=True, job_id_inferred=True
    )
    html = client.get("/gravacao").text
    assert 'data-mostra="flow.inferred_jobs">' in html and "Item 1: A (job 11267)" in html
    assert "O Job ID de pelo menos um item foi deduzido da resposta do P5" in html
    assert "Esta gravação foi iniciada sozinha pelo agendador, em modo real." in html
    assert 'data-mostra="flow.job_id_inferred">Job ID deduzido' in html


def test_encerrar_so_na_janela_e_para_o_papel_local(tmp_path: Path, client: TestClient) -> None:
    """O link Encerrar existe só na janela local."""
    assert 'href="/encerrar"' in client.get("/gravacao").text
    server = local_app(make_runtime(tmp_path / "srv", mode="server"))
    assert 'href="/encerrar"' not in server.get("/gravacao").text


def test_quem_so_acompanha_nao_recebe_formularios(tmp_path: Path) -> None:
    """Somente acompanhar: etiqueta, valores em texto, nenhum formulário de ação e POST forjado com 403."""
    runtime, remote = lan_app(tmp_path, control=False, debug=True)
    html = remote.get("/gravacao").text
    assert "Somente acompanhar" in html
    assert re.findall(r'<form [^>]*method="post" action="/gravacao', html) == []
    for absent in ('id="form-agendador"', 'value="live"', 'value="dryrun"', "Dispensar", 'href="/encerrar"'):
        assert absent not in html, absent
    assert 'data-texto="settings.scheduler_start">21:00</dd>' in html
    for path in ("/gravacao/iniciar", "/gravacao/parar", "/gravacao/agendador", "/gravacao/processar-logado"):
        assert act(remote, path, modo="dryrun").status_code == 403, path
    assert remote.get("/gravacao/confirmar?modo=live").status_code == 403
    assert runtime.services.archive.calls == [] and runtime.services.settings.called("save_scheduler") == []


def test_controle_pela_rede_inicia_sem_oauth(tmp_path: Path) -> None:
    """Com controle pela rede, o início chega com origin de rede e interactive=False."""
    runtime, remote = lan_app(tmp_path, control=True)
    html = remote.get("/gravacao").text
    assert 'id="form-agendador"' in html and 'href="/encerrar"' not in html
    act(remote, "/gravacao/iniciar", modo="live", confirmado="1")
    ((_args, kwargs),) = runtime.services.archive.called("start")
    assert kwargs["origin"] == "rede 192.168.50.77" and kwargs["interactive"] is False


# ------------------------------------------------------------------------------------- M3: estados

ITEM_STATES = {
    "ocioso": {"fase": "idle", "resultado": ""},
    "preparando": {"fase": "preparing", "ocupado": "true"},
    "gravando": {"fase": "running", "ocupado": "true", "parando": "false"},
    "espera-outside": {"fase": "waiting", "espera": "outside"},
    "espera-paused": {"fase": "waiting", "espera": "paused"},
    "espera-idle": {"fase": "waiting", "espera": "idle"},
    "espera-retry": {"fase": "waiting", "espera": "retry"},
    "parando": {"fase": "running", "parando": "true"},
    "concluido": {"fase": "idle", "resultado": "ok"},
    "alerta": {"fase": "idle", "resultado": "alerta"},
    "erro": {"fase": "idle", "resultado": "erro", "falhou": "fita"},
    "parado": {"fase": "idle", "resultado": "parado"},
    "sem-pendencias": {"fase": "idle", "resultado": "info"},
}


@pytest.mark.parametrize("state", sorted(ITEM_STATES))
def test_item_atual_desenhado_por_estado(tmp_path: Path, state: str) -> None:
    """PAR-206: cada retrato de exemplo nasce no servidor com os data-* do «Item atual» já preenchidos."""
    runtime = make_runtime(tmp_path)
    carregar_retrato(runtime.services, retrato(state))
    html = local_app(runtime).get("/gravacao").text
    item = tag(html, 'id="item-atual"')
    assert 'data-marca="fase:flow.phase resultado:flow.result.level espera:flow.waiting.variant' in item
    for name, value in ITEM_STATES[state].items():
        assert f'data-{name}="{value}"' in item, (state, name)
    app = retrato(state)
    result = tag(html, 'id="resultado"')
    level = (app["flow"]["result"] or {}).get("level", "")
    assert f'data-nivel="{level}"' in result and ((" hidden" in result) == (not level))
    if app["flow"]["waiting"]:
        assert re.search(r'<div class="espera" data-mostra="flow\.waiting">', html)
    if state == "parando":
        assert re.search(r'data-mostra="flow\.stop_requested">[^<]*<span data-texto="flow\.stop_text"', html)
        assert re.search(
            r'<button type="button" class="botao perigo" disabled data-mostra="flow.stop_requested">', html
        )
    if state == "erro":
        assert step_class(html, "fita") == "falhou" and ">Falhou aqui<" in html
        assert 'data-mostra-igual="flow.step_failed:fita">Fita</span>' in html
        assert 'class="numero numero-geral erro"' in html


def test_quatro_numeros_com_os_valores_iniciais_do_legado(client: TestClient) -> None:
    """PAR-207: os quatro cartões com os textos iniciais do legado (gui.py:289-301)."""
    html = client.get("/gravacao").text
    values = re.findall(r'<p class="numero-valor texto" data-texto="flow\.([a-z_]+)"[^>]*>([^<]*)</p>', html)
    assert values == [
        ("overall_text", "0 / 0 (0%)"),
        ("size_text", "-- / --"),
        ("speed_text", "0.0 MB/s"),
        ("eta_text", "Aguardando..."),
    ]
    assert 'class="area-numeros numeros"' in html


def test_acoes_sempre_existem_mesmo_para_quem_so_acompanha(tmp_path: Path) -> None:
    """Sem controle, o bloco Ações traz a etiqueta e a frase, sem formulário (a grade não ganha buraco)."""
    runtime, remote = lan_app(tmp_path, control=False)
    html = remote.get("/gravacao").text
    block = html[html.index('class="area-acoes') : html.index('class="area-agendador')]
    assert "Quem só acompanha não inicia nem para a gravação." in block and "<form" not in block
    assert "Somente acompanhar" in block


def test_somente_leitura_marca_as_acoes(tmp_path: Path) -> None:
    """PEND-03: Ações com data-somente-leitura="true" e a nota com o cadeado."""
    runtime = make_runtime(tmp_path)
    carregar_retrato(runtime.services, retrato("somente-leitura"))
    html = local_app(runtime).get("/gravacao").text
    assert 'data-somente-leitura="true"' in tag(html, 'class="area-acoes')
    assert re.search(r'class="nota-somente-leitura" data-mostra="warnings.pend03">', html)


def test_simular_na_planilha_so_local_com_debug_e_confirmacao(tmp_path: Path) -> None:
    """dryrun_sheet: só debug e papel local; sempre passa pela confirmação com a caixa obrigatória."""
    plain = make_runtime(tmp_path / "sem")
    client = local_app(plain)
    assert 'value="dryrun_sheet"' not in client.get("/gravacao").text
    assert act(client, "/gravacao/iniciar", modo="dryrun_sheet", confirmado="1").status_code == 400
    assert client.get("/gravacao/confirmar?modo=dryrun_sheet").status_code == 400
    runtime = make_runtime(tmp_path / "debug", debug=True)
    local = local_app(runtime)
    html = local.get("/gravacao").text
    button = tag(html, 'value="dryrun_sheet"')
    assert 'data-confirma-titulo="Simular gravando na planilha"' in button and "formnovalidate" in button
    assert 'name="ciente_planilha" value="1" disabled data-confirmado' in html
    asked = act(local, "/gravacao/iniciar", modo="dryrun_sheet", confirmado="1", inicio="21:00", fim="06:00")
    location = urlsplit(asked.headers["location"])
    assert asked.status_code == 303 and location.path == "/gravacao/confirmar"
    assert parse_qs(location.query, keep_blank_values=True) == {
        "modo": ["dryrun_sheet"],
        "inicio": ["21:00"],
        "fim": ["06:00"],
        "ativo": [""],
        "ignorar": [""],
    }
    page = local.get(asked.headers["location"]).text
    assert (
        "Entendi: a planilha vai ser alterada" in page and 'name="ciente_planilha" value="1" required' in page
    )
    assert runtime.services.archive.called("start") == []
    act(local, "/gravacao/iniciar", modo="dryrun_sheet", confirmado="1", ciente_planilha="1")
    ((args, kwargs),) = runtime.services.archive.called("start")
    assert args == ("dryrun_sheet",) and kwargs["ignore_schedule"] is False
    assert "Simulação na planilha iniciada." in local.get("/gravacao").text
    _remote_runtime, remote = lan_app(tmp_path / "rede", control=True, debug=True)
    assert 'value="dryrun_sheet"' not in remote.get("/gravacao").text
    assert (
        act(remote, "/gravacao/iniciar", modo="dryrun_sheet", confirmado="1", ciente_planilha="1").status_code
        == 400
    )


def test_ignorar_agendador_so_nas_simulacoes(tmp_path: Path) -> None:
    """ignorar_agendador vale para dryrun e dryrun_sheet com debug e papel local; no live é ignorado."""
    runtime = make_runtime(tmp_path, debug=True)
    local = local_app(runtime)
    html = local.get("/gravacao").text
    agendador = html[
        html.index('id="form-agendador"') : html.index("</form>", html.index('id="form-agendador"'))
    ]
    assert '<input type="checkbox" name="ignorar_agendador" value="1">' in agendador, "perto do agendador"
    act(local, "/gravacao/iniciar", modo="dryrun", ignorar_agendador="1")
    act(local, "/gravacao/iniciar", modo="live", confirmado="1", ignorar_agendador="1")
    act(
        local,
        "/gravacao/iniciar",
        modo="dryrun_sheet",
        confirmado="1",
        ciente_planilha="1",
        ignorar_agendador="1",
    )
    calls = runtime.services.archive.called("start")
    assert [(args[0], kwargs["ignore_schedule"]) for args, kwargs in calls] == [
        ("dryrun", True),
        ("live", False),
        ("dryrun_sheet", True),
    ]
    assert "O agendador foi ignorado." in local.get("/gravacao").text
    asked = act(local, "/gravacao/iniciar", modo="dryrun_sheet", confirmado="1", ignorar_agendador="1")
    assert "ignorar=1" in asked.headers["location"]
    page = local.get(asked.headers["location"]).text
    assert 'name="ignorar_agendador" value="1"' in page
    _remote_runtime, remote = lan_app(tmp_path / "rede", control=True, debug=True)
    act(remote, "/gravacao/iniciar", modo="dryrun", ignorar_agendador="1")
    ((_args, kwargs),) = _remote_runtime.services.archive.called("start")
    assert kwargs["ignore_schedule"] is False, "pela rede o agendador nunca é ignorado"


def test_anel_nao_pinta_os_icones_de_estado() -> None:
    """O CSS do anel fala só do SVG dele: os ícones de resultado lá dentro não giram nem engrossam."""
    folder = Path(__file__).resolve().parents[2] / "src/storio_archiver/web/static/css/components"
    css = (folder / "anel.css").read_text(encoding="utf-8")
    assert not re.search(r"\.anel\s+(svg|circle)\b", css)
    assert ".anel > svg {" in css and ".anel > svg circle {" in css

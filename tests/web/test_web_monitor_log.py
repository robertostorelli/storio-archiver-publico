"""Monitor P5 (só com debug) e Log (histórico, filtro, nível e o .zip de suporte)."""

from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from apoio_web import act, lan_app, local_app, make_runtime
from fastapi.testclient import TestClient

WEB = Path(__file__).resolve().parents[2] / "src" / "storio_archiver" / "web"


@pytest.fixture
def runtime(tmp_path: Path) -> SimpleNamespace:
    """Runtime de mentira com debug ligado."""
    return make_runtime(tmp_path, debug=True)


@pytest.fixture
def client(runtime: SimpleNamespace) -> TestClient:
    """Cliente local já entrado."""
    return local_app(runtime)


def test_monitor_so_com_debug(tmp_path: Path, runtime: SimpleNamespace, client: TestClient) -> None:
    """Sem debug, /monitor e /api/monitor respondem 404 e o item some do menu; com debug, 200."""
    off = local_app(make_runtime(tmp_path / "off"))
    assert off.get("/monitor").status_code == 404 and off.get("/api/monitor").status_code == 404
    assert "Monitor P5" not in off.get("/gravacao").text
    assert client.get("/monitor").status_code == 200 and client.get("/api/monitor").status_code == 200
    assert 'href="/monitor"' in client.get("/gravacao").text
    runtime.store.change(debug=False)
    assert client.get("/monitor").status_code == 404


def test_monitor_tem_os_blocos_e_o_copiar(runtime: SimpleNamespace, client: TestClient) -> None:
    """Quatro linhas de status, três blocos de texto, o campo do Copiar e a raiz com URL e impressão."""
    data = runtime.services.monitor.data
    data.update(
        action_text="Ação: Gravando <job>",
        commands_text="# Comandos Tcl enviados via nsdchat (12:00:01):\n\nJob 11267 describe\n",
        commands_plain="# Comandos Tcl enviados via nsdchat (12:00:01):\n\nJob 11267 describe",
        fingerprint="abcdef012345",
    )
    html = client.get("/monitor").text
    assert "<h1>Monitor P5</h1>" in html and "Status do Archiware P5 em tempo real" in html
    for key in ("action_text", "server_text", "activity_text", "job_text"):
        assert f'<p class="monitor-linha" data-monitor="{key}">' in html, key
    for key, title in (
        ("commands_text", "Últimos comandos gerados (Tcl / nsdchat)"),
        ("output_text", "Última resposta do P5 (stdout)"),
        ("history_text", "Histórico recente de comandos"),
    ):
        assert f'data-monitor="{key}"' in html and title in html, key
    assert "Ação: Gravando &lt;job&gt;" in html
    field = re.search(r'<textarea id="monitor-comandos"[^>]*>', html).group(0)
    assert "readonly" in field and "hidden" in field and 'data-monitor="commands_plain"' in field
    assert ">\n# Comandos Tcl enviados" not in html and "Job 11267 describe</textarea>" in html
    button = re.search(r"<button [^>]*data-copiar-texto=\"#monitor-comandos\"[^>]*>", html).group(0)
    assert "Copiar comandos Tcl" in html and button
    assert 'role="status"' in html and "Comandos Tcl copiados para a área de transferência!" in html
    assert 'data-monitor-url="/api/monitor"' in html and 'data-fingerprint="abcdef012345"' in html
    assert '<span class="so-com-js">Atualização automática ativa (1 s)</span>' in html
    assert '<a class="botao pequeno so-sem-js" href="/monitor">Atualizar</a>' in html


def test_api_monitor_devolve_o_retrato(runtime: SimpleNamespace, client: TestClient) -> None:
    """/api/monitor devolve as chaves da tabela do item 2.8, como o serviço entrega."""
    body = client.get("/api/monitor").json()
    assert set(body.pop("i18n")) == {"action_text", "server_text", "activity_text", "job_text"}
    assert body == runtime.services.monitor.data
    assert {"action_text", "commands_plain", "history_count", "active_job_id", "fingerprint"} <= set(body)


def test_monitor_js_redesenha_pelo_conteudo() -> None:
    """monitor.js troca as linhas sempre e os blocos só quando a impressão muda; consulta a cada 1 s."""
    source = (WEB / "static" / "js" / "monitor.js").read_text(encoding="utf-8")
    assert "const INTERVALO_MS = 1000;" in source and "document.hidden" in source
    assert "retrato.fingerprint" in source and "pagina.dataset.fingerprint" in source
    for key in ("action_text", "server_text", "activity_text", "job_text"):
        assert f"'{key}'" in source


def test_monitor_pela_rede_so_le(tmp_path: Path) -> None:
    """Quem acompanha pela rede vê o Monitor (com debug), sem nada que mude estado."""
    _runtime, remote = lan_app(tmp_path, control=False, debug=True)
    html = remote.get("/monitor").text
    assert (
        remote.get("/api/monitor").status_code == 200
        and 'method="post" action="/' not in html.split("<main")[1]
    )


def test_log_le_o_historico_com_filtro(runtime: SimpleNamespace, client: TestClient) -> None:
    """Os parâmetros viram history(arquivo, NÍVEL, busca, página); linhas com a classe do nível."""
    logs = runtime.services.logs
    logs.file_list = [
        {"index": 0, "name": "ingest.log", "size": 10, "modified": ""},
        {"index": 1, "name": "ingest.log.1", "size": 10, "modified": ""},
    ]
    logs.page = {
        "lines": [
            {"line": "28-11-2026 - 21-00-05 -> [ERROR] <falhou>", "level": "ERROR"},
            {"line": "28-11-2026 - 21-00-04 -> [INFO] ok", "level": "INFO"},
        ],
        "page": 2,
        "pages": 3,
        "total": 1002,
    }
    html = client.get("/log?arquivo=1&nivel=error&busca=fita&pagina=2").text
    assert logs.called("history") == [((1, "ERROR", "fita", 2), {})]
    assert (
        '<div class="log-linha nivel-error">28-11-2026 - 21-00-05 -&gt; [ERROR] &lt;falhou&gt;</div>' in html
    )
    assert '<option value="1" selected>ingest.log.1</option>' in html
    assert '<option value="ERROR" selected>ERROR</option>' in html and 'value="fita"' in html
    assert "Página 2 de 3" in html and "1.002 linhas" in html
    assert 'href="/log?arquivo=1&amp;nivel=ERROR&amp;busca=fita&amp;pagina=1">Anterior</a>' in html
    assert 'href="/log?arquivo=1&amp;nivel=ERROR&amp;busca=fita&amp;pagina=3">Próxima</a>' in html
    assert '<form method="get" action="/log">' in html and ">Filtrar</button>" in html


def test_log_parametros_tortos_nao_quebram(runtime: SimpleNamespace, client: TestClient) -> None:
    """Arquivo e página que não são número viram os padrões; a busca é cortada em 200 caracteres."""
    response = client.get("/log?arquivo=x&pagina=-&busca=" + "a" * 500)
    assert response.status_code == 200
    ((args, _kwargs),) = runtime.services.logs.called("history")
    assert args[0] == 0 and args[3] == 1 and len(args[2]) == 200


def test_log_vazio_e_trace_so_com_debug(tmp_path: Path, client: TestClient) -> None:
    """Sem linhas, o estado vazio (com filtro, o texto do filtro); TRACE só aparece com debug ligado."""
    html = client.get("/log").text
    assert "Nenhuma linha ainda" in html and '<option value="TRACE"' in html
    assert 'id="log-vazio">' in html and "Nenhuma linha com esse filtro" not in html
    assert "Nenhuma linha com esse filtro" in client.get("/log?nivel=ERROR").text
    off = local_app(make_runtime(tmp_path / "off")).get("/log").text
    assert '<option value="TRACE"' not in off and '<option value="">Todos</option>' in off


def test_nivel_do_log_so_para_o_papel_local(
    tmp_path: Path, runtime: SimpleNamespace, client: TestClient
) -> None:
    """O bloco «Nível do log» e o link de suporte só existem para o papel local; o POST volta para /log."""
    html = client.get("/log").text
    for text in ("Nível do log", "Arquivo ingest.log", "Arquivo JSONL", "Transcrição do P5", "Tela"):
        assert text in html, text
    assert 'name="next" value="/log"' in html and 'href="/log/suporte.zip"' in html
    response = act(
        client, "/configuracoes/log", page="/log", destino="ingest", nivel="WARNING", guardar="1", next="/log"
    )
    assert response.status_code == 303 and response.headers["location"] == "/log"
    assert runtime.services.settings.called("set_log_level") == [(("ingest", "WARNING", True, "janela"), {})]
    assert "Configuração salva." in client.get("/log").text
    other = act(
        client, "/configuracoes/log", page="/log", destino="jsonl", nivel="INFO", next="https://fora.example"
    )
    assert other.headers["location"] == "/configuracoes"
    assert runtime.services.settings.called("set_log_level")[-1][0][2] is False
    runtime.services.settings.codes["set_log_level"] = "invalid"
    act(client, "/configuracoes/log", page="/log", destino="x", nivel="TRACE", next="/log")
    assert "Nível de log não aceito." in client.get("/log").text
    _remote_runtime, remote = lan_app(tmp_path / "rede", control=True)
    remote_html = remote.get("/log").text
    assert "Nível do log" not in remote_html and "suporte.zip" not in remote_html


def test_zip_de_suporte_so_local(tmp_path: Path, runtime: SimpleNamespace, client: TestClient) -> None:
    """O .zip sai como anexo application/zip para o papel local; pela rede, mesmo com controle, 403."""
    response = client.get("/log/suporte.zip")
    assert response.status_code == 200 and response.headers["content-type"] == "application/zip"
    assert 'filename="storio-archiver-suporte-20260101-120000.zip"' in response.headers["content-disposition"]
    assert response.content.startswith(b"PK")
    assert runtime.services.logs.called("support_zip") == [(("janela",), {})]
    _remote_runtime, remote = lan_app(tmp_path / "rede", control=True)
    assert remote.get("/log/suporte.zip").status_code == 403


# ------------------------------------------------------------------------------------- M3


def test_monitor_tres_areas_desenhadas(runtime: SimpleNamespace, client: TestClient) -> None:
    """PAR-264: status e as três áreas (comandos, resposta, histórico), cada uma com rolagem própria."""
    runtime.services.monitor.data["active_job_id"] = "10234"
    html = client.get("/monitor").text
    assert 'class="bento pagina-monitor" id="pagina"' in html and 'data-job="10234"' in html
    order = [html.index(f'class="area-{name} ') for name in ("status", "comandos", "resposta", "historico")]
    assert order == sorted(order)
    for kind, key in (
        ("comandos", "commands_text"),
        ("resposta", "output_text"),
        ("historico", "history_text"),
    ):
        assert re.search(rf'<pre class="monitor-texto {kind}" data-monitor="{key}" tabindex="0"', html), kind
    assert 'class="etiqueta teal job-ativo"' in html
    css = (WEB / "static" / "css" / "components" / "paginas.css").read_text(encoding="utf-8")
    assert ".monitor-texto.comandos {\n  color: var(--good);" in css
    assert ".monitor-texto.historico {\n  color: var(--text-dim);" in css and "overflow: auto;" in css
    states = (WEB / "static" / "css" / "components" / "estados.css").read_text(encoding="utf-8")
    assert '.pagina-monitor:not([data-job=""]) .monitor-status .job-ativo' in states


def test_log_ao_vivo_so_sem_filtro(runtime: SimpleNamespace, client: TestClient) -> None:
    """O tópico log só vem na página 1, sem nível, sem busca e no arquivo atual; senão, a nota."""
    live = client.get("/log").text
    assert 'data-topicos="state,log"' in live and 'data-pausa="#log-rolagem"' in live
    assert "Ao vivo só sem filtro" not in live and 'id="log-rolagem" role="log" aria-live="off"' in live
    for query in ("nivel=INFO", "busca=x", "arquivo=1", "pagina=2"):
        html = client.get(f"/log?{query}").text
        assert 'data-topicos="state"' in html and "Ao vivo só sem filtro" in html, query
        assert "data-pausa" not in html, query
    source = (WEB / "static" / "js" / "log.js").read_text(encoding="utf-8")
    assert "export function iniciarLog(" in source and "noTopo: true" in source
    assert "descricaoDoCodigo" in source and "LIMITE_PADRAO = 500" in source


def test_nivel_com_duracao_por_formulario(runtime: SimpleNamespace, client: TestClient) -> None:
    """duracao vira revert_minutes; guardar vence a duração; padrao volta agora; valor fora da lista, 400."""
    html = client.get("/configuracoes").text
    for value in ('value=""', 'value="15"', 'value="60"', 'value="240"'):
        assert value in html[html.index('id="log-duracao"') :], value
    assert 'name="acao" value="padrao" formnovalidate' in html
    settings = runtime.services.settings
    act(client, "/configuracoes/log", page="/configuracoes", destino="ingest", nivel="INFO", duracao="15")
    act(
        client,
        "/configuracoes/log",
        page="/configuracoes",
        destino="ingest",
        nivel="INFO",
        duracao="60",
        guardar="1",
    )
    act(client, "/configuracoes/log", page="/configuracoes", destino="ingest", nivel="INFO")
    assert settings.called("set_log_level") == [
        (("ingest", "INFO", False, "janela", 15), {}),
        (("ingest", "INFO", True, "janela"), {}),
        (("ingest", "INFO", False, "janela"), {}),
    ]
    back = act(
        client, "/configuracoes/log", page="/configuracoes", destino="jsonl", acao="padrao", next="/log"
    )
    assert back.status_code == 303 and back.headers["location"] == "/log"
    assert settings.called("reset_log_level") == [(("jsonl", "janela"), {})]
    for fields in ({"duracao": "30"}, {"acao": "apagar"}):
        response = act(
            client, "/configuracoes/log", page="/configuracoes", destino="ingest", nivel="INFO", **fields
        )
        assert response.status_code == 400, fields
    settings.extra["log_revert"] = {"ingest": "2026-01-01T12:15:00"}
    assert "Volta para DEBUG às 12:15" in client.get("/configuracoes").text


def test_nivel_em_leitura_para_quem_nao_e_local(tmp_path: Path) -> None:
    """Configurações pela rede: o bloco nível existe em leitura (sem formulário), e a senha também."""
    _runtime, remote = lan_app(tmp_path, control=True)
    html = remote.get("/configuracoes").text
    block = html[html.index('class="area-nivel') : html.index('class="area-demais')]
    assert "Arquivo ingest.log" in block and "<form" not in block
    senha = html[html.index('class="area-senha') : html.index('class="area-https')]
    assert "Sem senha" in senha and "<form" not in senha


def test_copiar_log_inteiro(runtime: SimpleNamespace, client: TestClient) -> None:
    """Log e console da Gravação têm o botão; o texto sai em text/plain e a página de copiar tem o campo."""
    for pagina in ("/log", "/gravacao"):
        html = client.get(pagina).text
        assert 'href="/log/copiar" data-copiar-de="/log/texto.txt"' in html, pagina
    texto = client.get("/log/texto.txt")
    assert texto.status_code == 200 and texto.headers["content-type"].startswith("text/plain")
    assert texto.text == "linha 1 do log\nlinha 2 do log\n"
    pagina = client.get("/log/copiar").text
    assert 'id="log-texto"' in pagina and "linha 2 do log" in pagina


def test_copiar_log_tambem_para_quem_acompanha_pela_rede(tmp_path: Path) -> None:
    """Quem só acompanha pela rede vê a página Log, então também pode copiar o log (já mascarado)."""
    _remote_runtime, remote = lan_app(tmp_path / "rede", control=False)
    assert remote.get("/log/texto.txt").status_code == 200

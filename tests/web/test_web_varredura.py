"""Varredura: escanear, tabela paginada, seleção, ordenação, inclusão com confirmação, CSV, cópia e papéis."""

from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from apoio_servicos import carregar_retrato
from apoio_web import act, lan_app, local_app, make_runtime
from estados_exemplo import retrato
from fastapi.testclient import TestClient

WEB = Path(__file__).resolve().parents[2] / "src" / "storio_archiver" / "web"
PEND01 = (
    '"Logado" aqui quer dizer que o P5 devolveu um identificador para a pasta. '
    "Isso não prova que ela está no catálogo. "
    'Confira as linhas marcadas "sem fita nem data" antes de apagar qualquer original.'
)
BUSY = "Já existe uma varredura ou inclusão em andamento."
STALE = "A lista mudou depois que esta página foi aberta. Confira e tente de novo."


@pytest.fixture
def runtime(tmp_path: Path) -> SimpleNamespace:
    """Runtime de mentira com config.ini."""
    made = make_runtime(tmp_path)
    made.paths.config_file.write_text("[General]\n", encoding="utf-8")
    return made


@pytest.fixture
def client(runtime: SimpleNamespace) -> TestClient:
    """Cliente local já entrado."""
    return local_app(runtime)


def row(
    index: int, selected: bool = False, row_class: str = "not_indexed", unproven: bool = False
) -> dict[str, Any]:
    """Monta uma linha da tabela como ScanService.rows() devolve."""
    cells = [
        f"PASTA_{index:04d}",
        "Não Logado",
        "Não Cadastrado",
        "--",
        "--",
        "--",
        "1.234 B",
        f"Y:\\P\\{index}",
    ]
    return {
        "index": index,
        "selected": selected,
        "cells": cells,
        "row_class": row_class,
        "unproven": unproven,
    }


def fill(runtime: SimpleNamespace, rows: list[dict[str, Any]], rev: int = 5) -> None:
    """Põe linhas e o retrato de uma varredura concluída no dublê."""
    selected = sum(1 for item in rows if item["selected"])
    runtime.services.scan.table = rows
    runtime.services.scan.scan.update(
        phase="done",
        scan_no=1,
        rev=rev,
        total=len(rows),
        selected=selected,
        selection_text=f"Selecionadas: {selected} / {len(rows)}",
        can_insert=selected > 0,
    )


def test_escanear_e_ver_o_resultado(runtime: SimpleNamespace, client: TestClient) -> None:
    """POST das pastas chama o serviço; a página mostra as linhas com classe, marca e etiqueta do PEND-01."""
    response = act(client, "/varredura/escanear", page="/varredura", pastas="Y:\\01_CLIENTE\n", subpastas="1")
    assert response.status_code == 303 and response.headers["location"] == "/varredura"
    assert runtime.services.scan.called("start") == [
        (("Y:\\01_CLIENTE\n", True), {"origin": "janela", "interactive": True})
    ]
    html = client.get("/varredura").text
    assert " mensagem" not in html
    fill(
        runtime,
        [row(0, True, "indexed"), row(1, False, "error"), row(2, False, "not_indexed", unproven=True)],
    )
    runtime.services.scan.scan["status_text"] = "Varredura concluída: 3 pastas."
    html = client.get("/varredura").text
    assert '<tr role="row" id="linha-0" class="linha-indexed selecionada">' in html
    assert '<tr role="row" id="linha-1" class="linha-error">' in html
    assert '<tr role="row" id="linha-2" class="linha-not_indexed sem-prova">' in html
    assert html.count('aria-pressed="true"') == 1 and html.count('aria-pressed="false"') == 2
    assert html.count(">Selecionada<") == 1 and html.count(">Não selecionada<") == 2
    assert "PASTA_0002" in html and html.count("sem fita nem data</span>") == 1
    assert (
        "Varredura concluída: 3 pastas." in html
        and 'data-recarrega="scan.rev" data-recarrega-valor="5"' in html
    )
    assert 'data-texto="scan.selection_text" data-traduz>Selecionadas: 1 / 3<' in html


def test_subpastas_desmarcada_e_campo_que_volta(runtime: SimpleNamespace, client: TestClient) -> None:
    """Sem a caixa, subpastas=False; o campo volta com scan.text_input e a caixa com scan.expand_subdirs."""
    act(client, "/varredura/escanear", page="/varredura", pastas="Y:\\A")
    assert runtime.services.scan.called("start")[0][0] == ("Y:\\A", False)
    runtime.services.scan.scan.update(text_input="Y:\\A\nY:\\B", expand_subdirs=False)
    html = client.get("/varredura").text
    assert 'name="pastas" rows="4" data-preserva data-foco-busca>Y:\\A\nY:\\B</textarea>' in html
    assert re.search(r'<input type="checkbox" name="subpastas" value="1">', html)


def test_entrada_vazia_avisa(runtime: SimpleNamespace, client: TestClient) -> None:
    """empty: título e texto do legado."""
    runtime.services.scan.codes["start"] = "empty"
    act(client, "/varredura/escanear", page="/varredura", pastas="   ")
    html = client.get("/varredura").text
    assert (
        "Entrada vazia" in html
        and "Por favor, cole uma pasta base ou caminhos de pastas a verificar." in html
    )


def test_escanear_ocupado_responde_409(runtime: SimpleNamespace, client: TestClient) -> None:
    """busy: 409 com a página e a mensagem; no_config: a mensagem da configuração ausente."""
    runtime.services.scan.codes["start"] = "busy"
    response = act(client, "/varredura/escanear", page="/varredura", pastas="Y:\\A")
    assert response.status_code == 409 and BUSY in response.text and "<h1>Varredura</h1>" in response.text
    runtime.services.scan.codes["start"] = "no_config"
    act(client, "/varredura/escanear", page="/varredura", pastas="Y:\\A")
    assert "Coloque o config.ini na pasta de dados" in client.get("/varredura").text


def test_colar_e_limpar(runtime: SimpleNamespace, client: TestClient) -> None:
    """Colar só com JavaScript (com a dica sem JS); Limpar esvazia o campo e chama clear_input."""
    html = client.get("/varredura").text
    paste = re.search(r'<button type="button" [^>]*data-colar="#pastas"[^>]*>', html).group(0)
    assert "so-com-js" in paste
    assert '<p class="dica so-sem-js">Cole com Ctrl+V no campo.</p>' in html
    clear = re.search(r'<button type="submit" [^>]*formaction="/varredura/limpar"[^>]*>', html).group(0)
    assert 'data-limpar="#pastas"' in clear
    response = act(client, "/varredura/limpar", page="/varredura")
    assert response.status_code == 303 and runtime.services.scan.called("clear_input") == [((), {})]
    source = (WEB / "static" / "js" / "area.js").read_text(encoding="utf-8")
    assert "campo.value = `${campo.value}${texto}\\n`;" in source


def test_alternar_linha_por_formulario(runtime: SimpleNamespace, client: TestClient) -> None:
    """alternar leva índice, rev e página; volta para a mesma página; lista vencida responde 409."""
    fill(runtime, [row(0), row(1)], rev=7)
    html = client.get("/varredura").text
    form = html[html.index('id="form-selecao"') : html.index("</form>", html.index('id="form-selecao"'))]
    assert (
        'name="acao" value="alternar"' in form
        and 'name="rev" value="7"' in form
        and 'name="pagina" value="1"' in form
    )
    assert (
        '<button type="submit" class="botao pequeno marca-linha" form="form-selecao" name="indice" value="1"'
        in html
    )
    response = act(
        client, "/varredura/selecao", page="/varredura", acao="alternar", indice="1", rev="7", pagina="1"
    )
    assert response.status_code == 303 and response.headers["location"] == "/varredura?pagina=1#linha-1"
    assert runtime.services.scan.called("toggle") == [((1, 7), {})]
    runtime.services.scan.codes["toggle"] = "stale"
    stale = act(
        client, "/varredura/selecao", page="/varredura", acao="alternar", indice="1", rev="6", pagina="1"
    )
    assert stale.status_code == 409 and STALE in stale.text
    for fields in ({"indice": "x", "rev": "7"}, {"indice": "1", "rev": ""}, {"indice": "", "rev": "7"}):
        assert (
            act(client, "/varredura/selecao", page="/varredura", acao="alternar", **fields).status_code == 400
        )
    assert len(runtime.services.scan.called("toggle")) == 2


@pytest.mark.parametrize(
    ("acao", "which"),
    [
        ("nao_logadas", "unlogged_p5"),
        ("nao_cadastradas", "not_in_sheet"),
        ("todas", "all"),
        ("nenhuma", "none"),
    ],
)
def test_selecionar_em_grupo(runtime: SimpleNamespace, client: TestClient, acao: str, which: str) -> None:
    """Os quatro seletores viram select(which, rev); sem rev vale a lista toda (None)."""
    fill(runtime, [row(0)])
    html = client.get("/varredura").text
    assert f'name="acao" value="{acao}"' in html
    act(client, "/varredura/selecao", page="/varredura", acao=acao, pagina="1")
    act(client, "/varredura/selecao", page="/varredura", acao=acao, rev="5", pagina="1")
    assert runtime.services.scan.called("select") == [((which, None), {}), ((which, 5), {})]


def test_seletor_desconhecido_e_ocupado(runtime: SimpleNamespace, client: TestClient) -> None:
    """acao desconhecida ou rev torto: 400 sem chamar; ocupado: 409; sem resultado: aviso."""
    assert act(client, "/varredura/selecao", page="/varredura", acao="metade").status_code == 400
    assert act(client, "/varredura/selecao", page="/varredura", acao="todas", rev="x").status_code == 400
    assert runtime.services.scan.called("select") == []
    runtime.services.scan.codes["select"] = "busy"
    response = act(client, "/varredura/selecao", page="/varredura", acao="todas")
    assert response.status_code == 409 and BUSY in response.text
    runtime.services.scan.codes["select"] = "empty"
    act(client, "/varredura/selecao", page="/varredura", acao="todas")
    assert "Ainda não há resultado de varredura." in client.get("/varredura").text


def test_tabela_tem_nove_colunas_e_ordena(runtime: SimpleNamespace, client: TestClient) -> None:
    """Nove colunas na ordem do serviço, a primeira «Sel.», aria-sort e seta; ordenar chama sort(coluna)."""
    fill(runtime, [row(0)])
    runtime.services.scan.sorted = {"folder": "ascending"}
    html = client.get("/varredura").text
    heads = re.findall(r"<th scope=\"col\"[^>]*>(.*?)</th>", html, re.S)
    assert len(heads) == 9
    assert '<span aria-hidden="true">Sel.</span><span class="sr-only">Ordenar por Sel.</span>' in heads[0]
    assert '<span aria-hidden="true">Pasta / Projeto</span>' in heads[1]
    assert '<span class="sr-only">Ordenar por Pasta / Projeto</span>' in heads[1]
    assert '<span class="seta" aria-hidden="true"> ▲</span>' in heads[1]
    assert re.search(r'<th scope="col" role="columnheader" class="col-p1" aria-sort="ascending">', html)
    assert html.count("aria-sort=") == 1
    assert '<form id="form-ordenar" method="post" action="/varredura/ordenar">' in html
    assert 'form="form-ordenar" name="coluna" value="path" class="tabela-ordenar"' in html
    response = act(client, "/varredura/ordenar", page="/varredura", coluna="folder")
    assert response.status_code == 303 and runtime.services.scan.called("sort") == [(("folder",), {})]
    runtime.services.scan.codes["sort"] = "busy"
    assert act(client, "/varredura/ordenar", page="/varredura", coluna="folder").status_code == 409
    runtime.services.scan.codes["sort"] = "invalid"
    act(client, "/varredura/ordenar", page="/varredura", coluna="qualquer")
    assert "Valor não aceito." in client.get("/varredura").text


def test_paginas_de_500_linhas(runtime: SimpleNamespace, client: TestClient) -> None:
    """1.200 linhas: 3 páginas; a 2ª traz da 501ª à 1.000ª; página fora do intervalo vira a mais próxima."""
    fill(runtime, [row(index) for index in range(1200)])
    html = client.get("/varredura?pagina=2").text
    assert (
        "PASTA_0500" in html
        and "PASTA_0999" in html
        and "PASTA_0499" not in html
        and "PASTA_1000" not in html
    )
    assert "Página 2 de 3" in html
    assert (
        'href="/varredura?pagina=1">Anterior</a>' in html and 'href="/varredura?pagina=3">Próxima</a>' in html
    )
    last = client.get("/varredura?pagina=99").text
    assert "Página 3 de 3" in last and "PASTA_1199" in last and "Próxima</a>" not in last
    assert "Página 1 de 3" in client.get("/varredura?pagina=abc").text


def test_estados_vazios(runtime: SimpleNamespace, client: TestClient) -> None:
    """Sem varredura e varredura sem pastas têm o próprio estado vazio."""
    html = client.get("/varredura").text
    assert (
        "Nenhuma varredura ainda" in html and "Cole as pastas acima e clique em Escanear e comparar." in html
    )
    runtime.services.scan.scan.update(scan_no=1, phase="done")
    assert "Nenhuma pasta encontrada" in client.get("/varredura").text


def test_adicionar_pede_confirmacao_e_inclui(runtime: SimpleNamespace, client: TestClient) -> None:
    """Sem confirmado vai para a confirmação (quantidade e rev); confirmado inclui com o rev; stale é 409."""
    fill(runtime, [row(0, True), row(1, True), row(2, True), row(3)], rev=9)
    html = client.get("/varredura").text
    button = re.search(r'<button [^>]*data-liga="scan.can_insert"[^>]*>', html).group(0)
    assert (
        'data-confirma-titulo="Confirmação de inclusão"' in button
        and 'data-confirma-ok="Adicionar"' in button
    )
    assert "Deseja adicionar 3 pasta(s) à planilha com status &#39;AutoLogagem&#39;?" in button
    assert 'name="confirmado" value="1" disabled data-confirmado' in html
    response = act(client, "/varredura/adicionar", page="/varredura", rev="9")
    assert response.status_code == 303 and response.headers["location"] == "/varredura/confirmar-inclusao"
    assert runtime.services.scan.called("insert_selected") == []
    page = client.get("/varredura/confirmar-inclusao").text
    assert "<h1>Confirmação de inclusão</h1>" in page and "Deseja adicionar 3 pasta(s)" in page
    assert 'name="rev" value="9"' in page and 'name="confirmado" value="1"' in page
    assert ">Adicionar</button>" in page and 'href="/varredura">Cancelar</a>' in page
    act(client, "/varredura/adicionar", page="/varredura/confirmar-inclusao", rev="9", confirmado="1")
    assert runtime.services.scan.called("insert_selected") == [
        ((9,), {"origin": "janela", "interactive": True})
    ]
    assert "Inclusão iniciada." in client.get("/varredura").text
    runtime.services.scan.codes["insert_selected"] = "stale"
    stale = act(client, "/varredura/adicionar", page="/varredura", rev="8", confirmado="1")
    assert stale.status_code == 409 and STALE in stale.text
    assert act(client, "/varredura/adicionar", page="/varredura", rev="x", confirmado="1").status_code == 400


def test_adicionar_sem_selecao(runtime: SimpleNamespace, client: TestClient) -> None:
    """Confirmação sem nada selecionado volta com «Nenhuma seleção»; o serviço também pode recusar."""
    response = client.get("/varredura/confirmar-inclusao")
    assert response.status_code == 303 and response.headers["location"] == "/varredura"
    html = client.get("/varredura").text
    assert "Nenhuma seleção" in html and "Nenhuma pasta foi selecionada para inserção." in html
    runtime.services.scan.codes["insert_selected"] = "none_selected"
    act(client, "/varredura/adicionar", page="/varredura", rev="0", confirmado="1")
    assert "Nenhuma pasta foi selecionada para inserção." in client.get("/varredura").text


def test_aviso_da_ultima_operacao_e_dispensar(runtime: SimpleNamespace, client: TestClient) -> None:
    """scan.notice aparece com título e texto do legado; Dispensar chama dismiss_notice."""
    text = "Sucesso! 2 pasta(s) foram adicionadas à planilha com status 'AutoLogagem'."
    runtime.services.scan.scan["notice"] = {"level": "ok", "title": "AutoLogagem concluída", "text": text}
    html = client.get("/varredura").text
    section = re.search(r'<section [^>]*id="aviso-varredura"[^>]*>', html).group(0)
    assert (
        " hidden" not in section
        and 'data-nivel="ok"' in section
        and 'class="area-aviso-varredura resultado"' in section
    )
    assert "AutoLogagem concluída" in html and "Sucesso! 2 pasta(s)" in html
    act(client, "/varredura/dispensar", page="/varredura")
    assert runtime.services.scan.called("dismiss_notice") == [((), {})]


def test_exportar_csv_e_copiar(runtime: SimpleNamespace, client: TestClient) -> None:
    """CSV como anexo com o nome do serviço; sem resultado, «Aviso»; texto tabulado e a página de copiar."""
    scan = runtime.services.scan
    html = client.get("/varredura").text
    assert '<a class="botao" href="/varredura/exportar.csv" download>Exportar CSV</a>' in html
    assert 'href="/varredura/copiar" data-copiar-de="/varredura/tabela.tsv"' in html
    assert 'data-texto="scan.export_text"' in html
    empty = client.get("/varredura/exportar.csv")
    assert empty.status_code == 303 and empty.headers["location"] == "/varredura"
    html = client.get("/varredura").text
    assert "Aviso" in html and "Nenhum resultado de varredura disponível para exportar." in html
    assert client.get("/varredura/tabela.tsv").status_code == 404
    data = "\ufeffPasta;Status\r\nA;Logado\r\n".encode()
    scan.codes["export_csv"] = ("varredura_storio_20260101_120000.csv", data, 1)
    scan.codes["export_tsv"] = "Pasta\tStatus\nA\tLogado\n"
    response = client.get("/varredura/exportar.csv")
    assert response.status_code == 200 and response.content == data
    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    assert (
        response.headers["content-disposition"]
        == 'attachment; filename="varredura_storio_20260101_120000.csv"'
    )
    assert scan.called("export_csv")[-1] == (("janela",), {})
    tsv = client.get("/varredura/tabela.tsv")
    assert tsv.status_code == 200 and tsv.text == "Pasta\tStatus\nA\tLogado\n"
    assert tsv.headers["content-type"] == "text/plain; charset=utf-8"
    page = client.get("/varredura/copiar").text
    assert '<textarea class="area-texto mono" id="tabela-texto" rows="16" readonly autofocus>' in page
    assert "Pasta\tStatus\nA\tLogado" in page and "Selecione tudo e copie (Ctrl+C)." in page


def test_falha_ao_exportar(
    runtime: SimpleNamespace, client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    """Exceção ao montar o CSV: 303 com «Erro na exportação» e o texto do erro; WEB-EXPORT-FAIL no log."""
    runtime.services.scan.codes["export_csv"] = ValueError("coluna estranha")
    with caplog.at_level("WARNING", logger="storio.archiver.web"):
        response = client.get("/varredura/exportar.csv")
    assert response.status_code == 303
    html = client.get("/varredura").text
    assert (
        "Erro na exportação" in html
        and "Falha ao salvar o arquivo CSV:" in html
        and "coluna estranha" in html
    )
    assert any(getattr(record, "code", "") == "WEB-EXPORT-FAIL" for record in caplog.records)


def test_avisos_da_varredura(runtime: SimpleNamespace, client: TestClient) -> None:
    """PEND-01 sempre; PEND-03 só quando a planilha está em somente leitura."""
    html = client.get("/varredura").text
    assert PEND01.replace('"', "&#34;") in html or PEND01 in html
    assert 'data-mostra="warnings.pend03" hidden>' in html
    runtime.services.watch.value = True
    assert 'data-mostra="warnings.pend03">' in client.get("/varredura").text


def test_monitor_so_aparece_com_debug(tmp_path: Path, client: TestClient) -> None:
    """O link «Ver comandos do P5» só existe com debug."""
    assert 'href="/monitor"' not in client.get("/varredura").text
    debug = local_app(make_runtime(tmp_path / "d", debug=True))
    assert '<a class="botao fantasma" href="/monitor">Ver comandos do P5</a>' in debug.get("/varredura").text


def test_quem_so_acompanha_ve_sem_formularios(tmp_path: Path) -> None:
    """Somente acompanhar: sem formulários (nem de ordenar); títulos, setas, aria-sort e marcas em texto."""
    runtime, remote = lan_app(tmp_path, control=False)
    fill(runtime, [row(0, True), row(1)])
    runtime.services.scan.sorted = {"size": "descending"}
    runtime.services.scan.codes["export_tsv"] = "a\tb\n"
    html = remote.get("/varredura").text
    assert re.findall(r'<form [^>]*method="post"[^>]*action="/varredura', html) == []
    for absent in ("form-ordenar", "form-selecao", "tabela-ordenar", 'id="pastas"', "Adicionar selecionadas"):
        assert absent not in html, absent
    assert re.search(
        r'aria-sort="descending">Tam\. Origem<span class="seta" aria-hidden="true"> ▼</span></th>', html
    )
    assert '<span aria-hidden="true">[✓]</span><span class="sr-only">Selecionada</span>' in html
    assert remote.get("/varredura/exportar.csv").status_code == 303
    assert remote.get("/varredura/tabela.tsv").status_code == 200
    assert remote.get("/varredura/confirmar-inclusao").status_code == 403
    for path in ("/varredura/escanear", "/varredura/ordenar", "/varredura/selecao", "/varredura/adicionar"):
        assert act(remote, path, page="/varredura", acao="todas").status_code == 403, path
    assert [name for name, _a, _k in runtime.services.scan.calls if name != "export_csv"] == ["export_tsv"]


# ------------------------------------------------------------------------------------- M3

CSS = WEB / "static" / "css" / "components"
PRIORITY = {
    "sel": 1,
    "folder": 1,
    "p5_status": 1,
    "sheet_status": 1,
    "archive_date": 3,
    "archive_size": 3,
    "tape": 2,
    "size": 2,
    "path": 4,
}


def test_409_na_selecao_mostra_a_pagina_atual(runtime: SimpleNamespace, client: TestClient) -> None:
    """Lista vencida na página 2: o 409 renderiza a página 2 (não a 1), com a mensagem."""
    fill(runtime, [row(index) for index in range(1200)])
    runtime.services.scan.codes["toggle"] = "stale"
    page = act(
        client, "/varredura/selecao", page="/varredura", acao="alternar", indice="600", rev="1", pagina="2"
    )
    assert page.status_code == 409 and "Página 2 de 3" in page.text and "PASTA_0600" in page.text
    assert STALE in page.text
    runtime.services.scan.codes["sort"] = "busy"
    page = act(client, "/varredura/ordenar", page="/varredura", coluna="folder", pagina="3")
    assert page.status_code == 409 and "Página 3 de 3" in page.text
    runtime.services.scan.codes["insert_selected"] = "stale"
    page = act(client, "/varredura/adicionar", page="/varredura", rev="1", confirmado="1", pagina="2")
    assert page.status_code == 409 and "Página 2 de 3" in page.text


def test_selecao_volta_para_a_linha(runtime: SimpleNamespace, client: TestClient) -> None:
    """Uma linha volta até ela (#linha-I); as ações em massa e a ordenação voltam para a mesma página."""
    fill(runtime, [row(index) for index in range(600)])
    html = client.get("/varredura?pagina=2").text
    assert 'id="linha-550"' in html and html.count('name="pagina" value="2"') >= 3
    one = act(
        client, "/varredura/selecao", page="/varredura", acao="alternar", indice="550", rev="5", pagina="2"
    )
    assert one.headers["location"] == "/varredura?pagina=2#linha-550"
    many = act(client, "/varredura/selecao", page="/varredura", acao="todas", pagina="2")
    assert many.headers["location"] == "/varredura?pagina=2"
    sort = act(client, "/varredura/ordenar", page="/varredura", coluna="size", pagina="2")
    assert sort.headers["location"] == "/varredura?pagina=2"
    weird = act(client, "/varredura/selecao", page="/varredura", acao="todas", pagina="../x")
    assert weird.headers["location"] == "/varredura?pagina=1"


def test_tabela_por_prioridade_de_colunas(runtime: SimpleNamespace, client: TestClient) -> None:
    """PAR-221: col-pN em th e td, data-rotulo traduzido, papéis de tabela e o detalhe com as 8 células."""
    fill(runtime, [row(0, True, "indexed")])
    html = client.get("/varredura").text
    heads = re.findall(r'<th scope="col" role="columnheader" class="col-p(\d)"', html)
    assert [int(level) for level in heads] == list(PRIORITY.values())
    cells = re.findall(r'<td role="cell" class="col-p(\d)[^"]*" data-rotulo="([^"]*)"', html)
    assert [int(level) for level, _ in cells] == list(PRIORITY.values())
    assert [label for _, label in cells][:3] == ["Sel.", "Pasta / Projeto", "Status no P5"]
    assert 'role="table" data-navegavel' in html and '<tbody role="rowgroup">' in html
    detail = html[html.index('<details class="linha-detalhe">') : html.index("</details>")]
    assert "Detalhes de PASTA_0000" in detail
    pairs = re.findall(r'<div class="col-p(\d)"><dt>([^<]*)</dt><dd>([^<]*)</dd></div>', detail)
    assert len(pairs) == 8 and pairs[-1] == ("4", "Caminho Completo (Windows)", "Y:\\P\\0")
    assert 'class="tabela-caixa"' in html and "Linha 1 de 1" in html


def test_tabela_por_container_com_recuo() -> None:
    """tabela-prioridade.css: cartões abaixo de 37.5rem e quatro faixas por container, com recuo @media."""
    source = (CSS / "tabela-prioridade.css").read_text(encoding="utf-8")
    assert "container: tabela / inline-size;" in source
    assert "content: attr(data-rotulo);" in source
    for container, media in (("37.5rem", "37.5em"), ("52rem", "60em"), ("68rem", "80em"), ("90rem", "110em")):
        assert f"@container tabela (min-width: {container})" in source, container
        assert f"@media (min-width: {media})" in source, media
    fallback = source[source.index("@supports not (container-type: inline-size)") :]
    assert "@media (min-width: 37.5em)" in fallback and "@media (min-width: 110em)" in fallback
    assert "min-block-size: var(--touch)" in source.split(".linha-detalhe > summary {", 1)[1].split("}")[0]


def test_celula_da_selecao_leva_a_cor_da_linha() -> None:
    """A 1ª célula (td:first-child) tem o fundo da linha na tabela; no cartão, a selecionada tem um tom só."""
    source = (CSS / "tabela-prioridade.css").read_text(encoding="utf-8")
    first = (
        "td:first-child {\n    border-inline-start: .25rem solid var(--linha-cor);\n"
        "    background: var(--linha-fundo);"
    )
    assert first in source and first.replace("\n    ", "\n      ") in source
    cards = source.split("@container tabela (min-width: 37.5rem)", 1)[0]
    assert ".tabela-varredura tbody .selecionada td {\n  background: none;" in cards
    assert source.count(":is(thead tr, tbody tr, tbody .selecionada)") == 2


def test_cor_da_linha_por_estado_com_texto(runtime: SimpleNamespace, client: TestClient) -> None:
    """PAR-222: verde, amarelo e vermelho por classe da linha, com o texto do status na célula."""
    rows = [row(0, row_class="indexed"), row(1, row_class="not_indexed"), row(2, row_class="error")]
    rows[0]["cells"][1] = "Logado (VOL01)"
    rows[2]["cells"][1] = "Erro P5: sem resposta"
    fill(runtime, rows)
    html = client.get("/varredura").text
    for index, name, status in (
        (0, "indexed", "Logado (VOL01)"),
        (1, "not_indexed", "Não Logado"),
        (2, "error", "Erro P5"),
    ):
        line = html[
            html.index(f'id="linha-{index}"') : html.index("</tr>", html.index(f'id="linha-{index}"'))
        ]
        assert f'class="linha-{name}' in line and status in line, name
    source = (CSS / "tabela.css").read_text(encoding="utf-8")
    for name, color in (("indexed", "good"), ("not_indexed", "warn"), ("error", "danger")):
        block = source.split(f".tabela-varredura .linha-{name} {{", 1)[1].split("}")[0]
        assert f"--linha-cor: var(--{color});" in block and f"--linha-fundo: var(--{color}-soft);" in block
    assert "color: var(--text);" in source and "border-inline-start: .25rem solid var(--linha-cor);" in source


@pytest.mark.parametrize(
    ("state", "marks"),
    [
        ("varrendo", {"fase": "scanning", "ocupado": "true", "incluindo": "false"}),
        ("varredura-concluida", {"fase": "done", "ocupado": "false"}),
        ("varredura-erro", {"fase": "error"}),
        ("incluindo", {"fase": "done", "incluindo": "true", "ocupado": "true"}),
    ],
)
def test_varredura_desenhada_por_estado(tmp_path: Path, state: str, marks: dict[str, str]) -> None:
    """Cada estado da Varredura nasce com os data-* da raiz; incluindo troca o botão por «Adicionando…»."""
    runtime = make_runtime(tmp_path)
    carregar_retrato(runtime.services, retrato(state))
    runtime.services.scan.table = [row(0, True)]
    html = local_app(runtime).get("/varredura").text
    root = tag_of(html, 'id="pagina"')
    for name, value in marks.items():
        assert f'data-{name}="{value}"' in root, (state, name)
    if state == "incluindo":
        assert re.search(
            r'<button type="button" class="botao primario" disabled data-mostra="scan.inserting">', html
        )
        assert 'aria-busy="true"' in html
    if state == "varredura-concluida":
        values = re.findall(r'data-texto="scan\.counts\.([a-z_]+)">([^<]*)<', html)
        assert values == [("total", "40"), ("logged", "12"), ("pending", "28"), ("in_sheet", "9")]
    if state == "varredura-erro":
        assert 'data-nivel="erro"' in tag_of(html, 'id="aviso-varredura"')


def tag_of(html: str, pattern: str) -> str:
    """Devolve a primeira tag de abertura que casa com o padrão."""
    found = re.search(rf"<[a-z]+ [^>]*{pattern}[^>]*>", html)
    assert found, pattern
    return found.group(0)


def test_numeros_antes_da_primeira_varredura(client: TestClient) -> None:
    """Nunca varreu: os quatro cartões em «--»."""
    html = client.get("/varredura").text
    assert re.findall(r'data-texto="scan\.counts\.[a-z_]+">([^<]*)<', html) == ["--"] * 4

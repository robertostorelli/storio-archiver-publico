"""Integração do M2 ponta a ponta: app real (build_services + fábricas falsas), tudo por HTTP, sem rede."""

from __future__ import annotations

import configparser
import csv
import io
from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Any

from apoio_integracao import SUBPASTAS, esperar
from apoio_web import (
    LAN_SERVER,
    PASSWORD,
    act,
    client_for,
    csrf_of,
    form_token_of,
    lan_client,
    login_password,
    origin_of,
    quick_hash,
)
from fastapi.testclient import TestClient

JSON = "application/json"


def entrar(real: SimpleNamespace) -> TestClient:
    """Cliente desta máquina, entrado pelo token da abertura (o papel local)."""
    client = client_for(real.app)
    resposta = client.get(f"/entrar?token={real.runtime.local_token}")
    assert resposta.status_code == 303
    return client


def estado(client: TestClient) -> dict[str, Any]:
    """O retrato único, como o JavaScript o busca."""
    resposta = client.get("/api/state")
    assert resposta.status_code == 200
    return resposta.json()["app"]


def fluxo_terminou(client: TestClient) -> dict[str, Any] | None:
    """Devolve o retrato do fluxo quando a thread terminou com resultado guardado."""
    flow = estado(client)["flow"]
    return flow if not flow["busy"] and flow["result"] else None


def varredura_parada(client: TestClient) -> dict[str, Any] | None:
    """Devolve o retrato da varredura quando não há varredura nem inclusão."""
    scan = estado(client)["scan"]
    return scan if not scan["busy"] else None


def janela_fechada_agora() -> tuple[str, str]:
    """Uma janela de 1 minuto a 6 horas daqui: o agora fica fora dela (regra do mesmo dia)."""
    hora = (datetime.now() + timedelta(hours=6)).hour
    return f"{hora:02d}:00", f"{hora:02d}:01"


def test_api_state_traz_o_retrato_real(real: SimpleNamespace) -> None:
    """/api/state com o app real: fluxo ocioso, varredura pronta, configuração presente."""
    client = entrar(real)
    app = estado(client)
    assert app["flow"]["phase"] == "idle" and app["flow"]["busy"] is False
    assert app["scan"]["status_text"] == "Pronto para escanear."
    assert app["warnings"]["config_missing"] is False
    assert app["settings"]["spreadsheet_id"] != "ID-FALSO-PLANILHA-E2E-0000"  # mascarado
    assert "<h1" in client.get("/gravacao").text and client.get("/varredura").status_code == 200


def test_simulacao_chega_ao_fim_e_o_resultado_fica_ate_dispensar(real: SimpleNamespace) -> None:
    """Simular gravação: 303, segundo início recebe 409 com o retrato, FINISHED de sucesso, dispensar."""
    client = entrar(real)
    resposta = act(client, "/gravacao/iniciar", modo="dryrun")
    assert resposta.status_code == 303 and resposta.headers["location"] == "/gravacao"
    repetido = act(client, "/gravacao/iniciar", accept=JSON, modo="dryrun")
    assert repetido.status_code == 409
    assert repetido.json()["code"] == "busy" and repetido.json()["app"]["flow"]["busy"] is True
    flow = esperar(lambda: fluxo_terminou(client))
    assert flow["result"]["status"] == "success" and flow["result"]["mode"] == "dryrun"
    assert flow["result"]["title"] == "Processo concluído"
    assert flow["success_count"] == 2 and flow["overall_text"] == "2 / 2 (100%)"
    assert flow["status_text"] == "Processamento finalizado."
    assert not [call for call in real.planilha.calls if call[0] == "status"]  # simulação não grava status
    assert "Processo concluído" in client.get("/gravacao").text
    eventos = client.get("/api/events?since=0&topics=state").json()["events"]
    assert {"STARTING", "START", "FINISHED", "ENDED"} <= {e["data"].get("event") for e in eventos}
    assert act(client, "/gravacao/dispensar").status_code == 303
    assert estado(client)["flow"]["result"] is None


def test_parar_na_espera_do_agendador(real: SimpleNamespace) -> None:
    """Agendador salvo pela tela, janela fechada: o fluxo espera e «Parar» termina em «Gravação parada»."""
    client = entrar(real)
    inicio, fim = janela_fechada_agora()
    pergunta = act(client, "/gravacao/agendador", acao="salvar", ativo="1", inicio=inicio, fim=fim)
    assert pergunta.headers["location"].startswith("/gravacao/agendador/confirmar?tipo=programar")
    salvo = act(client, "/gravacao/agendador", acao="so_salvar", ativo="1", inicio=inicio, fim=fim)
    assert salvo.status_code == 303 and salvo.headers["location"] == "/gravacao"
    ini = configparser.ConfigParser()
    ini.read(real.runtime.paths.config_file, encoding="utf-8")
    assert ini["Scheduler"]["scheduler_start"] == inicio and ini["Scheduler"]["scheduler_enabled"] == "true"
    assert act(client, "/gravacao/iniciar", modo="dryrun").status_code == 303
    espera = esperar(lambda: estado(client)["flow"]["phase"] == "waiting")
    assert espera
    flow = estado(client)["flow"]
    assert flow["waiting"]["variant"] == "outside"
    assert flow["item_title"] == "Item Atual: Agendador Ativo (Monitoramento 24/7)"
    assert act(client, "/gravacao/parar").status_code == 303
    assert "Parando no próximo ponto seguro..." in client.get("/gravacao").text  # mensagem de retorno
    flow = esperar(lambda: fluxo_terminou(client))
    assert flow["result"]["status"] == "stopped" and flow["result"]["title"] == "Gravação parada"
    assert act(client, "/gravacao/parar").status_code == 303  # já parado: nada a fazer
    assert real.planilha.calls == []  # parou antes de ler a planilha


def test_varrer_selecionar_exportar_e_adicionar(real: SimpleNamespace) -> None:
    """Varredura de 3 pastas, seletores, CSV (BOM, ;, 10 colunas), inclusão confirmada e lista vencida."""
    client = entrar(real)
    pastas = "\n".join(str(real.acervo / nome) for nome in SUBPASTAS)
    resposta = act(client, "/varredura/escanear", page="/varredura", pastas=pastas, subpastas="")
    assert resposta.status_code == 303
    scan = esperar(lambda: varredura_parada(client))
    assert scan["phase"] == "done" and scan["total"] == 3
    assert scan["counts"]["in_sheet"] == 2
    pagina = client.get("/varredura").text
    assert all(nome in pagina for nome in SUBPASTAS)
    rev = str(scan["rev"])
    act(client, "/varredura/selecao", page="/varredura", acao="nenhuma", rev=rev)
    assert estado(client)["scan"]["selected"] == 0
    rev = str(estado(client)["scan"]["rev"])
    act(client, "/varredura/selecao", page="/varredura", acao="nao_cadastradas", rev=rev)
    scan = estado(client)["scan"]
    assert scan["selected"] == 1 and scan["selection_text"] == "Selecionadas: 1 / 3"
    exportado = client.get("/varredura/exportar.csv")
    assert exportado.status_code == 200 and exportado.headers["content-type"].startswith("text/csv")
    assert 'filename="varredura_storio_' in exportado.headers["content-disposition"]
    assert exportado.content.startswith(b"\xef\xbb\xbf")
    linhas = list(csv.reader(io.StringIO(exportado.content.decode("utf-8-sig")), delimiter=";"))
    assert len(linhas[0]) == 10 and len(linhas) == 2 and SUBPASTAS[2] in ";".join(linhas[1])
    assert SUBPASTAS[2] in client.get("/varredura/tabela.tsv").text
    _confirmar_e_incluir(client, real, str(scan["rev"]))


def _confirmar_e_incluir(client: TestClient, real: SimpleNamespace, rev: str) -> None:
    """Sem «confirmado» vai para a confirmação; lista vencida dá 409; confirmada, inclui na planilha."""
    pedido = act(client, "/varredura/adicionar", page="/varredura", rev=rev)
    assert pedido.status_code == 303
    assert pedido.headers["location"].startswith("/varredura/confirmar-inclusao")
    assert real.planilha.calls.count(("append", 1)) == 0
    vencido = act(client, "/varredura/adicionar", page="/varredura", rev="0", confirmado="1")
    assert vencido.status_code == 409
    feito = act(client, "/varredura/adicionar", page="/varredura", rev=rev, confirmado="1")
    assert feito.status_code == 303
    scan = esperar(lambda: varredura_parada(client))
    assert scan["notice"]["title"] == "AutoLogagem concluída"
    assert real.planilha.calls.count(("append", 1)) == 1
    novas = [linha for linha in real.planilha.rows if linha[1] == "AutoLogagem"]
    assert [linha[0] for linha in novas] == [str(real.acervo / SUBPASTAS[2])]
    assert "AutoLogagem concluída" in client.get("/varredura").text


def test_token_de_uso_unico_nao_repete_a_acao(real: SimpleNamespace) -> None:
    """O mesmo form_token duas vezes: a segunda não chama o serviço (o fluxo não reinicia)."""
    client = entrar(real)
    html = client.get("/gravacao").text
    dados = {"csrf_token": csrf_of(html), "form_token": form_token_of(html), "modo": "dryrun"}
    assert client.post("/gravacao/iniciar", data=dados, headers=origin_of(client)).status_code == 303
    run_no = estado(client)["flow"]["run_no"]
    segundo = client.post("/gravacao/iniciar", data=dados, headers=origin_of(client))
    assert segundo.status_code == 303
    assert "Esse pedido já tinha sido enviado" in client.get("/gravacao").text
    esperar(lambda: fluxo_terminou(client))
    assert estado(client)["flow"]["run_no"] == run_no == 1


def test_csrf_origem_e_sem_sessao(real: SimpleNamespace) -> None:
    """POST sem csrf_token ou de outro site: 403; sem sessão: página vai para /entrar e API dá 401."""
    anonimo = client_for(real.app)
    assert anonimo.get("/gravacao").status_code == 303
    assert anonimo.get("/api/state").status_code == 401
    client = entrar(real)
    origem = {"Origin": "http://127.0.0.1:8765"}
    assert client.post("/gravacao/iniciar", data={"modo": "dryrun"}, headers=origem).status_code == 403
    html = client.get("/gravacao").text
    alheio = {"Origin": "http://exemplo.invalid"}
    dados = {"csrf_token": csrf_of(html), "modo": "dryrun"}
    assert client.post("/gravacao/iniciar", data=dados, headers=alheio).status_code == 403
    assert estado(client)["flow"]["run_no"] == 0


def rede(control: bool) -> str:
    """Trecho do config.ini que liga o acesso pela rede com senha (e o controle, se pedido)."""
    controle = "true" if control else "false"
    return (
        f"\n[Web]\nweb_lan_access = true\nweb_lan_allow_control = {controle}\n"
        f"web_password_hash = {quick_hash(PASSWORD)}\n"
    )


def test_somente_acompanhar_pela_rede_nao_recebe_formularios(montador: Any) -> None:
    """Pela rede sem controle: vê a Gravação sem formulários de ação e o POST forjado recebe 403."""
    real = montador(rede(control=False))
    client = lan_client(real.app)
    assert login_password(client).status_code == 303
    pagina = client.get("/gravacao").text
    assert "Somente acompanhar" in pagina and 'action="/gravacao/iniciar"' not in pagina
    assert client.get("/configuracoes").status_code == 200
    assert act(client, "/gravacao/iniciar", modo="dryrun").status_code == 403
    assert estado(client)["flow"]["run_no"] == 0
    assert client.get(f"http://{LAN_SERVER}:8765/log/suporte.zip").status_code == 403


def test_controle_pela_rede_inicia_mas_nao_mexe_no_que_e_so_local(montador: Any) -> None:
    """Pela rede com controle: inicia a simulação; debug e senha continuam só locais (403)."""
    real = montador(rede(control=True))
    client = lan_client(real.app)
    assert login_password(client).status_code == 303
    assert act(client, "/gravacao/iniciar", modo="dryrun").status_code == 303
    assert act(client, "/configuracoes/debug", page="/configuracoes", ativo="").status_code == 403
    assert act(client, "/configuracoes/senha", page="/configuracoes", acao="remover").status_code == 403
    flow = esperar(lambda: fluxo_terminou(client))
    assert flow["result"]["status"] == "success"
    assert real.runtime.store.current().debug is True

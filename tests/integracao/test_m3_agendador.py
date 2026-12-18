"""Integração do agendador pela tela: app real, fluxo live em espera, frase ao vivo e cancelar sem gravar."""

from __future__ import annotations

import configparser
from types import SimpleNamespace
from typing import Any

from apoio_integracao import esperar
from apoio_web import act, client_for
from fastapi.testclient import TestClient
from test_m2_ponta_a_ponta import estado, fluxo_terminou, janela_fechada_agora


def entrar(real: SimpleNamespace) -> TestClient:
    """Cliente desta máquina, entrado pelo token da abertura."""
    client = client_for(real.app)
    assert client.get(f"/entrar?token={real.runtime.local_token}").status_code == 303
    return client


def agendador_no_ini(real: SimpleNamespace) -> str:
    """Lê scheduler_enabled do config.ini como ficou gravado."""
    ini = configparser.ConfigParser()
    ini.read(real.runtime.paths.config_file, encoding="utf-8")
    return ini["Scheduler"]["scheduler_enabled"]


def eventos_schedule(client: TestClient) -> list[dict[str, Any]]:
    """Os eventos SCHEDULE publicados até agora (com o i18n da web)."""
    eventos = client.get("/api/events?since=0&topics=state").json()["events"]
    return [evento["data"]["schedule"] for evento in eventos if evento["type"] == "SCHEDULE"]


def test_programar_mostra_programado_e_cancelar_nao_grava(real: SimpleNamespace) -> None:
    """Ligar + Programar arma o fluxo live (espera), a frase vira "Programado"; desligar pede confirmação."""
    client = entrar(real)
    inicio, fim = janela_fechada_agora()
    campos = {"ativo": "1", "inicio": inicio, "fim": fim}
    pergunta = act(client, "/gravacao/agendador", acao="salvar", **campos)
    assert pergunta.headers["location"].startswith("/gravacao/agendador/confirmar?tipo=programar")
    assert agendador_no_ini(real) == "false" and estado(client)["schedule"]["state"] == "off"
    act(client, "/gravacao/agendador", acao="programar", confirmado="1", **campos)
    assert agendador_no_ini(real) == "true"
    armado = esperar(lambda: estado(client)["schedule"]["state"] == "armed")
    assert armado
    app = estado(client)
    assert app["flow"]["mode"] == "live" and app["flow"]["auto_started"] is False
    assert app["schedule"]["text"].startswith("Programado: começa ") and inicio in app["schedule"]["text"]
    assert app["schedule"]["i18n"]["text"][0][0].startswith("schedule.text.armed_")
    assert {"unarmed", "armed"} <= {item["state"] for item in eventos_schedule(client)}
    assert "Programado: começa" in client.get("/gravacao").text
    desligar = act(client, "/gravacao/agendador", acao="salvar", inicio=inicio, fim=fim)
    assert desligar.headers["location"].startswith("/gravacao/agendador/confirmar?tipo=desligar")
    assert agendador_no_ini(real) == "true" and estado(client)["flow"]["busy"] is True
    act(client, "/gravacao/agendador", acao="cancelar_programacao", confirmado="1", inicio=inicio, fim=fim)
    flow = esperar(lambda: fluxo_terminou(client))
    assert flow["result"]["status"] == "stopped" and agendador_no_ini(real) == "false"
    assert real.planilha.calls == []  # nada foi lido nem gravado: a programação foi cancelada na espera
    assert estado(client)["schedule"]["state"] == "off"


def test_parar_na_espera_e_cancelar_programacao(real: SimpleNamespace) -> None:
    """Na espera, o Parar responde com a mensagem de programação cancelada; o agendador continua ligado."""
    client = entrar(real)
    inicio, fim = janela_fechada_agora()
    act(client, "/gravacao/agendador", acao="programar", confirmado="1", ativo="1", inicio=inicio, fim=fim)
    assert esperar(lambda: estado(client)["schedule"]["waiting"] is True)
    act(client, "/gravacao/parar")
    assert (
        "Programação cancelada. O app não vai gravar até você programar de novo."
        in client.get("/gravacao").text
    )
    esperar(lambda: fluxo_terminou(client))
    assert agendador_no_ini(real) == "true" and estado(client)["schedule"]["state"] == "unarmed"
    assert real.planilha.calls == []

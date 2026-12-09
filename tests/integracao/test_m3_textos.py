"""Integração do M3: uma simulação inteira em inglês, com todo texto de estado traduzível ou neutro."""

from __future__ import annotations

import re
from types import SimpleNamespace
from typing import Any

from apoio_integracao import esperar
from apoio_web import act, client_for
from fastapi.testclient import TestClient

from storio_archiver.services import text_codes

# Texto neutro: números, datas, unidades e sinais, sem palavra para traduzir (item 5.1 do contrato do M3).
NEUTRO = re.compile(r"(?:[\d\s/().,:%+\-]|--|[KMGT]?B/s|[KMGT]?B\b|ETA)*")
# Campos cujo valor vem da planilha, do P5 ou do disco (nome de pasta, fita): não têm modelo, por decisão.
DADOS_DE_FORA = frozenset({"flow.result.text"})


def entrar_em_ingles(real: SimpleNamespace) -> TestClient:
    """Cliente local, entrado pelo token da abertura, com o idioma da sessão trocado para inglês."""
    client = client_for(real.app)
    assert client.get(f"/entrar?token={real.runtime.local_token}").status_code == 303
    assert act(client, "/idioma", idioma="en-US").status_code == 303
    return client


def estado(client: TestClient) -> dict[str, Any]:
    """O retrato único, como o JavaScript o busca."""
    resposta = client.get("/api/state")
    assert resposta.status_code == 200
    return resposta.json()["app"]


def sem_traducao(app: dict[str, Any]) -> list[str]:
    """Campos de estado com texto que não tem código no i18n da parte e não é neutro."""
    faltam = []
    for campo in text_codes.FIELDS:
        parte, resto = campo.split(".", 1)
        valor = text_codes.read_path(app.get(parte) or {}, resto)
        if not isinstance(valor, str) or not valor.strip() or NEUTRO.fullmatch(valor):
            continue
        if resto not in (app.get(parte) or {}).get("i18n", {}) and campo not in DADOS_DE_FORA:
            faltam.append(f"{campo} = {valor!r}")
    return faltam


def coletar_ate_o_fim(client: TestClient, vistos: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Guarda cada retrato lido e devolve o fluxo quando ele terminou com resultado."""
    app = estado(client)
    vistos.append(app)
    flow = app["flow"]
    return flow if not flow["busy"] and flow["result"] else None


def test_simulacao_em_ingles_tem_todo_texto_de_estado_com_codigo(real: SimpleNamespace) -> None:
    """Do ocioso ao resultado: todo texto de estado de /api/state tem código ou é neutro."""
    client = entrar_em_ingles(real)
    vistos = [estado(client)]
    assert act(client, "/gravacao/iniciar", modo="dryrun").status_code == 303
    flow = esperar(lambda: coletar_ate_o_fim(client, vistos))
    assert flow["result"]["status"] == "success"
    faltam = sorted({item for app in vistos for item in sem_traducao(app)})
    assert not faltam, "Texto de estado sem código (nem neutro): " + "; ".join(faltam)
    assert vistos[-1]["flow"]["i18n"]["result.title"][0][0].startswith("flow.result.title.")


def test_pagina_em_ingles_mostra_o_estado_traduzido(real: SimpleNamespace) -> None:
    """Depois da simulação, a Gravação em inglês não mostra o título do resultado em português."""
    client = entrar_em_ingles(real)
    assert act(client, "/gravacao/iniciar", modo="dryrun").status_code == 303
    flow = esperar(lambda: coletar_ate_o_fim(client, []))
    html = client.get("/gravacao").text
    assert '<html lang="en-US"' in html or 'lang="en-US"' in html
    assert flow["result"]["title"] == "Processo concluído"  # o retrato segue em português (o legado)
    assert "Processo concluído" not in html and "Aguardando início do processo" not in html
    textos = client.get("/api/textos?v=x&lang=en-US").json()
    assert textos["lang"] == "en-US" and textos["textos"]["flow.status_text.idle"]

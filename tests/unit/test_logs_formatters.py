"""Testes dos formatos: linha do ingest.log (igual à do legado), JSONL e transcrição."""

from __future__ import annotations

import json
import logging
import re
import sys
from datetime import datetime

import pytest

from storio_archiver.logs.formatters import (
    CONTINUATION_PREFIX,
    INGEST_LINE_RE,
    IngestFormatter,
    JsonlFormatter,
    TranscriptFormatter,
    record_area,
)
from storio_archiver.logs.levels import LEVEL_NAMES, level_from_name

QUANDO = datetime(2026, 7, 23, 14, 30, 5, 123000).timestamp()


def registro(nivel: str = "INFO", msg: str = "Mensagem", dev: str = "", code: str = "", **extra):
    """Cria um LogRecord como o AppLogger criaria, com hora fixa."""
    record = logging.LogRecord(
        "storio.archiver.p5", level_from_name(nivel), "/x/modulo.py", 42, msg, None, None, "funcao"
    )
    record.created = QUANDO
    record.dev, record.code = dev, code
    for chave, valor in extra.items():
        setattr(record, chave, valor)
    return record


def legado(msg: str, dev: str = "", nivel: str = "INFO") -> str:
    """Reproduz a conta do IngestLogger.log do legado para a mesma hora."""
    conteudo = f"{msg} | [DEV: {dev.strip()}]" if dev and dev.strip() else msg
    return f"23-07-2026 - 14-30-05 -> [{nivel.upper()}] {conteudo}"


@pytest.mark.parametrize("nivel", LEVEL_NAMES)
def test_cada_nivel_sai_no_formato_do_legado(nivel):
    linha = IngestFormatter().format(registro(nivel, "Conectando ao P5", "host=10.0.0.1"))
    assert linha == f"23-07-2026 - 14-30-05 -> [{nivel}] Conectando ao P5 | [DEV: host=10.0.0.1]"
    achado = INGEST_LINE_RE.fullmatch(linha)
    assert achado and achado["level"] == nivel and achado["msg"] == "Conectando ao P5"
    assert achado["dev"] == "host=10.0.0.1" and achado["code"] is None


@pytest.mark.parametrize(
    ("msg", "dev"),
    [
        ("Arquivo config.ini lido com sucesso.", "path=C:\\dados\\config.ini, total_keys=15"),
        ("Sem detalhe", ""),
        ("Detalhe só com espaços", "   "),
        ("Detalhe com espaços nas pontas", "  x=1  "),
        ("", ""),
        ("Progresso 100% | parcial", "taxa=50% {a} [b] | c"),
    ],
)
def test_sem_codigo_a_linha_e_identica_a_do_legado(msg, dev):
    linha = IngestFormatter().format(registro("INFO", msg, dev))
    assert linha == legado(msg, dev)
    assert INGEST_LINE_RE.fullmatch(linha)


def test_bloco_dev_so_aparece_quando_ha_detalhe_ou_codigo():
    fmt = IngestFormatter()
    assert fmt.format(registro(msg="Só mensagem")) == "23-07-2026 - 14-30-05 -> [INFO] Só mensagem"
    so_codigo = fmt.format(registro(msg="Enviado", code="P5-SUBMIT-OK"))
    assert so_codigo.endswith("-> [INFO] Enviado | [DEV: code=P5-SUBMIT-OK]")
    completo = fmt.format(registro(msg="Enviado", dev="job=11267", code="P5-SUBMIT-OK"))
    assert completo.endswith("-> [INFO] Enviado | [DEV: code=P5-SUBMIT-OK | job=11267]")
    a, b = INGEST_LINE_RE.fullmatch(so_codigo), INGEST_LINE_RE.fullmatch(completo)
    assert a["code"] == "P5-SUBMIT-OK" and a["dev"] == "" and a["msg"] == "Enviado"
    assert b["code"] == "P5-SUBMIT-OK" and b["dev"] == "job=11267"
    simples = INGEST_LINE_RE.fullmatch(fmt.format(registro(msg="Só mensagem")))
    assert simples["msg"] == "Só mensagem" and simples["dev"] is None and simples["code"] is None


@pytest.mark.parametrize("texto", ["100% concluído", "%s %d %(nome)s", "{chave} {0} {}", "50%% e 100 %"])
def test_porcento_e_chaves_saem_intactos(texto):
    linha = IngestFormatter().format(registro(msg=texto, dev=texto))
    achado = INGEST_LINE_RE.fullmatch(linha)
    assert achado["msg"] == texto and achado["dev"] == texto
    dados = json.loads(JsonlFormatter().format(registro(msg=texto, dev=texto)))
    assert dados["msg"] == texto and dados["dev"] == texto


def test_quebra_de_linha_vira_sequencia_visivel_e_o_registro_fica_em_uma_linha():
    linha = IngestFormatter().format(registro(msg="um\ndois\r\ntrês", dev="a\rb\n10-10-2020 - x", code="A-B"))
    assert "\n" not in linha and "\r" not in linha
    achado = INGEST_LINE_RE.fullmatch(linha)
    assert achado["msg"] == "um\\ndois\\ntrês" and achado["dev"] == "a\\nb\\n10-10-2020 - x"


def test_nivel_fora_da_lista_usa_o_nome_oficial_mais_proximo():
    record = registro()
    record.levelno, record.levelname = 15, "Level 15"
    assert "-> [DEBUG] " in IngestFormatter().format(record)
    assert json.loads(JsonlFormatter().format(record))["level"] == "DEBUG"


def test_regex_recusa_linhas_fora_do_formato():
    for ruim in (
        "2026-07-23 14:30:05 [INFO] x",
        "23-07-2026 - 14-30-05 -> [VERBOSO] x",
        "23-07-2026 - 14-30-05 -> INFO x",
        CONTINUATION_PREFIX + "23-07-2026 - 14-30-05 -> [INFO] x",
        "",
    ):
        assert INGEST_LINE_RE.fullmatch(ruim) is None, ruim


def excecao_capturada():
    """Devolve o exc_info de uma exceção real, com traceback."""
    try:
        raise RuntimeError("falha\n23-07-2026 - 14-30-05 -> [INFO] linha forjada")
    except RuntimeError:
        return sys.exc_info()


def test_traceback_vira_linhas_extras_recuadas():
    record = registro("ERROR", "Deu erro", "detalhe", "APP-ERROR")
    record.exc_info = excecao_capturada()
    primeira, *extras = IngestFormatter().format(record).split("\n")
    assert primeira == IngestFormatter().format_line(record)
    assert INGEST_LINE_RE.fullmatch(primeira)["code"] == "APP-ERROR"
    assert extras[0] == CONTINUATION_PREFIX + "Traceback (most recent call last):"
    assert any("RuntimeError: falha" in linha for linha in extras)
    assert all(linha.startswith(CONTINUATION_PREFIX) for linha in extras)
    assert not any(INGEST_LINE_RE.fullmatch(linha) for linha in extras)


def test_jsonl_tem_os_campos_fixos_na_ordem():
    record = registro("SUCCESS", "Enviado", "job=1", "P5-SUBMIT-OK", seq=7)
    record.threadName = "fluxo"
    dados = json.loads(JsonlFormatter().format(record))
    assert list(dados)[:12] == [
        "ts",
        "seq",
        "level",
        "area",
        "logger",
        "module",
        "func",
        "line",
        "thread",
        "code",
        "msg",
        "dev",
    ]
    assert dados["seq"] == 7 and dados["level"] == "SUCCESS" and dados["area"] == "p5"
    assert dados["logger"] == "storio.archiver.p5" and dados["module"] == "modulo"
    assert dados["func"] == "funcao" and dados["line"] == 42 and dados["thread"] == "fluxo"
    assert dados["code"] == "P5-SUBMIT-OK" and dados["msg"] == "Enviado" and dados["dev"] == "job=1"


def test_jsonl_hora_iso_com_milissegundos_e_fuso():
    ts = json.loads(JsonlFormatter().format(registro()))["ts"]
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}[+-]\d{2}:\d{2}", ts)
    lido = datetime.fromisoformat(ts)
    assert lido.tzinfo is not None and abs(lido.timestamp() - QUANDO) < 0.001


def test_jsonl_junta_contexto_e_campos_sem_pisar_nos_fixos():
    record = registro(
        context={"run_id": "r1", "row": 5, "line": "ctx"},
        fields={"duration_ms": 12.5, "msg": "campo", "row": 9, "caminho": object},
    )
    texto = JsonlFormatter().format(record)
    dados = json.loads(texto)
    assert "\n" not in texto
    assert dados["run_id"] == "r1" and dados["row"] == 9 and dados["duration_ms"] == 12.5
    assert dados["line"] == 42 and dados["ctx_line"] == "ctx"
    assert dados["msg"] == "Mensagem" and dados["field_msg"] == "campo"
    assert dados["caminho"] == str(object)


def test_jsonl_guarda_o_traceback_e_o_texto_fica_em_uma_linha():
    record = registro("ERROR", "Deu erro\ncom quebra")
    record.exc_info = excecao_capturada()
    record.exc_type = "RuntimeError"
    texto = JsonlFormatter().format(record)
    dados = json.loads(texto)
    assert "\n" not in texto and dados["msg"] == "Deu erro\ncom quebra"
    assert dados["exc"].startswith("Traceback (most recent call last):")
    assert "RuntimeError: falha" in dados["exc"] and dados["exc_type"] == "RuntimeError"
    assert "exc" not in json.loads(JsonlFormatter().format(registro()))


def test_jsonl_mantem_acentos_legiveis():
    assert "gravação" in JsonlFormatter().format(registro(msg="gravação concluída"))


def test_area_deduzida_do_nome_do_logger():
    def com_nome(nome: str) -> logging.LogRecord:
        return logging.LogRecord(nome, 20, "x.py", 1, "m", None, None)

    assert record_area(com_nome("storio.archiver")) == "app"
    assert record_area(com_nome("storio.archiver.p5.transcript")) == "p5"
    assert record_area(com_nome("paramiko.transport")) == "paramiko"
    assert record_area(registro(area="web")) == "web"


def test_transcricao_tem_cabecalho_e_conteudo_cru_recuado():
    record = registro(
        "DEBUG",
        "Lote 3 enviado",
        "srvinfo hostname\nexit",
        "P5-BATCH",
        context={"run_id": "r1"},
        fields={"batch": 3, "transport": "ssh remoto", "vazio": ""},
    )
    cabecalho, *corpo = TranscriptFormatter().format(record).split("\n")
    assert re.match(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}[+-]\d{2}:\d{2} \[DEBUG\] Lote 3", cabecalho)
    assert cabecalho.endswith('| code=P5-BATCH run_id=r1 batch=3 transport="ssh remoto" vazio=""')
    assert corpo == [CONTINUATION_PREFIX + "srvinfo hostname", CONTINUATION_PREFIX + "exit"]
    assert TranscriptFormatter().format(registro(msg="só cabeçalho")).endswith("[INFO] só cabeçalho")

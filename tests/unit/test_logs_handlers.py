"""Testes dos destinos: rotação tolerante a falha, tela, terminal, filtro de segredos e fila."""

from __future__ import annotations

import logging
import os
import queue
import sys
from pathlib import Path, PurePosixPath

import pytest

from storio_archiver.core.clock import FakeClock
from storio_archiver.core.events import EventBus
from storio_archiver.logs import handlers as handlers_mod
from storio_archiver.logs.formatters import INGEST_LINE_RE, IngestFormatter
from storio_archiver.logs.handlers import (
    REDACTION_FAILED,
    ConsoleHandler,
    EventBusHandler,
    RedactingFilter,
    TolerantRotatingFileHandler,
)
from storio_archiver.logs.queueing import AsyncQueueHandler, NameFilter, SafeQueueListener

SEGREDO = "s3gredo-sintetico-123"


class FakeRedactor:
    """Troca o segredo sintético por "***"."""

    def redact(self, text: str) -> str:
        return text.replace(SEGREDO, "***")


class BrokenRedactor:
    """Mascarador que sempre falha."""

    def redact(self, text: str) -> str:
        raise RuntimeError("quebrou")


def registro(msg: str = "linha", nivel: int = logging.INFO, nome: str = "storio.archiver.p5", **extra):
    record = logging.LogRecord(nome, nivel, "/x/m.py", 1, msg, None, None, "f")
    record.dev, record.code = "", ""
    for chave, valor in extra.items():
        setattr(record, chave, valor)
    return record


def arquivo_handler(caminho: Path, max_bytes: int, backups: int, **kw) -> TolerantRotatingFileHandler:
    handler = TolerantRotatingFileHandler(caminho, max_bytes, backups, **kw)
    handler.setFormatter(logging.Formatter("%(message)s"))
    return handler


def todas_as_linhas(pasta: Path, nome: str) -> list[str]:
    linhas: list[str] = []
    for arquivo in pasta.glob(nome + "*"):
        linhas += arquivo.read_text(encoding="utf-8").splitlines()
    return linhas


def recusar(alvo: str):
    """Devolve um os.replace que falha (arquivo em uso) quando a origem termina com `alvo`."""
    original = os.replace

    def falso(origem, destino):
        if str(origem).endswith(alvo):
            raise PermissionError(13, "O arquivo está em uso por outro processo", str(origem))
        return original(origem, destino)

    return falso


def test_rotacao_normal_gira_por_tamanho_sem_perder_linha(tmp_path):
    caminho = tmp_path / "ingest.log"
    handler = arquivo_handler(caminho, 300, 50)
    emitidas = [f"linha {n:03d} " + "x" * 30 for n in range(60)]
    for texto in emitidas:
        handler.emit(registro(texto))
    handler.close()
    assert sorted(todas_as_linhas(tmp_path, "ingest.log")) == emitidas
    assert (tmp_path / "ingest.log.1").is_file() and caminho.stat().st_size < 300
    assert all(arq.stat().st_size <= 300 for arq in tmp_path.iterdir())
    assert handler.rotation_failures == 0 and handler.emit_errors == 0
    assert not (tmp_path / "ingest.log.rotating").exists()


def test_rotacao_respeita_a_retencao_e_guarda_as_mais_novas(tmp_path):
    handler = arquivo_handler(tmp_path / "a.log", 200, 2)
    emitidas = [f"linha {n:03d} " + "x" * 30 for n in range(40)]
    for texto in emitidas:
        handler.emit(registro(texto))
    handler.close()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a.log", "a.log.1", "a.log.2"]
    ordem = [tmp_path / "a.log.2", tmp_path / "a.log.1", tmp_path / "a.log"]
    guardadas = [linha for arq in ordem for linha in arq.read_text(encoding="utf-8").splitlines()]
    assert guardadas == emitidas[-len(guardadas) :]


def test_arquivo_vazio_nao_gira_mesmo_com_linha_maior_que_o_limite(tmp_path):
    handler = arquivo_handler(tmp_path / "a.log", 50, 3)
    handler.emit(registro("y" * 200))
    handler.close()
    assert [p.name for p in tmp_path.iterdir()] == ["a.log"]


def test_falha_na_rotacao_segue_no_mesmo_arquivo_e_avisa_uma_vez(tmp_path, monkeypatch):
    avisos: list[tuple[str, OSError]] = []
    caminho = tmp_path / "ingest.log"
    handler = arquivo_handler(caminho, 300, 5, retry_seconds=0, on_failure=lambda p, e: avisos.append((p, e)))
    monkeypatch.setattr(handlers_mod.os, "replace", recusar("ingest.log"))
    emitidas = [f"linha {n:03d} " + "x" * 30 for n in range(40)]
    for texto in emitidas:
        handler.emit(registro(texto))
    assert caminho.read_text(encoding="utf-8").splitlines() == emitidas
    assert [p.name for p in tmp_path.iterdir()] == ["ingest.log"]
    assert handler.rotation_failures > 5 and handler.emit_errors == 0
    assert len(avisos) == 1 and avisos[0][0] == str(caminho) and isinstance(avisos[0][1], PermissionError)

    monkeypatch.undo()
    depois = [f"depois {n:03d} " + "x" * 30 for n in range(20)]
    for texto in depois:
        handler.emit(registro(texto))
    handler.close()
    assert (tmp_path / "ingest.log.1").is_file()
    assert sorted(todas_as_linhas(tmp_path, "ingest.log")) == sorted(emitidas + depois)

    monkeypatch.setattr(handlers_mod.os, "replace", recusar("ingest.log"))
    for n in range(20):
        handler.emit(registro(f"nova falha {n} " + "x" * 30))
    handler.close()
    assert len(avisos) == 2


def test_depois_da_falha_espera_antes_de_tentar_de_novo(tmp_path, monkeypatch):
    tentativas: list[str] = []
    falha = recusar("a.log")

    def contar(origem, destino):
        tentativas.append(str(origem))
        return falha(origem, destino)

    handler = arquivo_handler(tmp_path / "a.log", 200, 3, retry_seconds=3600)
    monkeypatch.setattr(handlers_mod.os, "replace", contar)
    for n in range(50):
        handler.emit(registro(f"linha {n:03d} " + "x" * 30))
    handler.close()
    assert len(tentativas) == 1 and handler.rotation_failures == 1
    assert len((tmp_path / "a.log").read_text(encoding="utf-8").splitlines()) == 50


def test_falhas_repetidas_nao_descartam_copias_antigas(tmp_path, monkeypatch):
    caminho = tmp_path / "a.log"
    (tmp_path / "a.log.1").write_text("antiga 1\n", encoding="utf-8")
    (tmp_path / "a.log.2").write_text("antiga 2\n", encoding="utf-8")
    handler = arquivo_handler(caminho, 100, 2, retry_seconds=0)
    monkeypatch.setattr(handlers_mod.os, "replace", recusar("a.log"))
    for n in range(30):
        handler.emit(registro(f"linha {n:03d} " + "x" * 30))
    handler.close()
    assert (tmp_path / "a.log.1").read_text(encoding="utf-8") == "antiga 1\n"
    assert (tmp_path / "a.log.2").read_text(encoding="utf-8") == "antiga 2\n"
    assert len(caminho.read_text(encoding="utf-8").splitlines()) == 30


def test_falha_no_meio_da_rotacao_nao_perde_nem_duplica(tmp_path, monkeypatch):
    caminho = tmp_path / "a.log"
    handler = arquivo_handler(caminho, 200, 50, retry_seconds=0)
    primeiras = [f"antes {n:03d} " + "x" * 30 for n in range(12)]
    for texto in primeiras:
        handler.emit(registro(texto))
    assert (tmp_path / "a.log.1").is_file()
    monkeypatch.setattr(handlers_mod.os, "replace", recusar("a.log.1"))
    durante = [f"durante {n:03d} " + "x" * 30 for n in range(12)]
    for texto in durante:
        handler.emit(registro(texto))
    assert (tmp_path / "a.log.rotating").is_file() and handler.rotation_failures > 0
    assert sorted(todas_as_linhas(tmp_path, "a.log")) == sorted(primeiras + durante)
    monkeypatch.undo()
    depois = [f"depois {n:03d} " + "x" * 30 for n in range(12)]
    for texto in depois:
        handler.emit(registro(texto))
    handler.close()
    assert not (tmp_path / "a.log.rotating").exists() and handler.emit_errors == 0
    assert sorted(todas_as_linhas(tmp_path, "a.log")) == sorted(primeiras + durante + depois)


def test_aviso_que_falha_e_pasta_ausente_nao_derrubam(tmp_path, monkeypatch):
    def aviso_quebrado(caminho: str, erro: OSError) -> None:
        raise RuntimeError("aviso quebrou")

    handler = arquivo_handler(tmp_path / "a.log", 100, 2, retry_seconds=0, on_failure=aviso_quebrado)
    monkeypatch.setattr(handlers_mod.os, "replace", recusar("a.log"))
    for n in range(10):
        handler.emit(registro(f"linha {n} " + "x" * 30))
    handler.close()
    assert len((tmp_path / "a.log").read_text(encoding="utf-8").splitlines()) == 10
    sem_pasta = arquivo_handler(tmp_path / "nao-existe" / "b.log", 100, 2)
    sem_pasta.emit(registro("perdida"))
    assert sem_pasta.emit_errors == 1


def test_filtro_mascara_msg_dev_traceback_contexto_e_campos():
    try:
        raise RuntimeError(f"awsock://usuario:{SEGREDO}@host")
    except RuntimeError:
        exc_info = sys.exc_info()
    record = logging.LogRecord("paramiko", 40, "x.py", 1, "senha %s", (SEGREDO,), exc_info)
    record.dev = f"password={SEGREDO}"
    record.context = {"path": f"/x/{SEGREDO}", "row": 5}
    record.fields = {
        "url": PurePosixPath(f"/y/{SEGREDO}"),
        "lista": [SEGREDO, 1],
        "mapa": {"k": SEGREDO},
        "ok": True,
    }
    assert RedactingFilter(FakeRedactor()).filter(record) is True
    assert record.getMessage() == "senha ***" and record.args is None
    assert record.dev == "password=***"
    assert SEGREDO not in record.exc_text and "awsock://usuario:***@host" in record.exc_text
    assert record.context == {"path": "/x/***", "row": 5}
    assert record.fields == {"url": "/y/***", "lista": ["***", 1], "mapa": {"k": "***"}, "ok": True}


def test_filtro_omite_o_texto_quando_o_mascarador_falha():
    record = registro(f"senha {SEGREDO}", dev=SEGREDO)
    assert RedactingFilter(BrokenRedactor()).filter(record) is True
    assert record.getMessage() == REDACTION_FAILED and record.dev == REDACTION_FAILED


def test_filtro_tolera_mensagem_de_terceiro_com_argumento_errado():
    record = logging.LogRecord("urllib3", 30, "x.py", 1, "faltou %s %s", ("um",), None)
    RedactingFilter(FakeRedactor()).filter(record)
    assert record.getMessage().startswith("faltou %s %s") and "um" in record.getMessage()


def test_tela_publica_log_line_no_topico_log():
    bus = EventBus(FakeClock())
    handler = EventBusHandler(bus)
    handler.emit(registro("Job enviado", logging.WARNING, dev="job=1", code="P5-SUBMIT-OK"))
    (evento,), _, _ = bus.since(None, topics=["log"])
    assert evento.type == "LOG_LINE" and evento.topic == "log"
    assert set(evento.data) == {"line", "level", "code", "area", "msg"}
    assert evento.data["level"] == "WARNING" and evento.data["code"] == "P5-SUBMIT-OK"
    assert evento.data["area"] == "p5" and evento.data["msg"] == "Job enviado"
    achado = INGEST_LINE_RE.fullmatch(evento.data["line"])
    assert achado["msg"] == "Job enviado" and achado["dev"] == "job=1" and achado["code"] == "P5-SUBMIT-OK"
    assert bus.since(None, topics=["state"])[0] == []


def test_tela_leva_o_traceback_em_campo_separado_e_engole_erro_do_barramento():
    bus = EventBus(FakeClock())
    handler = EventBusHandler(bus)
    handler.emit(registro("Deu erro", logging.ERROR, exc_text="Traceback (most recent call last):\n  x"))
    evento = bus.since(None)[0][0]
    assert "\n" not in evento.data["line"] and evento.data["traceback"].startswith("Traceback")

    class BusQuebrado:
        def publish(self, *args, **kwargs):
            raise RuntimeError("fora do ar")

    quebrado = EventBusHandler(BusQuebrado())
    quebrado.emit(registro("x"))
    assert quebrado.emit_errors == 1


def test_terminal_escreve_no_stdout_e_tolera_falta_de_terminal(capsys, monkeypatch):
    handler = ConsoleHandler()
    handler.setFormatter(IngestFormatter())
    handler.emit(registro("Olá, gravação"))
    saida = capsys.readouterr()
    assert INGEST_LINE_RE.fullmatch(saida.out.rstrip("\n"))["msg"] == "Olá, gravação" and saida.err == ""
    monkeypatch.setattr(sys, "stdout", None)
    handler.emit(registro("sem terminal"))
    assert handler.emit_errors == 0


def test_filtro_por_nome_do_logger():
    so_app = NameFilter(include=("storio.archiver",), exclude=("storio.archiver.p5.transcript",))
    assert so_app.filter(registro(nome="storio.archiver")) and so_app.filter(
        registro(nome="storio.archiver.p5")
    )
    assert not so_app.filter(registro(nome="storio.archiver.p5.transcript"))
    assert not so_app.filter(registro(nome="storio.archiver.p5.transcript.x"))
    assert not so_app.filter(registro(nome="storio.archiverx")) and not so_app.filter(
        registro(nome="paramiko")
    )
    assert NameFilter().filter(registro(nome="qualquer"))


def test_entrada_da_fila_numera_copia_e_guarda_o_traceback():
    fila: queue.Queue = queue.Queue()
    entrada = AsyncQueueHandler(fila)
    try:
        raise ValueError("x")
    except ValueError:
        original = logging.LogRecord("gspread", 40, "x.py", 1, "erro %s", ("y",), sys.exc_info())
    entrada.handle(original)
    entrada.handle(registro("segundo"))
    primeiro, segundo = fila.get_nowait(), fila.get_nowait()
    assert (primeiro.seq, segundo.seq) == (1, 2) and primeiro is not original
    assert primeiro.msg == "erro y" and primeiro.args is None and primeiro.exc_info is None
    assert "ValueError: x" in primeiro.exc_text and primeiro.exc_type == "ValueError"
    assert primeiro.area == "gspread" and primeiro.context == {}
    assert original.exc_info is not None and original.args == ("y",)


def test_gravador_isola_destino_que_falha_e_respeita_o_nivel():
    class Explode(logging.Handler):
        def handle(self, record):
            raise RuntimeError("destino quebrado")

    class Guarda(logging.Handler):
        def __init__(self) -> None:
            super().__init__(level=logging.WARNING)
            self.vistos: list[str] = []

        def emit(self, record):
            self.vistos.append(record.getMessage())

    fila: queue.Queue = queue.Queue()
    guarda = Guarda()
    gravador = SafeQueueListener(fila, Explode(), guarda)
    entrada = AsyncQueueHandler(fila)
    gravador.start()
    entrada.handle(registro("info", logging.INFO))
    entrada.handle(registro("aviso", logging.WARNING))
    assert gravador.wait_idle(5) is True
    gravador.stop()
    assert guarda.vistos == ["aviso"] and gravador.emit_errors == 2


@pytest.mark.parametrize("backups", [0, -3])
def test_retencao_minima_de_uma_copia(tmp_path, backups):
    handler = arquivo_handler(tmp_path / "a.log", 100, backups)
    assert handler.backupCount == 1
    handler.close()

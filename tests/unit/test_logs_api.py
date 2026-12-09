"""Testes do AppLogger, do contexto por contextvars e do timed()."""

from __future__ import annotations

import logging
import threading

import pytest

from storio_archiver.logs import timing
from storio_archiver.logs.api import ROOT_LOGGER, AppLogger, get_logger
from storio_archiver.logs.context import current_context, log_context
from storio_archiver.logs.levels import SUCCESS, TRACE
from storio_archiver.logs.timing import timed

AREA = "teste_api"


class ListHandler(logging.Handler):
    """Guarda os registros recebidos, sem formatar."""

    def __init__(self) -> None:
        super().__init__(level=1)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


@pytest.fixture
def captura():
    logger = logging.getLogger(f"{ROOT_LOGGER}.{AREA}")
    handler = ListHandler()
    logger.addHandler(handler)
    logger.setLevel(1)
    logger.propagate = False
    yield get_logger(AREA), handler.records
    logger.removeHandler(handler)
    logger.setLevel(logging.NOTSET)
    logger.propagate = True


def test_get_logger_usa_a_arvore_do_app():
    log = get_logger("p5")
    assert isinstance(log, AppLogger)
    assert log.name == "storio.archiver.p5" and log.area == "p5"
    assert get_logger("").name == "storio.archiver"
    assert get_logger("p5.transcript").name == "storio.archiver.p5.transcript"


def test_cada_metodo_usa_o_seu_nivel(captura):
    log, registros = captura
    log.trace("a")
    log.debug("b")
    log.info("c")
    log.success("d")
    log.warning("e")
    log.error("f")
    log.critical("g")
    log.log("success", "h")
    log.log(logging.ERROR, "i")
    niveis = [r.levelno for r in registros]
    assert niveis == [TRACE, 10, 20, SUCCESS, 30, 40, 50, SUCCESS, 40]


def test_mensagem_com_porcento_e_chaves_sai_intacta(captura):
    log, registros = captura
    textos = ["100% concluído", "%s %d %(nome)s", "{chave} {0} {}", "50%% e 100 %", "%"]
    for texto in textos:
        log.info(texto, texto)
    assert [r.getMessage() for r in registros] == textos
    assert [r.dev for r in registros] == textos
    assert all(not r.args for r in registros)


def test_campos_codigo_e_detalhe_vao_no_registro(captura):
    log, registros = captura
    log.info("Job enviado", "id=11267", code="P5-SUBMIT-OK", job=11267, name="x", module="y", args=(1,))
    registro = registros[0]
    assert registro.code == "P5-SUBMIT-OK" and registro.dev == "id=11267"
    assert registro.area == AREA
    assert registro.fields == {"job": 11267, "name": "x", "module": "y", "args": (1,)}
    assert registro.name == f"{ROOT_LOGGER}.{AREA}" and registro.getMessage() == "Job enviado"


def test_origem_do_registro_e_quem_chamou(captura):
    log, registros = captura
    log.info("direto")
    log.log("debug", "pelo log")
    with timed(log, "etapa"):
        pass
    try:
        raise ValueError("x")
    except ValueError:
        log.exception("erro")
    assert {r.funcName for r in registros} == {"test_origem_do_registro_e_quem_chamou"}
    assert {r.module for r in registros} == {"test_logs_api"}


def test_exception_leva_o_traceback_e_fora_de_except_nao_inventa(captura):
    log, registros = captura
    try:
        raise RuntimeError("falha sintética")
    except RuntimeError:
        log.exception("Deu erro", "detalhe", code="APP-ERROR", item=3)
    log.exception("sem exceção ativa")
    com, sem = registros
    assert com.levelno == logging.ERROR and com.exc_info[0] is RuntimeError
    assert com.code == "APP-ERROR" and com.fields == {"item": 3}
    assert sem.levelno == logging.ERROR and sem.exc_info is None


def test_nivel_desligado_nao_cria_registro(captura):
    log, registros = captura
    logging.getLogger(log.name).setLevel(logging.WARNING)
    log.info("não passa")
    log.warning("passa")
    assert [r.getMessage() for r in registros] == ["passa"]
    assert log.is_enabled("error") and not log.is_enabled("debug") and not log.is_enabled(TRACE)


def test_contexto_aninha_restaura_e_none_retira():
    assert current_context() == {}
    with log_context(run_id="r1", cycle=1):
        with log_context(item=2, cycle=None, job_id="11267"):
            assert current_context() == {"run_id": "r1", "item": 2, "job_id": "11267"}
        assert current_context() == {"run_id": "r1", "cycle": 1}
    assert current_context() == {}


def test_contexto_e_restaurado_mesmo_com_excecao():
    with pytest.raises(KeyError):
        with log_context(run_id="r1"):
            raise KeyError("x")
    assert current_context() == {}


def test_current_context_devolve_copia():
    with log_context(run_id="r1"):
        copia = current_context()
        copia["run_id"] = "outro"
        assert current_context() == {"run_id": "r1"}


def test_contexto_nao_vaza_entre_threads():
    vistos: dict[str, dict] = {}
    barreira = threading.Barrier(2)

    def trabalho(nome: str) -> None:
        with log_context(run_id=nome):
            barreira.wait(timeout=5)
            vistos[nome] = current_context()

    threads = [threading.Thread(target=trabalho, args=(nome,)) for nome in ("a", "b")]
    with log_context(run_id="principal"):
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=5)
        assert current_context() == {"run_id": "principal"}
    assert vistos == {"a": {"run_id": "a"}, "b": {"run_id": "b"}}


def test_contexto_vai_no_registro(captura):
    log, registros = captura
    with log_context(run_id="r9", row=7):
        log.info("dentro")
    log.info("fora")
    assert registros[0].context == {"run_id": "r9", "row": 7} and registros[1].context == {}


def test_timed_registra_inicio_fim_e_duracao(captura, monkeypatch):
    log, registros = captura
    relogio = iter([10.0, 10.25])
    monkeypatch.setattr(timing, "perf_counter", lambda: next(relogio))
    with timed(log, "Consulta ao P5", code="P5-QUERY", level="info", batch=4) as valor:
        assert valor is None
    inicio, fim = registros
    assert inicio.getMessage() == "Consulta ao P5 (início)" and fim.getMessage() == "Consulta ao P5 (fim)"
    assert inicio.levelno == fim.levelno == logging.INFO
    assert inicio.code == fim.code == "P5-QUERY"
    assert inicio.fields == {"batch": 4, "phase": "start"}
    assert fim.fields == {"batch": 4, "phase": "end", "duration_ms": 250.0}


def test_timed_padrao_e_debug_e_falha_segue_adiante(captura):
    log, registros = captura
    with pytest.raises(ZeroDivisionError):
        with timed(log, "Etapa"):
            _ = 1 / 0
    inicio, fim = registros
    assert inicio.levelno == fim.levelno == logging.DEBUG
    assert fim.getMessage() == "Etapa (falhou)" and fim.dev.startswith("ZeroDivisionError")
    assert fim.fields["phase"] == "error" and fim.fields["error"] == "ZeroDivisionError"
    assert isinstance(fim.fields["duration_ms"], float) and fim.fields["duration_ms"] >= 0


def test_timed_recusa_nivel_desconhecido(captura):
    log, _ = captura
    with pytest.raises(ValueError):
        timed(log, "x", level="verboso")

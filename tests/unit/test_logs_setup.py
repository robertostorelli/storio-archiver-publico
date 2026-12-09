"""Testes da montagem do log: destinos, fila única, níveis ao vivo, segredos e encerramento."""

from __future__ import annotations

import json
import logging
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from storio_archiver.core.clock import FakeClock
from storio_archiver.core.events import EventBus
from storio_archiver.core.paths import AppPaths
from storio_archiver.logs import handlers as handlers_mod
from storio_archiver.logs.api import ROOT_LOGGER, TRANSCRIPT_LOGGER, get_logger
from storio_archiver.logs.context import log_context
from storio_archiver.logs.formatters import CONTINUATION_PREFIX, INGEST_LINE_RE
from storio_archiver.logs.levels import LEVEL_NAMES, TRACE
from storio_archiver.logs.queueing import AsyncQueueHandler
from storio_archiver.logs.setup import THIRD_PARTY, LoggingRuntime, setup_logging
from storio_archiver.logs.timing import timed

SEGREDO = "s3gredo-sintetico-123"


class FakeRedactor:
    """Troca o segredo sintético por "***"."""

    def redact(self, text: str) -> str:
        return text.replace(SEGREDO, "***")


def caminhos(pasta: Path) -> AppPaths:
    return AppPaths(
        data_dir=pasta,
        logs_dir=pasta / "logs",
        resource_dir=pasta / "web",
        config_file=pasta / "config.ini",
        ingest_log=pasta / "ingest.log",
        lock_file=pasta / ".storio-archiver.lock",
        portable=False,
    )


def ajustes(**trocas) -> SimpleNamespace:
    base = {
        "log_level_ingest": "DEBUG",
        "log_level_jsonl": "DEBUG",
        "log_level_transcript": "DEBUG",
        "log_max_mb": 10,
        "log_backups": 10,
    }
    return SimpleNamespace(**{**base, **trocas})


class Ambiente:
    """Um log montado em pasta temporária, com atalhos para ler cada destino."""

    def __init__(self, pasta: Path) -> None:
        self.paths = caminhos(pasta)
        self.bus = EventBus(FakeClock())
        self.runtime: LoggingRuntime | None = None

    def montar(self, console: bool = False, com_tela: bool = True, **trocas) -> LoggingRuntime:
        bus = self.bus if com_tela else None
        self.runtime = setup_logging(self.paths, ajustes(**trocas), bus, FakeRedactor(), console=console)
        return self.runtime

    def ingest(self) -> list[str]:
        assert self.runtime is not None and self.runtime.flush() is True
        arquivo = self.paths.ingest_log
        return arquivo.read_text(encoding="utf-8").splitlines() if arquivo.exists() else []

    def jsonl(self) -> list[dict]:
        assert self.runtime is not None and self.runtime.flush() is True
        arquivo = self.paths.logs_dir / "storio-archiver.jsonl"
        linhas = arquivo.read_text(encoding="utf-8").splitlines() if arquivo.exists() else []
        return [json.loads(linha) for linha in linhas]

    def transcricao(self) -> str:
        assert self.runtime is not None and self.runtime.flush() is True
        arquivo = self.paths.logs_dir / "p5-transcricao.log"
        return arquivo.read_text(encoding="utf-8") if arquivo.exists() else ""

    def tela(self) -> list[dict]:
        assert self.runtime is not None and self.runtime.flush() is True
        return [evento.data for evento in self.bus.since(None, topics=["log"], limit=100000)[0]]

    def sem_erros(self) -> bool:
        assert self.runtime is not None
        partes = [*self.runtime.handlers.values(), self.runtime.queue_handler, self.runtime.listener]
        return all(parte.emit_errors == 0 for parte in partes)


@pytest.fixture
def amb(tmp_path):
    ambiente = Ambiente(tmp_path)
    yield ambiente
    if ambiente.runtime is not None:
        ambiente.runtime.shutdown()
    assert not any(isinstance(h, AsyncQueueHandler) for h in logging.getLogger(ROOT_LOGGER).handlers)


def emitir_todos_os_niveis(area: str = "flow") -> None:
    log = get_logger(area)
    for nome in LEVEL_NAMES:
        log.log(nome, f"mensagem {nome.lower()}", f"detalhe {nome.lower()}", code="APP-START")


def test_cada_nivel_chega_ao_ingest_no_formato_do_legado(amb):
    amb.montar(log_level_ingest="TRACE")
    emitir_todos_os_niveis()
    linhas = amb.ingest()
    achados = [INGEST_LINE_RE.fullmatch(linha) for linha in linhas]
    assert all(achados) and [a["level"] for a in achados] == list(LEVEL_NAMES)
    assert [a["msg"] for a in achados] == [f"mensagem {n.lower()}" for n in LEVEL_NAMES]
    assert {a["code"] for a in achados} == {"APP-START"}
    assert amb.sem_erros()


def test_toda_linha_emitida_casa_com_a_regex(amb):
    amb.montar(log_level_ingest="TRACE")
    log = get_logger("p5")
    emitir_todos_os_niveis("p5")
    log.info("")
    log.info("sem detalhe")
    log.info("100% {x} %s | [DEV: falso]", "50% [a] | b\nc", code="P5-SUBMIT-OK", job=1)
    log.warning("quebra\nno meio", "  ")
    with timed(log, "Etapa", code="P5-QUERY"):
        pass
    try:
        raise RuntimeError("falha\n01-01-2026 - 10-00-00 -> [INFO] linha forjada")
    except RuntimeError:
        log.exception("Deu erro", "contexto do erro", code="APP-ERROR")
    amb.runtime.set_level("ingest", "debug")
    linhas = amb.ingest()
    registros = [linha for linha in linhas if not linha.startswith(CONTINUATION_PREFIX)]
    assert len(registros) == len(LEVEL_NAMES) + 8
    assert all(INGEST_LINE_RE.fullmatch(linha) for linha in registros)
    assert all(INGEST_LINE_RE.fullmatch(dados["line"]) for dados in amb.tela())
    assert amb.sem_erros()


def test_porcento_e_chaves_chegam_intactos_a_todos_os_destinos(amb):
    amb.montar()
    texto = "100% de %s com {chave} e %(nome)s %d {0}"
    get_logger("flow").info(texto, texto)
    assert INGEST_LINE_RE.fullmatch(amb.ingest()[0])["msg"] == texto
    assert amb.jsonl()[0]["msg"] == texto and amb.jsonl()[0]["dev"] == texto
    assert amb.tela()[0]["msg"] == texto and amb.sem_erros()


def test_ordem_preservada_entre_threads(amb):
    amb.montar()
    largada = threading.Barrier(8)

    def trabalho(nome: str) -> None:
        log = get_logger("flow")
        largada.wait(timeout=10)
        for n in range(200):
            log.info(f"{nome}-{n}", thread_nome=nome, n=n)

    threads = [threading.Thread(target=trabalho, args=(f"t{i}",), name=f"t{i}") for i in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    dados = amb.jsonl()
    assert [d["seq"] for d in dados] == list(range(1, 1601))
    por_thread: dict[str, list[int]] = {}
    for d in dados:
        por_thread.setdefault(d["thread_nome"], []).append(d["n"])
        assert d["thread"] == d["thread_nome"]
    assert len(por_thread) == 8 and all(ns == list(range(200)) for ns in por_thread.values())
    mensagens = [INGEST_LINE_RE.fullmatch(linha)["msg"] for linha in amb.ingest()]
    assert mensagens == [d["msg"] for d in dados]
    assert [t["msg"] for t in amb.tela()] == mensagens


def test_segredo_mascarado_em_todos_os_destinos(amb, capsys):
    amb.montar(console=True)
    log = get_logger("ssh")
    with log_context(path=f"/vol/{SEGREDO}"):
        log.info(f"senha {SEGREDO}", f"awsock://u:{SEGREDO}@host", code="APP-START", url=f"x/{SEGREDO}")
        try:
            raise RuntimeError(f"falhou com {SEGREDO}")
        except RuntimeError:
            log.exception("Erro na conexão")
    get_logger("p5.transcript").debug(f"Lote com {SEGREDO}", f"login {SEGREDO}\nexit", senha=SEGREDO)
    logging.getLogger("paramiko.transport").warning("auth %s", SEGREDO)
    ingest = "\n".join(amb.ingest())
    jsonl = json.dumps(amb.jsonl(), ensure_ascii=False)
    tela = json.dumps(amb.tela(), ensure_ascii=False)
    terminal = capsys.readouterr().out
    destinos = {
        "ingest": ingest,
        "jsonl": jsonl,
        "transcricao": amb.transcricao(),
        "tela": tela,
        "terminal": terminal,
    }
    for nome, texto in destinos.items():
        assert SEGREDO not in texto, nome
        assert "***" in texto, nome
    assert "awsock://u:***@host" in ingest and "falhou com ***" in ingest
    assert "auth ***" in jsonl and "/vol/***" in jsonl and "x/***" in jsonl


def test_set_level_vale_na_hora(amb):
    runtime = amb.montar()
    log = get_logger("flow")
    assert runtime.levels() == {"ingest": "DEBUG", "jsonl": "DEBUG", "transcript": "DEBUG", "screen": "DEBUG"}
    log.trace("trace antes")
    log.debug("debug antes")
    runtime.set_level("ingest", "trace")
    log.trace("trace depois")
    runtime.set_level("ingest", "WARNING")
    log.info("info escondida")
    log.warning("aviso visível")
    mensagens = [INGEST_LINE_RE.fullmatch(linha)["msg"] for linha in amb.ingest()]
    assert mensagens == [
        "debug antes",
        "Nível de log do destino ingest alterado de DEBUG para TRACE.",
        "trace depois",
        "aviso visível",
    ]
    assert runtime.levels()["ingest"] == "WARNING"
    no_jsonl = [d["msg"] for d in amb.jsonl()]
    assert "info escondida" in no_jsonl and "trace antes" not in no_jsonl
    mudancas = [d for d in amb.jsonl() if d["code"] == "LOG-LEVEL-CHANGED"]
    assert [(d["destination"], d["before"], d["after"]) for d in mudancas] == [
        ("ingest", "DEBUG", "TRACE"),
        ("ingest", "TRACE", "WARNING"),
    ]


def test_set_level_de_tela_terminal_e_destino_invalido(amb, capsys):
    runtime = amb.montar(console=True)
    assert runtime.levels()["console"] == "INFO" and runtime.levels()["screen"] == "DEBUG"
    log = get_logger("flow")
    log.debug("debug um")
    runtime.set_level("screen", "error")
    runtime.set_level("console", "debug")
    log.debug("debug dois")
    assert [t["msg"] for t in amb.tela()] == ["debug um"]
    saida = capsys.readouterr().out
    assert "debug dois" in saida and "debug um" not in saida
    with pytest.raises(ValueError, match="Destino de log"):
        runtime.set_level("impressora", "debug")
    with pytest.raises(ValueError, match="Nível de log desconhecido"):
        runtime.set_level("ingest", "verboso")


def test_destino_desligado_nao_aceita_nivel(amb):
    runtime = amb.montar(com_tela=False)
    assert set(runtime.levels()) == {"ingest", "jsonl", "transcript"}
    with pytest.raises(ValueError):
        runtime.set_level("console", "debug")
    with pytest.raises(ValueError):
        runtime.set_level("screen", "debug")


def test_setup_duas_vezes_nao_duplica(amb):
    primeiro = amb.montar()
    get_logger("flow").info("antes do segundo setup")
    segundo = amb.montar()
    get_logger("flow").info("depois do segundo setup")
    get_logger("p5.transcript").debug("lote")
    assert primeiro.closed and not segundo.closed and primeiro is not segundo
    for nome in (ROOT_LOGGER, TRANSCRIPT_LOGGER, *THIRD_PARTY):
        filas = [h for h in logging.getLogger(nome).handlers if isinstance(h, AsyncQueueHandler)]
        assert filas == [segundo.queue_handler], nome
    nulos = [h for h in logging.getLogger(ROOT_LOGGER).handlers if isinstance(h, logging.NullHandler)]
    assert len(nulos) == 1
    mensagens = [INGEST_LINE_RE.fullmatch(linha)["msg"] for linha in amb.ingest()]
    assert mensagens == ["antes do segundo setup", "depois do segundo setup"]
    assert [d["msg"] for d in amb.jsonl()] == mensagens
    assert amb.transcricao().count("lote") == 1 and len(amb.tela()) == 2


def test_shutdown_grava_tudo_o_que_estava_na_fila(amb):
    runtime = amb.montar()
    log = get_logger("flow")
    for n in range(3000):
        log.info(f"linha {n}", "detalhe")
    runtime.shutdown()
    linhas = amb.paths.ingest_log.read_text(encoding="utf-8").splitlines()
    assert len(linhas) == 3000 and linhas[-1].endswith("linha 2999 | [DEV: detalhe]")
    jsonl = (amb.paths.logs_dir / "storio-archiver.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(jsonl) == 3000 and json.loads(jsonl[-1])["seq"] == 3000
    assert runtime.closed and runtime.listener._thread is None
    runtime.shutdown()
    log.warning("depois do encerramento não vai a lugar nenhum")
    assert len(amb.paths.ingest_log.read_text(encoding="utf-8").splitlines()) == 3000


def test_shutdown_devolve_os_loggers_ao_estado_anterior(amb):
    logging.getLogger("paramiko").setLevel(logging.ERROR)
    try:
        runtime = amb.montar()
        raiz, transcricao = logging.getLogger(ROOT_LOGGER), logging.getLogger(TRANSCRIPT_LOGGER)
        assert raiz.propagate is False and transcricao.propagate is False
        assert raiz.level == logging.DEBUG and logging.getLogger("paramiko").level == logging.WARNING
        runtime.shutdown()
        assert raiz.propagate is True and transcricao.propagate is True
        assert raiz.level == logging.NOTSET and logging.getLogger("paramiko").level == logging.ERROR
    finally:
        logging.getLogger("paramiko").setLevel(logging.NOTSET)


def test_transcricao_nao_vaza_para_os_outros_destinos(amb, capsys):
    amb.montar(console=True)
    get_logger("p5.transcript").info("Lote 7 enviado", "srvinfo hostname\nexit", batch=7)
    get_logger("p5").info("Comando enviado ao P5")
    assert "Lote 7 enviado" in amb.transcricao() and "    srvinfo hostname\n    exit\n" in amb.transcricao()
    assert "Comando enviado ao P5" not in amb.transcricao()
    assert [INGEST_LINE_RE.fullmatch(linha)["msg"] for linha in amb.ingest()] == ["Comando enviado ao P5"]
    assert [d["msg"] for d in amb.jsonl()] == ["Comando enviado ao P5"]
    assert [t["msg"] for t in amb.tela()] == ["Comando enviado ao P5"]
    assert "Lote 7" not in capsys.readouterr().out
    assert logging.getLogger(TRANSCRIPT_LOGGER).propagate is False


def test_nivel_da_transcricao_e_independente(amb):
    runtime = amb.montar(log_level_ingest="ERROR", log_level_jsonl="ERROR", log_level_transcript="TRACE")
    get_logger("p5.transcript").trace("resumo do monitor")
    assert "resumo do monitor" in amb.transcricao()
    runtime.set_level("transcript", "info")
    get_logger("p5.transcript").debug("não entra")
    assert "não entra" not in amb.transcricao()


def test_tela_recebe_log_line(amb):
    amb.montar()
    get_logger("web").success("Entrada aceita", "ip=127.0.0.1", code="WEB-LOGIN-OK")
    assert amb.runtime.flush() is True
    (evento,), _, _ = amb.bus.since(None)
    assert evento.topic == "log" and evento.type == "LOG_LINE"
    assert evento.data["level"] == "SUCCESS" and evento.data["code"] == "WEB-LOGIN-OK"
    assert evento.data["area"] == "web" and evento.data["msg"] == "Entrada aceita"
    assert evento.data["line"] == amb.ingest()[0]


def test_contexto_aparece_no_jsonl(amb):
    amb.montar()
    log = get_logger("flow")
    contexto = {
        "run_id": "r-01",
        "cycle": 2,
        "item": 3,
        "row": 14,
        "path": "/vol/projeto",
        "job_id": "11267",
        "ssh_state": "CONNECTED",
        "job_state": "RUNNING",
    }
    with log_context(**contexto):
        log.info("dentro", extra_campo=1)
        logging.getLogger("gspread").warning("terceiro dentro")
    log.info("fora")
    dentro, terceiro, fora = amb.jsonl()
    assert {chave: dentro[chave] for chave in contexto} == contexto and dentro["extra_campo"] == 1
    assert terceiro["run_id"] == "r-01" and terceiro["area"] == "gspread"
    assert not any(chave in fora for chave in contexto)
    assert "r-01" not in amb.ingest()[0]


def test_timed_registra_inicio_fim_e_duracao_no_jsonl(amb):
    amb.montar()
    with timed(get_logger("p5"), "Consulta de espaço em fita", code="P5-QUERY", pool="A"):
        pass
    inicio, fim = amb.jsonl()
    assert (inicio["phase"], fim["phase"]) == ("start", "end") and inicio["pool"] == fim["pool"] == "A"
    assert "duration_ms" not in inicio and isinstance(fim["duration_ms"], float) and fim["duration_ms"] >= 0
    assert inicio["func"] == fim["func"] == "test_timed_registra_inicio_fim_e_duracao_no_jsonl"
    assert [INGEST_LINE_RE.fullmatch(linha)["level"] for linha in amb.ingest()] == ["DEBUG", "DEBUG"]


def test_exception_inclui_traceback_no_jsonl_e_no_ingest(amb):
    amb.montar()
    try:
        raise KeyError("coluna ausente")
    except KeyError:
        get_logger("sheets").exception("Falha ao ler a planilha", "aba=Teste", code="APP-ERROR", row=3)
    (dados,) = amb.jsonl()
    assert dados["level"] == "ERROR" and dados["exc_type"] == "KeyError" and dados["row"] == 3
    assert dados["exc"].startswith("Traceback (most recent call last):") and "coluna ausente" in dados["exc"]
    assert "test_logs_setup.py" in dados["exc"]
    primeira, *extras = amb.ingest()
    achado = INGEST_LINE_RE.fullmatch(primeira)
    assert achado["level"] == "ERROR" and achado["code"] == "APP-ERROR" and achado["dev"] == "aba=Teste"
    assert extras[0] == CONTINUATION_PREFIX + "Traceback (most recent call last):"
    assert "KeyError: 'coluna ausente'" in extras[-1]
    assert all(linha.startswith(CONTINUATION_PREFIX) for linha in extras)
    (tela,) = amb.tela()
    assert tela["line"] == primeira and "KeyError" in tela["traceback"]


def test_terceiros_vao_so_para_o_jsonl_em_warning_ou_mais(amb, capsys):
    runtime = amb.montar(console=True)
    for nome in THIRD_PARTY:
        logging.getLogger(f"{nome}.sub").info("info de terceiro")
        logging.getLogger(f"{nome}.sub").warning("aviso de %s", nome)
    logging.getLogger("outra_biblioteca").error("não capturado")
    dados = amb.jsonl()
    assert [d["msg"] for d in dados] == [f"aviso de {nome}" for nome in THIRD_PARTY]
    assert [d["area"] for d in dados] == list(THIRD_PARTY) and dados[0]["logger"] == "paramiko.sub"
    assert amb.ingest() == [] and amb.tela() == [] and capsys.readouterr().out == ""
    runtime.set_level("jsonl", "trace")
    assert logging.getLogger("paramiko").level == logging.DEBUG
    logging.getLogger("paramiko.transport").debug("debug de terceiro")
    assert "debug de terceiro" in [d["msg"] for d in amb.jsonl()]
    runtime.set_level("jsonl", "debug")
    assert logging.getLogger("paramiko").level == logging.WARNING
    assert logging.getLogger(ROOT_LOGGER).level == logging.DEBUG
    assert runtime.flush() is True


def test_logger_do_app_acompanha_o_destino_mais_detalhado(amb):
    runtime = amb.montar(log_level_ingest="WARNING", log_level_jsonl="ERROR", com_tela=False)
    assert logging.getLogger(ROOT_LOGGER).level == logging.WARNING
    assert not get_logger("flow").is_enabled("info")
    runtime.set_level("jsonl", "trace")
    assert logging.getLogger(ROOT_LOGGER).level == TRACE and get_logger("flow").is_enabled("trace")


def test_nivel_invalido_na_configuracao_vira_debug_com_aviso(amb):
    runtime = amb.montar(log_level_ingest="verboso", log_max_mb="dez", log_backups=None)
    assert runtime.levels()["ingest"] == "DEBUG"
    (aviso,) = [d for d in amb.jsonl() if d["code"] == "LOG-SETUP-WARN"]
    assert aviso["level"] == "WARNING" and "verboso" in aviso["dev"]
    assert runtime.handlers["ingest"].maxBytes == 10 * 1024 * 1024
    assert runtime.handlers["ingest"].backupCount == 10


def test_rotacao_e_retencao_vem_da_configuracao(amb):
    runtime = amb.montar(log_max_mb=3, log_backups=4)
    for nome in ("ingest", "jsonl", "transcript"):
        assert runtime.handlers[nome].maxBytes == 3 * 1024 * 1024 and runtime.handlers[nome].backupCount == 4
    minimo = amb.montar(log_max_mb=0, log_backups=0)
    assert minimo.handlers["ingest"].maxBytes == 1024 * 1024 and minimo.handlers["ingest"].backupCount == 1


def test_falha_de_rotacao_avisa_uma_vez_e_nao_perde_linha(amb, monkeypatch):
    runtime = amb.montar()
    ingest = runtime.handlers["ingest"]
    ingest.maxBytes, ingest.retry_seconds = 400, 0
    original = handlers_mod.os.replace

    def em_uso(origem, destino):
        if str(origem).endswith("ingest.log"):
            raise PermissionError(13, "O arquivo está em uso por outro processo", str(origem))
        return original(origem, destino)

    monkeypatch.setattr(handlers_mod.os, "replace", em_uso)
    log = get_logger("flow")
    for n in range(100):
        log.info(f"linha {n:03d}")
    linhas = amb.ingest()
    mensagens = [INGEST_LINE_RE.fullmatch(linha)["msg"] for linha in linhas]
    assert [m for m in mensagens if m.startswith("linha ")] == [f"linha {n:03d}" for n in range(100)]
    avisos = [d for d in amb.jsonl() if d["code"] == "LOG-ROTATE-FAIL"]
    assert len(avisos) == 1 and avisos[0]["level"] == "WARNING" and "PermissionError" in avisos[0]["dev"]
    assert sum("LOG-ROTATE-FAIL" in linha for linha in linhas) == 1
    assert ingest.rotation_failures > 1 and ingest.emit_errors == 0
    assert sorted(p.name for p in amb.paths.data_dir.iterdir()) == ["ingest.log", "logs"]


def test_emissor_nao_espera_o_disco(amb):
    runtime = amb.montar()
    liberar = threading.Event()
    ingest = runtime.handlers["ingest"]
    emit_original = ingest.emit
    ingest.emit = lambda record: (liberar.wait(10), emit_original(record))[1]
    log = get_logger("flow")
    for n in range(50):
        log.info(f"linha {n}")
    assert runtime.flush(timeout=0.05) is False
    liberar.set()
    assert len(amb.ingest()) == 50


def test_setup_cria_as_pastas_e_abre_arquivos_so_ao_gravar(tmp_path):
    pasta = tmp_path / "dados novos"
    ambiente = Ambiente(pasta)
    runtime = ambiente.montar()
    try:
        assert ambiente.paths.logs_dir.is_dir() and not ambiente.paths.ingest_log.exists()
        get_logger("app").info("O app foi aberto.", code="APP-START")
        assert len(ambiente.ingest()) == 1
    finally:
        runtime.shutdown()

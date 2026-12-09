"""Testes da revisão adversarial do log: paridade com o legado, vazamentos, falhas de disco e encerramento."""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import sys
import textwrap
import threading
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from storio_archiver.core.clock import FakeClock
from storio_archiver.core.events import EventBus
from storio_archiver.core.paths import AppPaths
from storio_archiver.logs import api as api_mod
from storio_archiver.logs import codes
from storio_archiver.logs import setup as setup_mod
from storio_archiver.logs.api import ROOT_LOGGER, get_logger
from storio_archiver.logs.context import log_context
from storio_archiver.logs.formatters import INGEST_LINE_RE, IngestFormatter, JsonlFormatter
from storio_archiver.logs.handlers import REDACTION_FAILED, RedactingFilter, TolerantRotatingFileHandler
from storio_archiver.logs.queueing import AsyncQueueHandler
from storio_archiver.logs.setup import LoggingRuntime, setup_logging
from storio_archiver.logs.timing import timed

SEGREDO = "s3gredo-sintetico-123"
SRC = Path(__file__).resolve().parents[2] / "src"


class FakeRedactor:
    """Troca o segredo sintético por "***"."""

    def redact(self, text: str) -> str:
        return text.replace(SEGREDO, "***")


class SemTexto:
    """Objeto cujo __str__ sempre falha."""

    def __str__(self) -> str:
        raise RuntimeError("str quebrou")


class Caro:
    """Objeto que conta quantas vezes foi convertido em texto."""

    conversoes = 0

    def __str__(self) -> str:
        Caro.conversoes += 1
        return "caro"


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

    def montar(self, redactor=None, settings=None) -> LoggingRuntime:
        self.runtime = setup_logging(
            self.paths, settings or ajustes(), self.bus, redactor or FakeRedactor(), console=False
        )
        return self.runtime

    def texto(self, arquivo: Path) -> str:
        assert self.runtime is not None and self.runtime.flush() is True
        return arquivo.read_text(encoding="utf-8") if arquivo.is_file() else ""

    def ingest(self) -> list[str]:
        return self.texto(self.paths.ingest_log).split("\n")[:-1]

    def jsonl(self) -> list[dict]:
        bruto = self.texto(self.paths.logs_dir / "storio-archiver.jsonl")
        return [json.loads(linha, parse_constant=recusar_constante) for linha in bruto.split("\n")[:-1]]

    def tela(self) -> list[dict]:
        assert self.runtime is not None and self.runtime.flush() is True
        return [evento.data for evento in self.bus.since(None, topics=["log"], limit=100000)[0]]


def recusar_constante(nome: str) -> None:
    """Faz o json.loads falhar com NaN/Infinity, que o JSON estrito não aceita."""
    raise ValueError(f"constante fora do JSON estrito: {nome}")


def monitores() -> list[threading.Thread]:
    """Lista as threads de gravador (QueueListener) vivas."""
    return [t for t in threading.enumerate() if "_monitor" in t.name]


@pytest.fixture
def amb(tmp_path):
    ambiente = Ambiente(tmp_path)
    yield ambiente
    if ambiente.runtime is not None:
        ambiente.runtime.shutdown()
    assert not any(isinstance(h, AsyncQueueHandler) for h in logging.getLogger(ROOT_LOGGER).handlers)


# --- paridade com o legado -------------------------------------------------------------------------


def linha_do_legado(agora: datetime, simple_msg: str, complex_msg: str = "", level: str = "INFO") -> str:
    """Refaz, a partir da leitura de legado/Bufalos/src/logger.py:51-61, a conta de IngestLogger.log."""
    date_str = agora.strftime("%d-%m-%Y")
    time_str = agora.strftime("%H-%M-%S")
    level_upper = level.upper()
    if complex_msg and complex_msg.strip():
        content = f"{simple_msg} | [DEV: {complex_msg.strip()}]"
    else:
        content = simple_msg
    return f"{date_str} - {time_str} -> [{level_upper}] {content}"


CORPUS_LEGADO = [
    (
        "info",
        "Arquivo config.ini lido com sucesso.",
        "path=F:\\DADOS\\config.ini, sections=['P5'], total_keys=15",
    ),
    (
        "info",
        "INICIANDO FLUXO DE GRAVAÇÃO (Modo CLI: SIMULAÇÃO/DRYRUN)",
        "args=Namespace(cli=True, live=False)",
    ),
    ("warning", "[AGENDADOR 24/7] Fora da janela de gravação", ""),
    ("success", "Job concluído", "  job=11267  "),
    ("debug", "", ""),
    ("error", "  espaços nas pontas  ", " \t "),
    ("info", "100% | [DEV: falso] {x} %s %(a)s", "50%% | ]] [DEV: y] {0}"),
    ("debug", "Acentuação: ção ã é ✓ 日本", "caminho=/Volumes/São João/ação"),
    ("info", "tab\taqui", "a\tb"),
    ("error", "Falha no P5", "awsock://localhost:9001 retorno='' | code=nao-e-codigo"),
]


@pytest.mark.parametrize(("metodo", "msg", "dev"), CORPUS_LEGADO)
def test_ingest_gravado_e_identico_ao_do_legado_quando_nao_ha_codigo(amb, metodo, msg, dev):
    amb.montar()
    getattr(get_logger("flow"), metodo)(msg, dev)
    (linha,) = amb.ingest()
    (dados,) = amb.jsonl()
    agora = datetime.fromisoformat(dados["ts"])  # a hora vem de outro formatador: a conta não é circular
    assert linha == linha_do_legado(agora, msg, dev, level=metodo)
    assert INGEST_LINE_RE.fullmatch(linha)
    assert amb.tela()[0]["line"] == linha


def test_sem_detalhe_o_legado_e_o_novo_aceitam_os_mesmos_vazios(amb):
    amb.montar()
    log = get_logger("flow")
    for vazio in ("", " ", "\n", "\t \r\n"):
        log.info("igual", vazio)
    agora = [datetime.fromisoformat(d["ts"]) for d in amb.jsonl()]
    assert amb.ingest() == [linha_do_legado(quando, "igual", "", "INFO") for quando in agora]


def test_unica_diferenca_declarada_do_legado_e_a_quebra_de_linha_visivel(amb):
    amb.montar()
    get_logger("p5").error("Saída do nsdchat", "linha um\nlinha dois\r\nlinha três")
    (linha,) = amb.ingest()
    (dados,) = amb.jsonl()
    legado = linha_do_legado(datetime.fromisoformat(dados["ts"]), dados["msg"], dados["dev"], "ERROR")
    assert "\n" in legado and linha == legado.replace("\r\n", "\\n").replace("\n", "\\n")
    assert dados["dev"] == "linha um\nlinha dois\r\nlinha três"  # o JSONL guarda o texto como veio


def test_ingest_com_o_mascarador_e_a_configuracao_de_verdade(amb):
    redaction = pytest.importorskip("storio_archiver.config.redaction")
    model = pytest.importorskip("storio_archiver.config.model")
    amb.montar(redactor=redaction.Redactor([SEGREDO]), settings=model.Settings())
    log = get_logger("ssh")
    log.info("Arquivo config.ini lido com sucesso.", "total_keys=15 | 100%")
    log.warning(f"senha {SEGREDO}", f"awsock://usuario:{SEGREDO}@host:9001")
    primeira, segunda = amb.ingest()
    um, dois = amb.jsonl()
    assert primeira == linha_do_legado(datetime.fromisoformat(um["ts"]), um["msg"], um["dev"], "info")
    assert SEGREDO not in segunda and "awsock://usuario:***@host:9001" in segunda
    assert SEGREDO not in json.dumps(dois) and SEGREDO not in json.dumps(amb.tela())


# --- import limpo ----------------------------------------------------------------------------------


def test_importar_logs_nao_registra_niveis_nem_cria_arquivos_nem_threads(tmp_path):
    codigo = textwrap.dedent(
        """
        import logging, os, threading
        import storio_archiver.logs
        from storio_archiver.logs import api, codes, context, formatters, handlers
        from storio_archiver.logs import levels, queueing, setup, timing
        assert logging.getLevelName(5) == "Level 5" and logging.getLevelName(25) == "Level 25"
        assert logging.root.handlers == []
        assert [n for n in logging.root.manager.loggerDict if n.startswith("storio")] == []
        assert threading.active_count() == 1
        assert os.listdir(".") == [], os.listdir(".")
        print("limpo")
        """
    )
    ambiente = {**os.environ, "PYTHONPATH": str(SRC), "STORIO_ARCHIVER_HOME": str(tmp_path / "casa")}
    pasta = tmp_path / "cwd"
    pasta.mkdir()
    feito = subprocess.run(
        [sys.executable, "-c", codigo], cwd=pasta, env=ambiente, capture_output=True, text=True, timeout=60
    )
    assert feito.returncode == 0 and feito.stdout.strip() == "limpo", feito.stderr
    assert feito.stderr == "" and not (tmp_path / "casa").exists()


# --- segredos --------------------------------------------------------------------------------------


def test_contexto_de_registro_de_terceiro_tambem_e_mascarado(amb):
    amb.montar()
    with log_context(path=f"/vol/{SEGREDO}", job_id=7):
        logging.getLogger("paramiko.transport").warning("aviso de terceiro")
        logging.getLogger(f"{ROOT_LOGGER}.web").warning("direto pelo logging, sem AppLogger")
    terceiro, direto = amb.jsonl()
    assert terceiro["path"] == direto["path"] == "/vol/***" and terceiro["job_id"] == 7
    assert SEGREDO not in amb.texto(amb.paths.logs_dir / "storio-archiver.jsonl")


def test_filtro_anexa_e_mascara_o_contexto_de_quem_veio_sem_ele():
    record = logging.LogRecord("gspread", logging.WARNING, "x.py", 1, "aviso", None, None)
    with log_context(path=f"/vol/{SEGREDO}"):
        assert RedactingFilter(FakeRedactor()).filter(record) is True
    assert record.context == {"path": "/vol/***"}


def test_filtro_mascara_chave_de_mapa_aninhado_e_stack_info():
    record = logging.LogRecord("storio.archiver.p5", logging.INFO, "x.py", 1, "m", None, None)
    record.fields = {"mapa": {f"/x/{SEGREDO}": [SEGREDO]}}
    record.stack_info = f"Stack (most recent call last):\n  senha={SEGREDO}"
    RedactingFilter(FakeRedactor()).filter(record)
    assert record.fields == {"mapa": {"/x/***": ["***"]}} and SEGREDO not in record.stack_info


def test_campo_estranho_nunca_levanta_para_quem_registra(amb):
    amb.montar()
    ciclo: list = []
    ciclo.append(ciclo)
    fundo: list = []
    for _ in range(5000):
        fundo = [fundo]
    log = get_logger("flow")
    log.info("com ciclo", lista=ciclo, fundo=fundo, ruim=SemTexto(), mapa={SemTexto: 1})
    log.error(SemTexto(), SemTexto(), code="APP-ERROR")
    um, dois = amb.jsonl()
    assert um["msg"] == "com ciclo" and um["ruim"] == REDACTION_FAILED and um["fundo"]
    assert "SemTexto" in dois["msg"] and "SemTexto" in dois["dev"] and dois["code"] == "APP-ERROR"
    assert all(INGEST_LINE_RE.fullmatch(linha) for linha in amb.ingest()) and len(amb.ingest()) == 2
    assert amb.runtime.queue_handler.emit_errors == 0 and amb.runtime.listener.emit_errors == 0


def test_filtro_que_falha_por_inteiro_omite_o_registro_em_vez_de_levantar(monkeypatch):
    record = logging.LogRecord("storio.archiver.p5", logging.ERROR, "x.py", 1, f"senha {SEGREDO}", None, None)
    record.dev, record.exc_text, record.fields = SEGREDO, f"Traceback {SEGREDO}", {"k": SEGREDO}
    filtro = RedactingFilter(FakeRedactor())
    monkeypatch.setattr(filtro, "_value", lambda value, depth=0: 1 / 0)
    assert filtro.filter(record) is True
    assert record.getMessage() == REDACTION_FAILED and record.dev == REDACTION_FAILED
    assert record.exc_text == REDACTION_FAILED and record.fields == {} and record.context == {}


# --- uma linha por registro, JSON estrito ----------------------------------------------------------

QUEBRAS_RARAS = "a\x0bb\x0cc\x1cd\x1de\x1ef\x85g\u2028h\u2029i"


def test_quebras_raras_nao_partem_o_registro_em_nenhum_destino(amb):
    amb.montar()
    with log_context(path=f"/vol/{QUEBRAS_RARAS}"):
        get_logger("scanner").info(f"pasta {QUEBRAS_RARAS}", f"dev {QUEBRAS_RARAS}", nome=QUEBRAS_RARAS)
    ingest = amb.texto(amb.paths.ingest_log)
    jsonl = amb.texto(amb.paths.logs_dir / "storio-archiver.jsonl")
    assert len(ingest.splitlines()) == 1 and len(jsonl.splitlines()) == 1
    achado = INGEST_LINE_RE.fullmatch(ingest.splitlines()[0])
    assert achado["msg"] == "pasta a\\x0bb\\x0cc\\x1cd\\x1de\\x1ef\\x85g\\u2028h\\u2029i"
    dados = json.loads(jsonl)
    assert dados["msg"] == f"pasta {QUEBRAS_RARAS}" and dados["nome"] == QUEBRAS_RARAS
    assert dados["path"] == f"/vol/{QUEBRAS_RARAS}"
    assert len(amb.tela()[0]["line"].splitlines()) == 1


def test_jsonl_e_json_estrito_mesmo_com_nan_infinito_e_chave_que_nao_e_texto(amb):
    amb.montar()
    get_logger("p5").info("taxa", v=float("nan"), w=float("inf"), lista=[float("-inf"), 1.5], mapa={1: 2})
    (dados,) = amb.jsonl()  # o leitor do teste recusa NaN/Infinity
    assert dados["v"] == "nan" and dados["w"] == "inf" and dados["lista"] == ["-inf", 1.5]
    assert dados["mapa"] == {"1": 2}


def test_formatador_jsonl_sozinho_tambem_gera_json_estrito():
    record = logging.LogRecord("storio.archiver.p5", logging.INFO, "x.py", 1, "m\u2028n", None, None)
    record.fields = {"v": float("nan"), "t": (float("inf"),), "k": {("a", 1): "x\x85y"}}
    texto = JsonlFormatter().format(record)
    assert len(texto.splitlines()) == 1
    dados = json.loads(texto, parse_constant=recusar_constante)
    assert dados["msg"] == "m\u2028n" and dados["v"] == "nan" and dados["t"] == ["inf"]
    assert dados["k"] == {"('a', 1)": "x\x85y"}
    assert len(IngestFormatter().format(record).splitlines()) == 1


# --- disco: sem permissão, pasta ausente, arquivo apagado ------------------------------------------


def test_destino_que_nao_grava_avisa_uma_vez_pelos_outros_e_o_app_segue(amb):
    amb.paths.ingest_log.mkdir(parents=True)  # no lugar do arquivo há uma pasta: abrir sempre falha
    runtime = amb.montar()
    log = get_logger("flow")
    for n in range(5):
        log.info(f"linha {n}")
    dados = amb.jsonl()
    assert [d["msg"] for d in dados if d["msg"].startswith("linha ")] == [f"linha {n}" for n in range(5)]
    (aviso,) = [d for d in dados if d["code"] == "LOG-WRITE-FAIL"]
    assert aviso["level"] == "WARNING" and "ingest.log" in aviso["dev"] and "Error" in aviso["dev"]
    assert [t["code"] for t in amb.tela()].count("LOG-WRITE-FAIL") == 1
    assert runtime.handlers["ingest"].emit_errors == 6 and runtime.handlers["jsonl"].emit_errors == 0
    assert codes.describe("LOG-WRITE-FAIL", "en-US") and codes.level_of("LOG-WRITE-FAIL") == "WARNING"


def test_pasta_de_logs_que_nao_pode_ser_criada_avisa_e_o_ingest_segue(amb):
    amb.paths.data_dir.mkdir(parents=True, exist_ok=True)
    amb.paths.logs_dir.write_text("um arquivo no lugar da pasta", encoding="utf-8")
    runtime = amb.montar()
    get_logger("app").info("O app foi aberto.", code="APP-START")
    get_logger("p5.transcript").debug("lote 1", "srvinfo hostname")
    linhas = amb.ingest()
    codigos = [INGEST_LINE_RE.fullmatch(linha)["code"] for linha in linhas]
    assert codigos.count("LOG-SETUP-WARN") == 1 and codigos.count("APP-START") == 1
    assert codigos.count("LOG-WRITE-FAIL") == 2  # um aviso do JSONL e um da transcrição
    assert runtime.handlers["jsonl"].emit_errors > 0 and runtime.handlers["transcript"].emit_errors == 1


@pytest.mark.skipif(
    os.name == "nt", reason="o Windows não deixa apagar nem mover um arquivo de log que o app mantém aberto"
)
def test_pasta_de_logs_apagada_durante_a_execucao_avisa_e_nao_derruba(amb):
    amb.montar()
    log = get_logger("flow")
    log.info("antes")
    assert len(amb.jsonl()) == 1
    shutil.rmtree(amb.paths.logs_dir)
    log.info("depois")
    log.info("mais uma")
    mensagens = [INGEST_LINE_RE.fullmatch(linha) for linha in amb.ingest()]
    assert [m["msg"] for m in mensagens if not m["code"]] == ["antes", "depois", "mais uma"]
    assert [m["code"] for m in mensagens].count("LOG-WRITE-FAIL") == 1


@pytest.mark.skipif(
    os.name == "nt", reason="o Windows não deixa apagar nem mover um arquivo de log que o app mantém aberto"
)
def test_arquivo_apagado_ou_movido_durante_a_execucao_e_recriado(amb):
    amb.montar()
    log = get_logger("flow")
    log.info("primeira")
    assert len(amb.ingest()) == 1
    amb.paths.ingest_log.unlink()
    log.info("segunda")
    assert [INGEST_LINE_RE.fullmatch(linha)["msg"] for linha in amb.ingest()] == ["segunda"]
    guardado = amb.paths.data_dir / "ingest-antigo.log"
    amb.paths.ingest_log.rename(guardado)
    log.info("terceira")
    assert [INGEST_LINE_RE.fullmatch(linha)["msg"] for linha in amb.ingest()] == ["terceira"]
    assert guardado.read_text(encoding="utf-8").count("\n") == 1
    assert amb.runtime.handlers["ingest"].emit_errors == 0


def test_aviso_de_gravacao_volta_depois_que_o_destino_se_recupera(tmp_path, monkeypatch):
    avisos: list[tuple[str, BaseException]] = []
    caminho = tmp_path / "a.log"
    handler = TolerantRotatingFileHandler(
        caminho, 10_000, 2, retry_seconds=0, on_write_failure=lambda p, e: avisos.append((p, e))
    )
    handler.setFormatter(logging.Formatter("%(message)s"))
    abrir = handler._open
    negado = PermissionError(13, "Acesso negado", str(caminho))
    estado = {"negar": True}
    monkeypatch.setattr(
        handler, "_open", lambda: (_ for _ in ()).throw(negado) if estado["negar"] else abrir()
    )
    for n in range(4):
        handler.emit(logging.LogRecord("x", logging.INFO, "x.py", 1, f"perdida {n}", None, None))
    assert len(avisos) == 1 and avisos[0] == (str(caminho), negado) and handler.emit_errors == 4
    estado["negar"] = False
    handler.emit(logging.LogRecord("x", logging.INFO, "x.py", 1, "gravada", None, None))
    handler.close()
    estado["negar"] = True
    handler.emit(logging.LogRecord("x", logging.INFO, "x.py", 1, "perdida de novo", None, None))
    assert len(avisos) == 2 and caminho.read_text(encoding="utf-8") == "gravada\n"


def test_aviso_de_gravacao_respeita_o_intervalo_e_tolera_aviso_quebrado(tmp_path):
    (tmp_path / "a.log").mkdir()
    avisos: list[str] = []
    handler = TolerantRotatingFileHandler(
        tmp_path / "a.log", 100, 2, retry_seconds=3600, on_write_failure=lambda p, e: avisos.append(p)
    )
    for n in range(3):
        handler.emit(logging.LogRecord("x", logging.INFO, "x.py", 1, f"linha {n}", None, None))
    handler._write_warned = False  # como se uma linha tivesse sido gravada no meio
    handler.emit(logging.LogRecord("x", logging.INFO, "x.py", 1, "outra", None, None))
    assert len(avisos) == 1 and handler.emit_errors == 4
    quebrado = TolerantRotatingFileHandler(tmp_path / "a.log", 100, 2, on_write_failure=lambda p, e: 1 / 0)
    quebrado.emit(logging.LogRecord("x", logging.INFO, "x.py", 1, "linha", None, None))
    assert quebrado.emit_errors == 2


# --- encerramento e threads ------------------------------------------------------------------------


def test_registro_que_entra_na_fila_depois_do_pedido_de_fim_ainda_e_gravado(amb):
    runtime = amb.montar()
    get_logger("flow").info("antes do fim")
    listener, entrada = runtime.listener, runtime.queue_handler
    thread, pedir_fim = listener._thread, listener.enqueue_sentinel
    tardio = logging.LogRecord(
        f"{ROOT_LOGGER}.flow", logging.INFO, "x.py", 1, "emissor concorrente", None, None
    )
    # Outro emissor já tinha a entrada da fila em mãos e só enfileira depois de o gravador sair.
    listener.enqueue_sentinel = lambda: (pedir_fim(), thread.join(5), entrada.handle(tardio))
    runtime.shutdown()
    linhas = amb.paths.ingest_log.read_text(encoding="utf-8").splitlines()
    assert [INGEST_LINE_RE.fullmatch(linha)["msg"] for linha in linhas] == [
        "antes do fim",
        "emissor concorrente",
    ]
    jsonl = (amb.paths.logs_dir / "storio-archiver.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(linha)["seq"] for linha in jsonl] == [1, 2]
    assert runtime.listener.queue.unfinished_tasks == 0 and not thread.is_alive()


def test_gravador_preso_no_shutdown_grava_e_fecha_os_arquivos_quando_solta(amb, monkeypatch):
    monkeypatch.setattr(setup_mod, "SHUTDOWN_WAIT", 0.05)
    runtime = amb.montar()
    liberar = threading.Event()
    ingest = runtime.handlers["ingest"]
    emit_original = ingest.emit
    ingest.emit = lambda record: (liberar.wait(10), emit_original(record))[1]
    get_logger("flow").info("presa no disco")
    get_logger("flow").info("logo atrás")
    thread = runtime.listener._thread
    runtime.shutdown()  # não espera o disco para sempre
    assert thread.is_alive() and runtime.listener.abandoned and runtime.closed
    liberar.set()
    thread.join(10)
    assert not thread.is_alive() and runtime.listener.finished
    assert ingest.stream is None and runtime.handlers["jsonl"].stream is None  # arquivos fechados
    linhas = amb.paths.ingest_log.read_text(encoding="utf-8").splitlines()
    assert [INGEST_LINE_RE.fullmatch(linha)["msg"] for linha in linhas] == ["presa no disco", "logo atrás"]


def test_setup_repetido_e_shutdown_nao_deixam_thread_de_gravador(amb):
    assert monitores() == []
    primeiro = amb.montar()
    fio_antigo = primeiro.listener._thread
    segundo = amb.montar()
    terceiro = amb.montar()
    assert monitores() == [terceiro.listener._thread] and not fio_antigo.is_alive()
    assert primeiro.closed and segundo.closed and segundo.listener._thread is None
    terceiro.shutdown()
    terceiro.shutdown()
    assert monitores() == []
    assert all(h.stream is None for nome, h in terceiro.handlers.items() if nome != "screen")


def test_shutdown_sem_nada_gravado_nao_cria_arquivo_nem_falha(amb):
    runtime = amb.montar()
    runtime.shutdown()
    assert not amb.paths.ingest_log.exists() and list(amb.paths.logs_dir.iterdir()) == []
    get_logger("flow").error("depois do fim: descartado sem erro")
    assert runtime.flush() is True and monitores() == []


# --- custo do nível desligado ----------------------------------------------------------------------


def test_trace_desligado_nao_converte_nem_monta_contexto_nem_enfileira(amb, monkeypatch):
    runtime = amb.montar()  # todos os destinos em DEBUG: TRACE está desligado
    Caro.conversoes = 0
    monkeypatch.setattr(api_mod, "current_context", lambda: 1 / 0)
    log = get_logger("p5")
    assert log.is_enabled("trace") is False
    log.trace(Caro(), Caro(), code=Caro(), campo=Caro())
    with timed(log, "etapa fina", level="trace", campo=Caro()):
        pass
    assert Caro.conversoes == 0 and runtime.queue_handler.seq == 0
    assert runtime.flush() is True and amb.ingest() == []


# --- texto que a tela não consegue transmitir e encerramento pedido de dentro do gravador ----------


def test_nome_de_arquivo_com_byte_invalido_nao_quebra_a_tela_nem_os_arquivos(amb):
    amb.montar()
    nome = "pasta-\udcff-fim"  # como o sistema devolve um nome de arquivo que não é UTF-8
    try:
        raise OSError(f"sem acesso a {nome}")
    except OSError:
        get_logger("scanner").exception(f"Falha em {nome}", f"path=/vol/{nome}", pasta=nome)
    (tela,) = amb.tela()
    json.dumps(tela, ensure_ascii=False).encode("utf-8")  # o que a web faz com o evento
    assert tela["line"].endswith("Falha em pasta-\\udcff-fim | [DEV: path=/vol/pasta-\\udcff-fim]")
    assert "\\udcff" in tela["traceback"] and tela["msg"] == "Falha em pasta-\\udcff-fim"
    assert "pasta-\\udcff-fim" in amb.ingest()[0] and amb.jsonl()[0]["pasta"] == nome
    assert all(getattr(h, "emit_errors", 0) == 0 for h in amb.runtime.handlers.values())


def test_shutdown_pedido_de_dentro_do_gravador_nao_trava_nem_levanta(amb):
    runtime = amb.montar()
    erros: list[BaseException] = []
    thread = runtime.listener._thread
    amb.bus.subscribe(lambda evento: pedir_shutdown(runtime, erros))
    get_logger("app").info("Encerrando.", code="APP-STOP")
    thread.join(10)
    assert erros == [] and not thread.is_alive() and runtime.closed and monitores() == []
    assert runtime.handlers["ingest"].stream is None
    (linha,) = amb.paths.ingest_log.read_text(encoding="utf-8").splitlines()
    assert INGEST_LINE_RE.fullmatch(linha)["code"] == "APP-STOP"


def pedir_shutdown(runtime: LoggingRuntime, erros: list[BaseException]) -> None:
    """Assinante do barramento que encerra o log de dentro da thread do gravador."""
    try:
        runtime.shutdown()
    except BaseException as exc:
        erros.append(exc)

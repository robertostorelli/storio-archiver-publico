"""Unidade: correções da revisão adversarial do P5 (máscara no funil do log e registro que não levanta)."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from typing import Any

import pytest

from storio_archiver.core.clock import FakeClock
from storio_archiver.logs import codes
from storio_archiver.logs.api import get_logger
from storio_archiver.logs.levels import TRACE, register_levels
from storio_archiver.logs.timing import timed
from storio_archiver.p5.client import MOCK_OUTPUT, P5Client, P5Deps
from storio_archiver.p5.journal import MaskedLogger, P5Log

SECRET = "p@ss:w/or%d x'y\"z\\w"
URL = f"awsock://operador:{SECRET}@203.0.113.9"
SAFE = "awsock://operador:***@203.0.113.9"
CONFIG: dict[str, Any] = {"user": "operador", "password": SECRET}


class Capture(logging.Handler):
    """Guarda os registros emitidos na árvore "storio.archiver" durante um teste."""

    def __init__(self) -> None:
        """Começa vazio e aceita a partir de TRACE."""
        super().__init__(level=TRACE)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        """Guarda o registro."""
        self.records.append(record)

    def text(self) -> str:
        """Junta mensagem e detalhe de todos os registros."""
        return "\n".join(f"{r.getMessage()}\n{r.dev}" for r in self.records)  # type: ignore[attr-defined]


@pytest.fixture
def capture() -> Iterator[Capture]:
    """Liga a captura em TRACE na árvore do app e desfaz no fim."""
    register_levels()
    handler = Capture()
    root = logging.getLogger("storio.archiver")
    before = root.level
    root.setLevel(TRACE)
    root.addHandler(handler)
    yield handler
    root.removeHandler(handler)
    root.setLevel(before)


def test_masked_logger_mascara_em_todo_metodo_do_logger(capture: Capture) -> None:
    """Qualquer caminho até o registro (debug, info, ..., log, exception) passa pela máscara."""
    logger = MaskedLogger("p5", CONFIG)
    for name in ("trace", "debug", "info", "success", "warning", "error", "critical", "exception"):
        getattr(logger, name)(f"mensagem {URL}", f"detalhe {[URL]}", code="P5-BATCH")
    logger.log("info", f"mensagem {URL}", f"detalhe {URL}")
    assert len(capture.records) == 9
    assert SECRET not in capture.text() and repr(SECRET)[1:-1] not in capture.text()
    assert capture.text().count(SAFE) == 18
    assert {record.funcName for record in capture.records} == {
        "test_masked_logger_mascara_em_todo_metodo_do_logger"
    }


def test_masked_logger_aceita_detalhe_nulo_e_objeto(capture: Capture) -> None:
    """Detalhe None continua vazio e objeto que não é texto é convertido antes de mascarar."""
    logger = MaskedLogger("ssh", CONFIG)
    logger.emit(logging.INFO, ["lista", URL], None, "", {})  # type: ignore[arg-type]
    (record,) = capture.records
    assert record.getMessage() == f"['lista', '{SAFE}']" and record.dev == ""  # type: ignore[attr-defined]
    assert record.name == "storio.archiver.ssh" and logger.mask(None) == "None"


def test_bloco_de_duracao_mascara_a_excecao_e_guarda_a_origem(capture: Capture) -> None:
    """A linha "(falhou)" do bloco de duração sai sem a senha e aponta para quem abriu o bloco."""
    log = P5Log(CONFIG)
    with pytest.raises(RuntimeError), log.timed(f"Etapa {URL}", code="P5-STEP", step="teste"):
        raise RuntimeError(f"falhou em {URL}")
    start, failed = capture.records
    assert start.getMessage() == f"Etapa {SAFE} (início)" and failed.getMessage() == f"Etapa {SAFE} (falhou)"
    assert failed.dev == f"RuntimeError: falhou em {SAFE}"  # type: ignore[attr-defined]
    assert failed.fields["error"] == "RuntimeError" and failed.fields["phase"] == "error"  # type: ignore[attr-defined]
    expected = "test_bloco_de_duracao_mascara_a_excecao_e_guarda_a_origem"
    assert start.funcName == expected and failed.funcName == expected
    assert SECRET not in capture.text()


def test_bloco_de_duracao_sem_mascara_vazaria(capture: Capture) -> None:
    """Contraprova: o mesmo bloco com o logger comum grava a senha (por isso o P5 usa o MaskedLogger)."""
    with pytest.raises(RuntimeError), timed(get_logger("p5"), "Etapa", code="P5-STEP"):
        raise RuntimeError(f"falhou em {URL}")
    assert SECRET in capture.text()


def test_origem_das_linhas_herdadas_e_novas(capture: Capture) -> None:
    """inherited() e extra() continuam apontando para a função que os chamou (não para o diário)."""
    log = P5Log(CONFIG, "ssh")
    log.inherited("info", "herdada", URL, code="SSH-CONNECTING")
    log.extra("debug", "nova", URL, code="SSH-STATE")
    assert [record.funcName for record in capture.records] == ["test_origem_das_linhas_herdadas_e_novas"] * 2
    assert [record.dev for record in capture.records] == [SAFE, SAFE]  # type: ignore[attr-defined]
    assert capture.records[0].fields == {"legacy": True}  # type: ignore[attr-defined]


def _client(dry_run: bool = False, runner: Any = None) -> P5Client:
    """Monta um cliente local sem tocar em disco nem em processo."""
    deps = P5Deps(clock=FakeClock(), env={}, runner=runner, exists=lambda path: False, encoding="utf-8")
    return P5Client({"ip": "localhost"}, dry_run=dry_run, deps=deps)


class Completed:
    """Resposta mínima de um subprocess.run falso."""

    stdout = "% ok\n"


def _failing_record(batch: int, *args: Any) -> None:
    """Registro que sempre falha (como uma transcrição que não consegue montar a linha)."""
    raise ValueError(f"registro quebrado no lote {batch}")


def test_falha_no_registro_do_lote_nao_muda_o_resultado(
    capture: Capture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Se o log novo ou a transcrição levantarem, o lote devolve o mesmo resultado e grava o rastreador."""
    client = _client(runner=lambda args, **kwargs: Completed())
    monkeypatch.setattr(client, "_note_batch", _failing_record)
    assert client.run_commands(["a"]) == (True, "ok")
    snapshot = client.deps.tracker.get_snapshot()
    assert snapshot["last_output"] == "ok" and snapshot["last_status"] == "Sucesso"
    (failed,) = [record for record in capture.records if record.code == "P5-BATCH-NOTE-FAIL"]  # type: ignore[attr-defined]
    assert (
        failed.levelname == "DEBUG" and failed.dev == "lote=1, erro=ValueError: registro quebrado no lote 1"
    )  # type: ignore[attr-defined]
    assert codes.CODES["P5-BATCH-NOTE-FAIL"]["level"] == "DEBUG"


def test_falha_na_transcricao_da_simulacao_nao_muda_o_resultado(
    capture: Capture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Em simulação vale o mesmo: a transcrição falha, o retorno mock e o rastreador ficam como no legado."""
    client = _client(dry_run=True)
    monkeypatch.setattr(client._transcript, "record_simulated", _failing_record)
    assert client.run_commands(["a"]) == (True, MOCK_OUTPUT)
    assert client.deps.tracker.get_snapshot()["history_count"] == 1
    assert [record.code for record in capture.records].count("P5-BATCH-NOTE-FAIL") == 1  # type: ignore[attr-defined]


def test_lote_que_nao_e_lista_no_cliente_novo() -> None:
    """Gerador (sem len e sem índice) funciona no modo local e em simulação, como no legado."""
    sent: list[str] = []
    client = _client(runner=lambda args, **kwargs: sent.append(kwargs["input"]) or Completed())
    assert client.run_commands(iter(["a", "b"])) == (True, "ok")  # type: ignore[arg-type]
    assert sent == ["a\nb\nexit\n"]
    assert _client(dry_run=True).run_commands(iter(["a"])) == (True, MOCK_OUTPUT)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="'NoneType' object is not iterable"):
        client.run_commands(None)  # type: ignore[arg-type]

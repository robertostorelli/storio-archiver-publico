"""Unidade: rastreador (p5/tracker.py), diário com máscara (p5/journal.py) e transcrição do P5."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from datetime import datetime
from typing import Any

import pytest

from storio_archiver.core.clock import FakeClock
from storio_archiver.logs.levels import TRACE, register_levels
from storio_archiver.p5.journal import P5Log, awsock_url, mask_awsock, masked_awsock_url
from storio_archiver.p5.tcl.scripts import completion_commands, monitor_commands
from storio_archiver.p5.tracker import P5Tracker
from storio_archiver.p5.transcript import Transcript
from storio_archiver.p5.transport.base import Exchange

SECRET = "senha-sintetica"


class Capture(logging.Handler):
    """Guarda os registros emitidos na árvore "storio.archiver" durante um teste."""

    def __init__(self) -> None:
        """Começa vazio e aceita a partir de TRACE."""
        super().__init__(level=TRACE)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        """Guarda o registro."""
        self.records.append(record)

    def items(self) -> list[tuple[str, str, str, str]]:
        """Devolve (nível, mensagem, detalhe, código) de cada registro, na ordem."""
        return [(r.levelname, r.getMessage(), r.dev, r.code) for r in self.records]  # type: ignore[attr-defined]


@pytest.fixture
def capture() -> Iterator[Capture]:
    """Liga a captura em TRACE na árvore do app (inclusive a transcrição) e desfaz no fim."""
    register_levels()
    handler = Capture()
    root = logging.getLogger("storio.archiver")
    transcript = logging.getLogger("storio.archiver.p5.transcript")
    before = [(logger, logger.level, logger.propagate) for logger in (root, transcript)]
    root.setLevel(TRACE)
    transcript.setLevel(TRACE)
    transcript.propagate = True
    root.addHandler(handler)
    yield handler
    root.removeHandler(handler)
    for logger, level, propagate in before:
        logger.setLevel(level)
        logger.propagate = propagate


def test_rastreador_estado_inicial() -> None:
    """O rastreador nasce como a classe do legado: "Ocioso", status "OK" e histórico vazio."""
    assert P5Tracker().get_snapshot() == {
        "current_action": "Ocioso (Aguardando tarefas)",
        "active_job_id": None,
        "active_job_info": {},
        "last_commands": [],
        "last_command_time": "",
        "last_output": "",
        "last_status": "OK",
        "history_count": 0,
        "history": [],
    }


def test_rastreador_record_execution_usa_o_relogio_injetado() -> None:
    """A hora do último lote vem do relógio injetado, no formato dd-mm-aaaa HH:MM:SS."""
    clock = FakeClock(datetime(2026, 3, 9, 7, 5, 3))
    tracker = P5Tracker(clock)
    commands = ["a", "b"]
    tracker.record_execution(commands, True, "saída")
    commands.append("alterado depois")
    snapshot = tracker.get_snapshot()
    assert snapshot["last_command_time"] == "09-03-2026 07:05:03"
    assert snapshot["last_commands"] == ["a", "b"] and snapshot["last_status"] == "Sucesso"
    assert snapshot["history"] == [
        {
            "time": "09-03-2026 07:05:03",
            "action": "Ocioso (Aguardando tarefas)",
            "commands": ["a", "b"],
            "success": True,
            "output": "saída",
        }
    ]


def test_rastreador_acao_do_record_execution() -> None:
    """A ação só é trocada quando vem preenchida; vazia ou None mantém a atual."""
    tracker = P5Tracker(FakeClock())
    tracker.set_action("primeira")
    tracker.record_execution(["a"], False, "erro", action="")
    tracker.record_execution(["b"], True, "ok", action=None)
    assert tracker.current_action == "primeira" and tracker.get_snapshot()["last_status"] == "Sucesso"
    tracker.record_execution(["c"], False, "erro", action="segunda")
    snapshot = tracker.get_snapshot()
    assert snapshot["current_action"] == "segunda" and snapshot["last_status"] == "Erro"
    assert [entry["action"] for entry in snapshot["history"]] == ["segunda", "primeira", "primeira"]


def test_rastreador_historico_guarda_os_30_mais_recentes() -> None:
    """O histórico tem o mais recente no topo e descarta o que passa de 30."""
    tracker = P5Tracker(FakeClock())
    for number in range(31):
        tracker.record_execution([f"c{number}"], True, "")
    snapshot = tracker.get_snapshot()
    assert snapshot["history_count"] == 30
    assert snapshot["history"][0]["commands"] == ["c30"] and snapshot["history"][-1]["commands"] == ["c1"]


def test_rastreador_job_ativo() -> None:
    """update_job guarda o job e troca a ação; clear_job limpa e volta para "Ocioso"."""
    clock = FakeClock(datetime(2026, 3, 9, 23, 59, 58))
    tracker = P5Tracker(clock)
    tracker.update_job("777", "running", 42.26, 88.5, "A001")
    snapshot = tracker.get_snapshot()
    assert snapshot["active_job_id"] == "777"
    assert snapshot["active_job_info"] == {
        "job_id": "777",
        "status": "running",
        "progress_pct": 42.26,
        "throughput_mb": 88.5,
        "volume": "A001",
        "updated_at": "23:59:58",
    }
    assert snapshot["current_action"] == "Monitorando Job 777 (running - 42.3%)"
    tracker.update_job("777", "completed", 100)
    assert tracker.get_snapshot()["active_job_info"]["throughput_mb"] == 0.0
    assert tracker.current_action == "Monitorando Job 777 (completed - 100.0%)"
    tracker.clear_job()
    cleared = tracker.get_snapshot()
    assert cleared["active_job_id"] is None and cleared["active_job_info"] == {}
    assert cleared["current_action"] == "Ocioso (Aguardando tarefas)"


def test_rastreador_snapshot_e_copia() -> None:
    """Alterar o snapshot devolvido não altera o rastreador."""
    tracker = P5Tracker(FakeClock())
    tracker.record_execution(["a"], True, "ok")
    tracker.update_job("1", "running", 1)
    snapshot = tracker.get_snapshot()
    snapshot["history"].clear()
    snapshot["last_commands"].append("x")
    snapshot["active_job_info"]["status"] = "alterado"
    again = tracker.get_snapshot()
    assert again["history_count"] == 1 and len(again["history"]) == 1
    assert again["last_commands"] == ["a"] and again["active_job_info"]["status"] == "running"


@pytest.mark.parametrize(
    "password",
    [
        SECRET,
        "p@ss:w%rd",
        "com espaço",
        "aspas'simples",
        'aspas"duplas',
        "barra\\invertida",
        "ç-ã-é",
        "a'b\"c\\d",
    ],
)
def test_mask_awsock_no_texto_cru_e_dentro_de_repr(password: str) -> None:
    """A senha some do texto cru e de um repr() (lista de argumentos), ficando "***" no lugar."""
    url = awsock_url("operador", password, "203.0.113.9")
    assert url == f"awsock://operador:{password}@203.0.113.9"
    raw = f"cmd=/usr/local/aw/bin/nsdchat -s {url}"
    assert (
        mask_awsock(raw, "operador", password)
        == "cmd=/usr/local/aw/bin/nsdchat -s awsock://operador:***@203.0.113.9"
    )
    listed = f"cmd_args={['nsdchat', '-s', url]}"
    masked = mask_awsock(listed, "operador", password)
    assert password not in masked and repr(password)[1:-1] not in masked
    assert "awsock://operador:***@203.0.113.9" in masked


def test_mask_awsock_sem_senha_ou_sem_ocorrencia() -> None:
    """Sem senha configurada, ou sem a URL no texto, o texto volta igual."""
    assert mask_awsock("awsock://u:x@h", "u", "") == "awsock://u:x@h"
    assert mask_awsock("awsock://u:x@h", "u", None) == "awsock://u:x@h"
    assert mask_awsock("nada aqui", "u", SECRET) == "nada aqui"
    assert mask_awsock(f"só a senha {SECRET}", "u", SECRET) == f"só a senha {SECRET}"
    assert masked_awsock_url("u", "h") == "awsock://u:***@h"


def test_p5log_mascara_mensagem_e_detalhe(capture: Capture) -> None:
    """O diário mascara a senha do awsock na mensagem e no detalhe e marca as linhas herdadas."""
    config = {"user": "operador", "password": SECRET}
    log = P5Log(config)
    url = awsock_url("operador", SECRET, "127.0.0.1")
    log.inherited("debug", f"Enviando {url}", f"cmd=nsdchat -s {url}", code="SSH-RUN-SEND", extra_field=1)
    log.extra("trace", "Mensagem nova", f"args={['nsdchat', '-s', url]}", code="P5-BATCH")
    assert capture.items() == [
        (
            "DEBUG",
            "Enviando awsock://operador:***@127.0.0.1",
            "cmd=nsdchat -s awsock://operador:***@127.0.0.1",
            "SSH-RUN-SEND",
        ),
        ("TRACE", "Mensagem nova", "args=['nsdchat', '-s', 'awsock://operador:***@127.0.0.1']", "P5-BATCH"),
    ]
    first, second = capture.records
    assert first.fields == {"extra_field": 1, "legacy": True} and second.fields == {}  # type: ignore[attr-defined]
    assert first.name == "storio.archiver.p5" and first.funcName == "test_p5log_mascara_mensagem_e_detalhe"
    assert log.mask(["x", url]) == "['x', 'awsock://operador:***@127.0.0.1']"


def test_p5log_le_a_senha_na_hora_e_usa_a_area_pedida(capture: Capture) -> None:
    """A senha é lida da configuração a cada registro; a área "ssh" usa o logger storio.archiver.ssh."""
    config: dict[str, Any] = {"user": "u", "password": ""}
    log = P5Log(config, "ssh")
    log.extra("debug", "awsock://u:trocada@h", code="SSH-STATE")
    config["password"] = "trocada"
    log.extra("debug", "awsock://u:trocada@h", code="SSH-STATE")
    assert [record.getMessage() for record in capture.records] == ["awsock://u:trocada@h", "awsock://u:***@h"]
    assert {record.name for record in capture.records} == {"storio.archiver.ssh"}


def test_p5log_timed_registra_inicio_fim_e_falha(capture: Capture) -> None:
    """O bloco de etapa registra início e fim com duration_ms; com exceção, registra a falha e propaga."""
    log = P5Log({})
    with log.timed("Etapa de teste", code="P5-STEP", step="teste"):
        pass
    with pytest.raises(ZeroDivisionError):
        with log.timed("Etapa que falha", code="P5-STEP", step="falha"):
            1 / 0  # noqa: B018
    messages = [record.getMessage() for record in capture.records]
    assert messages == [
        "Etapa de teste (início)",
        "Etapa de teste (fim)",
        "Etapa que falha (início)",
        "Etapa que falha (falhou)",
    ]
    assert all(record.levelname == "DEBUG" and record.code == "P5-STEP" for record in capture.records)  # type: ignore[attr-defined]
    assert capture.records[1].fields["duration_ms"] >= 0  # type: ignore[attr-defined]
    assert capture.records[3].fields["error"] == "ZeroDivisionError"  # type: ignore[attr-defined]


def _exchange(output: str = "ok\n", **changes: Any) -> Exchange:
    """Monta o registro de uma troca com valores simples."""
    values: dict[str, Any] = {
        "transport": "ssh",
        "target": "nsdchat -s awsock://u:***@127.0.0.1",
        "stdin_text": "a\nexit\n",
        "stdin_bytes": 7,
        "success": True,
        "output": output,
        "exit_code": 0,
        "duration_ms": 12.5,
    }
    values.update(changes)
    return Exchange(**values)


def test_transcricao_numera_e_grava_o_lote_completo(capture: Capture) -> None:
    """Cada lote ganha um número crescente e vai inteiro para o logger p5.transcript."""
    transcript = Transcript()
    assert transcript.batch == 0
    first = transcript.next_batch()
    transcript.record(first, ["a"], _exchange("% resposta\nsegunda\n", stderr="aviso\n", error="OSError: x"))
    second = transcript.next_batch()
    transcript.record_simulated(second, ["a", "b"])
    assert (first, second, transcript.batch) == (1, 2, 2)
    record, simulated = capture.records
    assert record.name == "storio.archiver.p5.transcript" and record.levelname == "DEBUG"
    assert record.code == "P5-TRANSCRIPT-BATCH"  # type: ignore[attr-defined]
    assert record.getMessage() == "Lote 1 enviado ao nsdchat (ssh)."
    assert record.dev.split("\n") == [  # type: ignore[attr-defined]
        "destino: nsdchat -s awsock://u:***@127.0.0.1",
        ">>> a",
        ">>> exit",
        "<<< % resposta",
        "<<< segunda",
        "!!! stderr: aviso",
        "!!! exceção: OSError: x",
    ]
    assert record.fields == {  # type: ignore[attr-defined]
        "batch": 1,
        "transport": "ssh",
        "commands": 1,
        "bytes_in": 7,
        "chars_out": 19,
        "duration_ms": 12.5,
        "exit_code": 0,
        "success": True,
    }
    assert simulated.code == "P5-TRANSCRIPT-SIMULATED" and simulated.fields["commands"] == 2  # type: ignore[attr-defined]
    assert simulated.fields["transport"] == "simulação"  # type: ignore[attr-defined]


def test_transcricao_resume_o_monitor_repetido(capture: Capture) -> None:
    """Lote do monitor igual ao anterior vira uma linha; mudou a resposta, o job ou o sucesso, vai inteiro."""
    transcript = Transcript()
    steps = [
        (monitor_commands("1"), _exchange("P5_MON|running|1|1|\n")),
        (monitor_commands("1"), _exchange("P5_MON|running|1|1|\n", duration_ms=99.0)),
        (monitor_commands("1"), _exchange("P5_MON|running|2|1|\n")),
        (monitor_commands("1"), _exchange("P5_MON|running|2|1|\n", success=False, exit_code=1)),
        (monitor_commands("1"), _exchange("P5_MON|running|2|1|\n", success=False, exit_code=1)),
        (monitor_commands("2"), _exchange("P5_MON|running|2|1|\n", success=False, exit_code=1)),
        (completion_commands("1"), _exchange("success\n")),
        (completion_commands("1"), _exchange("success\n")),
        (monitor_commands("2"), _exchange("P5_MON|running|2|1|\n", success=False, exit_code=1)),
        (monitor_commands("2"), _exchange("", stderr="x", success=False, exit_code=1)),
    ]
    for commands, exchange in steps:
        transcript.record(transcript.next_batch(), commands, exchange)
    codes = [record.code.removeprefix("P5-TRANSCRIPT-") for record in capture.records]  # type: ignore[attr-defined]
    assert codes == ["BATCH", "SAME", "BATCH", "BATCH", "SAME", "BATCH", "BATCH", "BATCH", "SAME", "BATCH"]
    same = capture.records[1]
    assert same.dev == "" and same.fields["batch"] == 2 and same.fields["duration_ms"] == 99.0  # type: ignore[attr-defined]
    assert same.getMessage() == "Lote 2 do monitor: mesma consulta e mesma resposta do ciclo anterior."


def test_transcricao_mascara_o_que_o_nsdchat_devolver(capture: Capture) -> None:
    """Se a resposta, o stderr ou a exceção trouxerem a URL do awsock, a senha sai mascarada do corpo."""
    url = awsock_url("operador", SECRET, "127.0.0.1")
    log = P5Log({"user": "operador", "password": SECRET})
    transcript = Transcript(mask=log.mask)
    exchange = _exchange(f"connected to {url}\n", stderr=f"retry {url}\n", error=f"OSError: {url}")
    transcript.record(transcript.next_batch(), ["a"], exchange)
    (record,) = capture.records
    assert SECRET not in record.dev and record.dev.count("awsock://operador:***@127.0.0.1") == 3  # type: ignore[attr-defined]


def test_transcricao_sem_registro_de_troca(capture: Capture) -> None:
    """Se o transporte não deixou registro da troca, a transcrição avisa em uma linha e segue."""
    transcript = Transcript()
    transcript.record(transcript.next_batch(), ["a"], None)
    (record,) = capture.records
    assert record.getMessage() == "Lote 1 sem registro de troca." and record.fields == {"batch": 1}  # type: ignore[attr-defined]

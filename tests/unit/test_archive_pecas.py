"""Testes das peças do fluxo de gravação: eventos, agendador, leitura local, planilha e diário."""

from __future__ import annotations

import logging
import os
import re
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from storio_archiver.archive import events
from storio_archiver.archive.flowlog import FlowLog, FlowMasker, describe
from storio_archiver.archive.item import clean_path, is_invalid_path
from storio_archiver.archive.local_scan import get_local_folder_info, local_folder
from storio_archiver.archive.schedule import is_within_schedule, window_rule
from storio_archiver.archive.sheet_updater import SheetUpdater
from storio_archiver.config.model import Settings
from storio_archiver.core.clock import FakeClock
from storio_archiver.logs import codes
from storio_archiver.logs.codes_archive import ARCHIVE_CODES
from storio_archiver.logs.levels import TRACE, register_levels

PACKAGE = Path(__file__).resolve().parents[2] / "src" / "storio_archiver" / "archive"
SENHA_P5 = "senha-p5-sintetica"
SENHA_SSH = "senha-ssh-sintetica"


class Capture(logging.Handler):
    """Guarda os registros de log emitidos durante o teste."""

    def __init__(self) -> None:
        """Começa vazio e aceita todos os níveis."""
        super().__init__(level=1)
        self.items: list[dict[str, Any]] = []

    def emit(self, record: logging.LogRecord) -> None:
        """Guarda nível, mensagem, detalhe, código e campos."""
        self.items.append(
            {
                "logger": record.name,
                "level": record.levelname,
                "msg": record.getMessage(),
                "dev": getattr(record, "dev", ""),
                "code": getattr(record, "code", ""),
                "fields": dict(getattr(record, "fields", {}) or {}),
            }
        )

    def by_code(self, code: str) -> list[dict[str, Any]]:
        """Devolve os registros com o código dado."""
        return [item for item in self.items if item["code"] == code]


@pytest.fixture
def capture() -> Iterator[Capture]:
    """Liga a captura na árvore "storio.archiver" em TRACE durante o teste."""
    register_levels()
    root = logging.getLogger("storio.archiver")
    handler = Capture()
    before = root.level
    root.setLevel(TRACE)
    root.addHandler(handler)
    try:
        yield handler
    finally:
        root.removeHandler(handler)
        root.setLevel(before)


class Store:
    """Configuração viva mínima: só current()."""

    def __init__(self, **changes: Any) -> None:
        """Monta o instantâneo com as trocas pedidas."""
        self.settings = Settings(**changes)

    def current(self) -> Settings:
        """Devolve o instantâneo."""
        return self.settings


# ---------------------------------------------------------------- eventos


def test_nomes_dos_eventos_e_status_do_finished() -> None:
    assert events.EVENT_TYPES == (
        "LOG",
        "START",
        "START_ITEM",
        "SCANNING",
        "JOB_SUBMITTED",
        "JOB_PROGRESS",
        "ITEM_COMPLETE",
        "WAITING_SCHEDULE",
        "FINISHED",
    )
    assert events.FINISHED_STATUSES == ("success", "no_work", "critical_error", "stopped")
    assert events.WAITING_FLAGS == (
        "connection_error",
        "sheet_error",
        "idle_waiting",
        "cycle_complete",
        "paused_in_loop",
    )


def test_payloads_com_as_chaves_na_ordem_do_legado() -> None:
    now = datetime(2026, 1, 5, 21, 3, 9)
    assert list(events.log_payload("m", "info", "d")) == ["msg", "level", "complex"]
    plain = events.waiting_payload("21:00", "06:00", now)
    assert plain == {"start": "21:00", "end": "06:00", "now": "21:03:09", "active": False}
    assert list(plain) == ["start", "end", "now", "active"]
    for flag in events.WAITING_FLAGS:
        payload = events.waiting_payload("21:00", "06:00", now, flag)
        assert list(payload) == ["start", "end", "now", "active", flag] and payload[flag] is True
    assert events.start_payload(3) == {"total_items": 3}
    assert list(events.start_item_payload(1, 3, "Y:\\A")) == ["index", "total", "path"]
    assert events.scanning_payload(5, 10) == {"files": 5, "size": 10}
    assert events.job_submitted_payload("11267") == {"job_id": "11267"}
    assert events.job_submitted_payload("11267", True) == {"job_id": "11267", "job_id_inferred": True}
    assert list(events.item_complete_payload(1, "Y:\\A", "Erro")) == ["index", "path", "status"]
    assert list(events.finished_payload(1, 2, "success")) == ["success_count", "error_count", "status"]


# ---------------------------------------------------------------- agendador


@pytest.mark.parametrize(
    ("start", "end", "now", "active"),
    [
        ("21:00", "06:00", "20:59:59", False),
        ("21:00", "06:00", "21:00:00", True),
        ("21:00", "06:00", "00:00:00", True),
        ("21:00", "06:00", "06:00:00", True),
        ("21:00", "06:00", "06:00:01", False),
        ("08:00", "18:00", "07:59:59", False),
        ("08:00", "18:00", "08:00:00", True),
        ("08:00", "18:00", "18:00:00", True),
        ("08:00", "18:00", "18:00:01", False),
        ("10:00", "10:00", "03:33:33", True),
    ],
)
def test_janela_do_agendador(start: str, end: str, now: str, active: bool) -> None:
    moment = datetime.strptime("2026-01-05 " + now, "%Y-%m-%d %H:%M:%S")
    result = is_within_schedule(start, end, moment)
    assert result == (active, f"Horário atual ({now}) - Janela configurada: {start} às {end}")


@pytest.mark.parametrize("start", ["", "21", "21:60", "24:00", "21:00:00", "abc", None, 2100])
def test_horario_invalido_libera_e_registra_debug(capture: Capture, start: Any) -> None:
    result = is_within_schedule(start, "06:00", datetime(2026, 1, 5, 12, 0, 0))
    assert result == (True, "Erro na validação do horário, liberando execução.")
    erros = capture.by_code("SCHED-CHECK-ERROR")
    assert [(item["level"], item["msg"]) for item in erros] == [
        ("DEBUG", "Erro ao verificar horário do agendador")
    ]
    assert erros[0]["dev"].startswith("exception=") and erros[0]["fields"]["legacy"] is True
    assert erros[0]["logger"] == "storio.archiver.scheduler"


def test_checagem_valida_registra_a_regra_em_trace(capture: Capture) -> None:
    is_within_schedule("21:00", "06:00", datetime(2026, 1, 5, 23, 0, 0))
    is_within_schedule("08:00", "18:00", datetime(2026, 1, 5, 23, 0, 0))
    is_within_schedule("10:00", "10:00", datetime(2026, 1, 5, 23, 0, 0))
    checks = capture.by_code("SCHED-CHECK")
    assert [item["level"] for item in checks] == ["TRACE"] * 3
    assert [item["fields"]["rule"] for item in checks] == [
        "cruza a meia-noite",
        "mesmo dia",
        "início igual ao fim (sempre ativa)",
    ]
    assert [item["fields"]["active"] for item in checks] == [True, False, True]


def test_regra_da_janela_e_pura() -> None:
    nine, noon, six = (
        datetime(2026, 1, 1, 21).time(),
        datetime(2026, 1, 1, 12).time(),
        datetime(2026, 1, 1, 6).time(),
    )
    assert window_rule(nine, six, noon) == (False, "cruza a meia-noite")
    assert window_rule(six, nine, noon) == (True, "mesmo dia")
    assert window_rule(noon, noon, six) == (True, "início igual ao fim (sempre ativa)")


# ---------------------------------------------------------------- caminho do item


@pytest.mark.parametrize(
    ("cell", "cleaned"),
    [
        ("  Y:\\A  ", "Y:\\A"),
        ("'Y:\\A'", "Y:\\A"),
        ('" Y:\\A "', "Y:\\A"),
        ("'\"Y:\\A\"'", "Y:\\A"),
        (None, "None"),
        (float("nan"), "nan"),
        (12, "12"),
    ],
)
def test_limpeza_do_caminho(cell: Any, cleaned: str) -> None:
    assert clean_path(cell) == cleaned


@pytest.mark.parametrize("path", ["", "nan", "NaN", "None", "NULL", "null"])
def test_caminho_invalido(path: str) -> None:
    assert is_invalid_path(path)
    assert not is_invalid_path("Y:\\nan")


# ---------------------------------------------------------------- leitura local


def make_tree(root: Path) -> Path:
    """Cria uma pasta com três arquivos (um em subpasta) e devolve o caminho."""
    folder = root / "pasta"
    (folder / "sub").mkdir(parents=True)
    (folder / "a.bin").write_bytes(b"a" * 100)
    (folder / "b.bin").write_bytes(b"b" * 20)
    (folder / "sub" / "c.bin").write_bytes(b"c" * 3)
    return folder


def test_leitura_local_soma_e_avisa_pelo_relogio_injetado(tmp_path: Path, capture: Capture) -> None:
    folder = make_tree(tmp_path)
    calls: list[tuple[int, int]] = []
    clock = FakeClock()
    result = get_local_folder_info(
        str(folder), False, lambda files, size: calls.append((files, size)), clock=clock
    )
    assert result == (True, 123, 3, "")
    # Relógio parado: avisa no primeiro arquivo (a conta parte de zero) e no fim.
    assert len(calls) == 2 and calls[-1] == (3, 123)
    assert [item["level"] for item in capture.by_code("FLOW-SCAN-START")] == ["INFO"]
    ok = capture.by_code("FLOW-SCAN-OK")[0]
    assert ok["level"] == "SUCCESS" and ok["msg"] == "Varredura local concluída. Total: 3 arquivos (0.00 GB)."
    assert ok["dev"] == f"path='{folder}', total_bytes=123"
    assert capture.by_code("FLOW-SCAN-SUMMARY")[0]["fields"]["files"] == 3


class SteppingClock(FakeClock):
    """Relógio falso cujo time() anda um passo fixo a cada leitura."""

    def __init__(self, step: float) -> None:
        """Guarda o passo."""
        super().__init__()
        self.step = step
        self.reads = 0

    def time(self) -> float:
        """Devolve a hora e avança o passo."""
        value = super().time()
        self.reads += 1
        self.advance(self.step)
        return value


def test_leitura_local_avisa_a_cada_segundo_do_relogio(tmp_path: Path) -> None:
    folder = tmp_path / "muitos"
    folder.mkdir()
    for index in range(10):
        (folder / f"{index:02d}.bin").write_bytes(b"x")
    calls: list[tuple[int, int]] = []
    clock = SteppingClock(0.25)
    get_local_folder_info(str(folder), False, lambda files, size: calls.append((files, size)), clock=clock)
    assert clock.reads == 10  # uma leitura do relógio por arquivo, como o legado
    assert [files for files, _size in calls] == [1, 5, 9, 10]  # 1º arquivo, a cada 1 s e o aviso final


def test_leitura_local_pasta_ausente(tmp_path: Path, capture: Capture) -> None:
    missing = str(tmp_path / "não existe")
    calls: list[tuple[int, int]] = []
    clock = FakeClock()
    assert get_local_folder_info(missing, True, lambda f, s: calls.append((f, s)), clock=clock) == (
        True,
        250 * 1024**3,
        1500,
        "",
    )
    assert calls == [(1500, 268435456000)]
    mock = capture.by_code("FLOW-SCAN-MOCK")[0]
    assert (
        mock["msg"]
        == f"Caminho '{missing}' não existe fisicamente. Simulando pasta com 1500 arquivos (250.0 GB)."
    )
    assert mock["dev"] == f"dry_run=True, path='{missing}', mock_files=1500, mock_bytes=268435456000"
    error = f"Caminho local '{missing}' não existe ou não é um diretório."
    assert get_local_folder_info(missing, False, clock=clock) == (False, 0, 0, error)
    failed = capture.by_code("FLOW-SCAN-MISSING")[0]
    assert (failed["level"], failed["dev"]) == ("ERROR", f"path='{missing}', exists=False, is_dir=False")
    assert clock.sleeps == []


def test_leitura_local_ignora_atalhos(tmp_path: Path) -> None:
    folder = make_tree(tmp_path)
    try:
        (folder / "atalho.bin").symlink_to(folder / "a.bin")
        (folder / "quebrado.bin").symlink_to(tmp_path / "sumiu.bin")
    except (OSError, NotImplementedError):
        pytest.skip("este sistema não deixa criar atalhos (symlink)")
    assert get_local_folder_info(str(folder), False, clock=FakeClock()) == (True, 123, 3, "")


def test_leitura_local_erro_em_um_arquivo_vira_debug_e_segue(
    tmp_path: Path, capture: Capture, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = make_tree(tmp_path)
    real = Path.is_symlink

    def is_symlink(self: Path) -> bool:
        """Falha só no arquivo b.bin."""
        if self.name == "b.bin":
            raise PermissionError("acesso negado (sintético)")
        return real(self)

    monkeypatch.setattr(Path, "is_symlink", is_symlink)
    assert get_local_folder_info(str(folder), False, clock=FakeClock()) == (True, 103, 2, "")
    failed = capture.by_code("FLOW-SCAN-STAT-FAIL")
    assert [(item["level"], item["dev"]) for item in failed] == [
        ("DEBUG", "exception=acesso negado (sintético)")
    ]
    assert failed[0]["msg"] == f"Erro ao obter stat do arquivo '{folder / 'b.bin'}'"


def test_leitura_local_nao_escreve_no_terminal(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    folder = make_tree(tmp_path)
    get_local_folder_info(str(folder), False, lambda files, size: None, clock=SteppingClock(2.0))
    printed = capsys.readouterr()
    assert printed.out == "" and printed.err == ""


@pytest.mark.skipif(os.name == "nt", reason="o mapa de unidades só vale fora do Windows")
def test_mapa_de_unidades_leva_ao_disco_local(tmp_path: Path, capture: Capture) -> None:
    make_tree(tmp_path)
    path_map = {"Y:": str(tmp_path)}
    assert local_folder("Y:\\pasta\\sub", path_map) == tmp_path / "pasta" / "sub"
    assert local_folder("y:/pasta", path_map) == tmp_path / "pasta"
    assert local_folder("Z:\\pasta", path_map) == Path("Z:/pasta")
    result = get_local_folder_info("Y:\\pasta", False, clock=FakeClock(), path_map=path_map)
    assert result == (True, 123, 3, "")
    # As mensagens herdadas continuam com o caminho da planilha; o caminho local vai num registro novo.
    assert capture.by_code("FLOW-SCAN-OK")[0]["dev"] == "path='Y:\\pasta', total_bytes=123"
    assert (
        capture.by_code("FLOW-SCAN-MAPPED")[0]["dev"] == f"original='Y:\\pasta', local='{tmp_path / 'pasta'}'"
    )


@pytest.mark.skipif(os.name != "nt", reason="no Windows o caminho é usado como veio")
def test_no_windows_o_mapa_de_unidades_e_ignorado(tmp_path: Path) -> None:
    assert local_folder("Y:\\pasta", {"Y:": str(tmp_path)}) == Path("Y:\\pasta")


# ---------------------------------------------------------------- planilha


class Sheet:
    """Leitor falso: grava as chamadas e devolve o resultado combinado."""

    def __init__(self, result: bool = True) -> None:
        """Guarda o resultado das escritas."""
        self.result = result
        self.calls: list[tuple[Any, ...]] = []

    def update_status(self, path: str, status: str, row: int) -> bool:
        """Grava a chamada."""
        self.calls.append(("update_status", path, status, row))
        return self.result

    def update_job_id(self, job_id: str, row: int) -> bool:
        """Grava a chamada."""
        self.calls.append(("update_job_id", job_id, row))
        return self.result


def make_log(received: list[tuple[str, dict]], **settings: Any) -> FlowLog:
    """Cria o diário do fluxo com um callback que guarda os eventos."""
    return FlowLog(lambda kind, data: received.append((kind, data)), FlowMasker(Store(**settings)))  # type: ignore[arg-type]


def test_planilha_em_simulacao_so_registra(capture: Capture) -> None:
    received: list[tuple[str, dict]] = []
    sheet = Sheet()
    updater = SheetUpdater(sheet, True, False, make_log(received))  # type: ignore[arg-type]
    assert updater.simulated
    assert updater.update_status("Y:\\A", "Processando", 7) is True
    assert updater.update_job_id("99999", 7) is True
    assert sheet.calls == []
    assert [data for _kind, data in received] == [
        {
            "msg": "[SIMULAÇÃO PLANILHA] Linha 7 - Caminho: 'Y:\\A' -> Status simulado para: 'Processando'",
            "level": "info",
            "complex": "row=7, path='Y:\\A', status='Processando'",
        },
        {
            "msg": "[SIMULAÇÃO PLANILHA] Linha 7 -> Job ID simulado para: '99999'",
            "level": "info",
            "complex": "row=7, job_id='99999'",
        },
    ]
    assert [item["level"] for item in capture.by_code("FLOW-SHEET-SIMULATED")] == ["INFO", "INFO"]


@pytest.mark.parametrize(("dry_run", "sheet_write"), [(False, False), (False, True), (True, True)])
def test_planilha_grava_quando_nao_e_simulacao_pura(
    dry_run: bool, sheet_write: bool, capture: Capture
) -> None:
    received: list[tuple[str, dict]] = []
    sheet = Sheet()
    updater = SheetUpdater(sheet, dry_run, sheet_write, make_log(received))  # type: ignore[arg-type]
    assert not updater.simulated
    assert updater.update_status("Y:\\A", "Concluido", 3) is True
    assert updater.update_job_id("11267", 3) is True
    assert sheet.calls == [("update_status", "Y:\\A", "Concluido", 3), ("update_job_id", "11267", 3)]
    assert received == []
    calls = [item["fields"]["call"] for item in capture.by_code("FLOW-CALL-RESULT")]
    assert calls == ["planilha.update_status", "planilha.update_job_id"]


def test_planilha_falha_vira_so_aviso(capture: Capture) -> None:
    received: list[tuple[str, dict]] = []
    updater = SheetUpdater(Sheet(False), False, False, make_log(received))  # type: ignore[arg-type]
    assert updater.update_status("Y:\\A", "Erro", 4) is False
    assert updater.update_job_id("11267", 4) is False
    assert [data for _kind, data in received] == [
        {
            "msg": "Aviso: Não foi possível atualizar o status para 'Erro' na planilha (linha 4).",
            "level": "warning",
            "complex": "row=4, path='Y:\\A'",
        },
        {
            "msg": "Aviso: Não foi possível atualizar o Job ID para '11267' na planilha (linha 4).",
            "level": "warning",
            "complex": "row=4, job_id='11267'",
        },
    ]
    assert [item["level"] for item in capture.by_code("FLOW-SHEET-WRITE-FAIL")] == ["WARNING", "WARNING"]


# ---------------------------------------------------------------- diário e máscara


def test_mascarador_tira_senhas_de_qualquer_texto() -> None:
    masker = FlowMasker(Store(p5_user="operador", p5_password=SENHA_P5, ssh_password=SENHA_SSH))  # type: ignore[arg-type]
    text = f"awsock://operador:{SENHA_P5}@203.0.113.9 | ssh={SENHA_SSH} | awsock://x:outra coisa@host fim"
    assert masker.text(text) == "awsock://operador:***@203.0.113.9 | ssh=*** | awsock://x:***@host fim"
    assert masker.text("sem segredo: Y:\\PROJETOS\\A") == "sem segredo: Y:\\PROJETOS\\A"
    config = {"ip": "203.0.113.9", "password": SENHA_P5, "ssh_password": "", "ssh_port": 22}
    assert masker.p5_config(config) == {
        "ip": "203.0.113.9",
        "password": "***",
        "ssh_password": "",
        "ssh_port": 22,
    }
    assert config["password"] == SENHA_P5  # a cópia é mascarada; o p5_config usado pelo cliente não muda


def test_mascarador_acompanha_a_senha_trocada_na_configuracao() -> None:
    store = Store(p5_password="primeira-senha")
    masker = FlowMasker(store)  # type: ignore[arg-type]
    assert masker.text("x primeira-senha y") == "x *** y"
    store.settings = Settings(p5_password="segunda-senha")
    assert masker.text("x primeira-senha segunda-senha y") == "x primeira-senha *** y"


def test_diario_registra_e_emite_log_sem_senha(capture: Capture) -> None:
    received: list[tuple[str, dict]] = []
    log = make_log(received, p5_password=SENHA_P5)
    log.legacy(f"falhou com {SENHA_P5}", f"dev {SENHA_P5}", "error", code="FLOW-SUBMIT-FAIL")
    log.extra("debug", f"novo {SENHA_P5}", f"dev {SENHA_P5}", code="FLOW-STATE")
    assert received == [("LOG", {"msg": "falhou com ***", "level": "error", "complex": "dev ***"})]
    assert [(item["level"], item["msg"], item["dev"]) for item in capture.items] == [
        ("ERROR", "falhou com ***", "dev ***"),
        ("DEBUG", "novo ***", "dev ***"),
    ]
    assert capture.items[0]["fields"] == {"legacy": True} and capture.items[1]["fields"] == {}


def test_diario_separa_fluxo_e_agendador_pelo_codigo(capture: Capture) -> None:
    log = make_log([])
    log.legacy("a", code="SCHED-WAITING")
    log.legacy("b", code="FLOW-START")
    assert [item["logger"] for item in capture.items] == ["storio.archiver.scheduler", "storio.archiver.flow"]


def test_diario_chamada_externa_registra_duracao_resultado_e_falha(capture: Capture) -> None:
    log = make_log([], p5_password=SENHA_P5)
    assert log.call("p5.algo", lambda value: (True, value), "ok") == (True, "ok")
    with pytest.raises(RuntimeError):
        log.call("p5.quebra", lambda: (_ for _ in ()).throw(RuntimeError(f"erro com {SENHA_P5}")))
    steps = capture.by_code("FLOW-CALL")
    assert [item["msg"] for item in steps] == [
        "Chamada externa: p5.algo (início)",
        "Chamada externa: p5.algo (fim)",
        "Chamada externa: p5.quebra (início)",
        "Chamada externa: p5.quebra (falhou)",
    ]
    assert "duration_ms" in steps[1]["fields"] and steps[3]["dev"] == "RuntimeError: erro com ***"
    assert capture.by_code("FLOW-CALL-RESULT")[0]["dev"] == "resultado=(True, 'ok')"


def test_resumo_de_retorno_para_o_log() -> None:
    class Table:
        """Tabela falsa com colunas e forma."""

        columns = ["a", "b"]
        shape = (3, 2)

        def __len__(self) -> int:
            """Três linhas."""
            return 3

    class Broken:
        """Objeto cujo repr falha."""

        def __repr__(self) -> str:
            """Levanta sempre."""
            raise ValueError("sem repr")

        def __str__(self) -> str:
            """Texto alternativo."""
            return "objeto quebrado"

    class Shapeless:
        """Parece tabela (tem colunas e forma), mas não tem tamanho: o resumo não pode levantar."""

        columns = 7
        shape = None

        def __repr__(self) -> str:
            """Texto fixo."""
            return "<tabela sem tamanho>"

    class Hostile:
        """Objeto cujo acesso a qualquer atributo levanta um erro que não é AttributeError."""

        def __getattr__(self, name: str) -> Any:
            """Levanta sempre."""
            raise RuntimeError("atributo proibido")

        def __str__(self) -> str:
            """Texto alternativo."""
            return "objeto hostil"

    assert describe(Table()) == "tabela com 3 linhas e 2 colunas"
    assert describe("x" * 500).endswith("...") and len(describe("x" * 500)) == 203
    assert describe(Broken()) == "objeto quebrado"
    assert describe(Shapeless()) == "<tabela sem tamanho>"
    assert describe(Hostile()) == "objeto hostil"


# ---------------------------------------------------------------- catálogo de códigos


def test_todo_codigo_usado_no_fluxo_esta_no_catalogo() -> None:
    used: set[str] = set()
    for path in PACKAGE.glob("*.py"):
        used.update(re.findall(r'"((?:FLOW|SCHED)-[A-Z0-9-]+)"', path.read_text(encoding="utf-8")))
    assert len(used) > 50
    missing = sorted(code for code in used if not codes.is_known(code))
    assert missing == []
    unused = sorted(code for code in codes.CODES if code.startswith(("FLOW-", "SCHED-")) and code not in used)
    assert unused == []
    assert list(ARCHIVE_CODES) == sorted(ARCHIVE_CODES)  # ordem alfabética, como no resto do catálogo
    assert all(codes.CODES[code] == info for code, info in ARCHIVE_CODES.items())

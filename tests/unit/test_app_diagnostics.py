"""Testes do diagnóstico de quedas: marca de sessão, falha nativa, exceção sem tratamento e sinal de vida."""

from __future__ import annotations

import json
import sys
import threading
from pathlib import Path

from services_support import capturing_logs

from storio_archiver.app import diagnostics
from storio_archiver.app.diagnostics import Diagnostics


def test_encerramento_normal_nao_deixa_marca(tmp_path: Path) -> None:
    """Abrir e fechar direito apaga a marca: a próxima abertura não acusa nada."""
    diag = Diagnostics(tmp_path, "3.0.0", "window")
    with capturing_logs() as logs:
        diag.start()
        assert (tmp_path / diagnostics.MARKER_FILE).is_file()
        diag.stop()
        assert not (tmp_path / diagnostics.MARKER_FILE).exists()
        segunda = Diagnostics(tmp_path, "3.0.0", "window")
        segunda.start()
        assert sys.excepthook is diagnostics.log_uncaught
        assert threading.excepthook is diagnostics.log_thread_uncaught
        segunda.stop()
    assert logs.by_code("APP-PREV-UNCLEAN") == []
    assert sys.excepthook is sys.__excepthook__ and not diagnostics.faulthandler.is_enabled()


def test_sessao_que_caiu_e_avisada_com_a_falha_nativa(tmp_path: Path) -> None:
    """Se a marca sobrou, a abertura seguinte avisa com a hora do último registro e a pilha da falha."""
    (tmp_path / diagnostics.CRASH_FILE).write_text("falha antiga\n", encoding="utf-8")
    diagnostics.write_marker(tmp_path, "3.0.0rc3", "window")
    with (tmp_path / diagnostics.CRASH_FILE).open("a", encoding="utf-8") as crash:
        crash.write("Windows fatal exception: access violation\nThread 0x1 (most recent call first):\n")
    linhas = [{"ts": "2026-12-11T12:56:44.793-03:00", "msg": "x"}]
    (tmp_path / diagnostics.JSONL_FILE).write_text("\n".join(json.dumps(x) for x in linhas) + "\n")
    with capturing_logs() as logs:
        assert diagnostics.report_previous_session(tmp_path) is True
    aviso = logs.by_code("APP-PREV-UNCLEAN")[0]
    assert aviso["level"] == "WARNING" and "ultimo_registro=2026-12-11T12:56:44.793-03:00" in aviso["dev"]
    assert "falha_nativa=sim" in aviso["dev"] and "versao=3.0.0rc3" in aviso["dev"]
    falha = logs.by_code("APP-PREV-CRASH")[0]
    assert "access violation" in falha["dev"] and "falha antiga" not in falha["dev"]


def test_sem_marca_nao_ha_aviso(tmp_path: Path) -> None:
    """Primeira abertura (ou marca ilegível) não acusa queda."""
    assert diagnostics.report_previous_session(tmp_path) is False
    (tmp_path / diagnostics.MARKER_FILE).write_text("{quebrado", encoding="utf-8")
    assert diagnostics.report_previous_session(tmp_path) is False


def test_excecao_numa_thread_vai_para_o_log_com_a_pilha() -> None:
    """Uma exceção que escapa de uma thread é registrada como CRITICAL, com o nome da thread e o traceback."""
    with capturing_logs() as logs:
        before = threading.excepthook
        threading.excepthook = diagnostics.log_thread_uncaught
        try:
            thread = threading.Thread(target=_quebra, name="storio-teste")
            thread.start()
            thread.join()
        finally:
            threading.excepthook = before
    item = logs.by_code("APP-UNCAUGHT")[0]
    assert item["level"] == "CRITICAL" and "thread=storio-teste" in item["dev"] and item["traceback"]


def test_sinal_de_vida_traz_threads_e_memoria() -> None:
    """O sinal de vida diz há quanto tempo o app está aberto, as threads e a memória."""
    with capturing_logs() as logs:
        diagnostics.log_alive(301.7)
    item = logs.by_code("APP-ALIVE")[0]
    assert "aberto_ha=301s" in item["dev"] and "MainThread" in item["dev"] and "memoria_mb=" in item["dev"]


def _quebra() -> None:
    """Corpo de thread que falha de propósito."""
    raise RuntimeError("quebrou de propósito")

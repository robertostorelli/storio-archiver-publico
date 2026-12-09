"""Testes da configuração viva: chaves vivas, gravação nas chaves do legado e assinantes."""

from __future__ import annotations

import configparser
import logging
import threading
from pathlib import Path

import pytest

from storio_archiver.config import store as store_mod
from storio_archiver.config.model import Settings
from storio_archiver.config.store import ConfigStore, valid_time
from storio_archiver.core.paths import AppPaths

INICIAL = (
    "# comentário do usuário\n"
    "[P5]\nip = 203.0.113.10\npassword = senha-sintetica\n\n"
    "[GoogleSheets]\nID = ID-FALSO-0000000000000000\nprocessar_Logado = false\n\n"
    "[Scheduler]\nscheduler_enabled = true\nscheduler_start = 21:00\nscheduler_end = 06:00\n"
)


def make_store(root: Path, text: str | None = INICIAL) -> ConfigStore:
    """Cria a configuração viva sobre um config.ini sintético (ou sem arquivo)."""
    if text is not None:
        (root / "config.ini").write_bytes(text.encode("utf-8"))
    paths = AppPaths(
        root, root / "logs", root, root / "config.ini", root / "ingest.log", root / ".lock", False
    )
    return ConfigStore(paths, {})


def legacy_read(root: Path) -> configparser.ConfigParser:
    """Lê o arquivo com o mesmo configparser do legado."""
    parser = configparser.ConfigParser()
    parser.read(root / "config.ini", encoding="utf-8")
    return parser


class Recorder:
    """Assinante de teste que guarda cada par (antes, depois)."""

    def __init__(self) -> None:
        """Começa sem chamadas."""
        self.calls: list[tuple[Settings, Settings]] = []

    def __call__(self, before: Settings, after: Settings) -> None:
        """Guarda a mudança recebida."""
        self.calls.append((before, after))


def broken_subscriber(before: Settings, after: Settings) -> None:
    """Assinante de teste que sempre falha."""
    raise RuntimeError("assinante quebrado")


def failing_write(path: Path, section: str, values: dict[str, str]) -> None:
    """Dublê do editor que simula disco protegido contra gravação."""
    raise PermissionError("somente leitura")


def test_abrir_nao_grava_e_current_e_barato(tmp_path: Path):
    store = make_store(tmp_path, None)
    assert store.current().config_exists is False and list(tmp_path.iterdir()) == []
    assert store.current() is store.current()
    outro = make_store(tmp_path)
    assert (tmp_path / "config.ini").read_text(
        encoding="utf-8"
    ) == INICIAL and outro.current().p5_ip == "203.0.113.10"


def test_processar_logado_vale_na_hora_e_grava_na_chave_do_legado(tmp_path: Path):
    store = make_store(tmp_path)
    antes = store.current()
    depois = store.set_processar_logado(True)
    assert antes.processar_logado is False and depois.processar_logado is True and store.current() is depois
    texto = (tmp_path / "config.ini").read_text(encoding="utf-8")
    assert texto == INICIAL.replace("processar_Logado = false", "processar_Logado = true")
    assert legacy_read(tmp_path).get("GoogleSheets", "processar_logado") == "true"


def test_agendador_grava_as_tres_chaves_e_vale_na_hora(tmp_path: Path):
    store = make_store(tmp_path)
    depois = store.set_scheduler(False, " 22:30 ", "5:45")
    assert (depois.scheduler_enabled, depois.scheduler_start, depois.scheduler_end) == (
        False,
        "22:30",
        "5:45",
    )
    legado = legacy_read(tmp_path)
    assert dict(legado.items("Scheduler")) == {
        "scheduler_enabled": "false",
        "scheduler_start": "22:30",
        "scheduler_end": "5:45",
    }
    so_liga = store.set_scheduler(True, "", None)
    assert (so_liga.scheduler_enabled, so_liga.scheduler_start, so_liga.scheduler_end) == (
        True,
        "22:30",
        "5:45",
    )


def test_secoes_e_chaves_criadas_sao_as_do_legado(tmp_path: Path):
    store = make_store(tmp_path, "")
    store.set_processar_logado(True)
    store.set_scheduler(True, "20:00", "07:00")
    store.set_debug(True)
    assert (tmp_path / "config.ini").read_text(encoding="utf-8").splitlines() == [
        "[GoogleSheets]",
        "processar_Logado = true",
        "",
        "[Scheduler]",
        "scheduler_enabled = true",
        "scheduler_start = 20:00",
        "scheduler_end = 07:00",
        "",
        "[General]",
        "debug = true",
    ]
    assert store.current().debug is True and store.current().config_exists is True


@pytest.mark.parametrize(
    "horario", ["24:00", "12:60", "2130", "21h00", "21:0", "abc", "   ", "-1:00", "21:00:00"]
)
def test_horario_invalido_levanta_erro_e_nao_muda_nada(tmp_path: Path, horario: str):
    store = make_store(tmp_path)
    antes = store.current()
    with pytest.raises(ValueError, match="Horário inválido"):
        store.set_scheduler(False, horario, "06:00")
    with pytest.raises(ValueError):
        store.set_scheduler(False, "21:00", horario)
    assert store.current() is antes and (tmp_path / "config.ini").read_text(encoding="utf-8") == INICIAL


def test_valid_time_aceita_o_formato_hh_mm():
    assert [valid_time(texto) for texto in ("00:00", "23:59", " 9:05 ", "09:05")] == [
        "00:00",
        "23:59",
        "9:05",
        "09:05",
    ]


def test_chaves_vivas_mudam_e_as_demais_ficam_como_na_abertura(tmp_path: Path):
    store = make_store(tmp_path)
    arquivo = tmp_path / "config.ini"
    arquivo.write_text(INICIAL.replace("203.0.113.10", "203.0.113.99"), encoding="utf-8")
    depois = store.set_debug(True)
    assert depois.debug is True and depois.p5_ip == "203.0.113.10" and depois.ssh_host == "203.0.113.10"
    assert "ip = 203.0.113.99" in arquivo.read_text(encoding="utf-8")  # a edição manual sobrevive no arquivo
    recarregado = store.reload()
    assert recarregado.p5_ip == "203.0.113.99" and recarregado.debug is True


def test_assinantes_recebem_antes_e_depois_e_podem_cancelar(tmp_path: Path):
    store = make_store(tmp_path)
    recorder = Recorder()
    store.subscribe(broken_subscriber)
    cancelar = store.subscribe(recorder)
    store.set_debug(True)
    store.set_debug(True)  # sem mudança: ninguém é avisado
    store.set_scheduler(False)
    assert [(a.debug, d.debug) for a, d in recorder.calls] == [(False, True), (True, True)]
    assert [(a.scheduler_enabled, d.scheduler_enabled) for a, d in recorder.calls] == [
        (True, True),
        (True, False),
    ]
    cancelar()
    cancelar()
    store.set_processar_logado(True)
    assert len(recorder.calls) == 2


def test_reload_avisa_assinantes_so_quando_algo_mudou(tmp_path: Path):
    store = make_store(tmp_path)
    recorder = Recorder()
    store.subscribe(recorder)
    store.reload()
    (tmp_path / "config.ini").write_text(INICIAL.replace("21:00", "19:00"), encoding="utf-8")
    store.reload()
    assert [(a.scheduler_start, d.scheduler_start) for a, d in recorder.calls] == [("21:00", "19:00")]


def test_falha_de_disco_mantem_o_valor_valendo_e_fica_registrada(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
):
    store = make_store(tmp_path)
    monkeypatch.setattr(store_mod, "set_ini_values", failing_write)
    with caplog.at_level(logging.ERROR, logger="storio.archiver.config"):
        depois = store.set_processar_logado(True)
    assert depois.processar_logado is True and "PermissionError" in (store.last_write_error or "")
    assert caplog.records[-1].getMessage() == "Falha ao salvar 'processar_Logado' no config.ini."
    assert caplog.records[-1].dev == "exception=PermissionError: somente leitura"
    assert (tmp_path / "config.ini").read_text(encoding="utf-8") == INICIAL
    monkeypatch.undo()
    store.set_processar_logado(True)
    assert store.last_write_error is None


def test_set_values_grava_chaves_novas_e_atualiza_so_elas(tmp_path: Path):
    store = make_store(tmp_path)
    depois = store.set_values("Web", {"web_port": "9100", "web_language": "en-US"})
    assert (depois.web_port, depois.web_language, depois.p5_ip) == (9100, "en-US", "203.0.113.10")
    assert (tmp_path / "config.ini").read_text(encoding="utf-8") == (
        INICIAL + "\n[Web]\nweb_port = 9100\nweb_language = en-US\n"
    )
    with pytest.raises(ValueError):
        store.set_values("Web", {"web_port": "1\n[X]"})
    assert store.current() is depois


def test_mensagens_de_gravacao_sao_as_do_legado(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    store = make_store(tmp_path)
    with caplog.at_level(logging.INFO, logger="storio.archiver.config"):
        store.set_processar_logado(True)
        store.set_debug(False)
        store.set_scheduler(True, "22:00", "05:00")
    mensagens = [registro.getMessage() for registro in caplog.records]
    assert "Configuração 'processar_Logado' atualizada no config.ini para True." in mensagens
    assert "Configuração 'debug' atualizada no config.ini para False." in mensagens
    assert "Configuração do Agendador salva no config.ini (Ativo: True, Janela: 22:00 às 05:00)." in mensagens
    salvas = [registro for registro in caplog.records if "no config.ini" in registro.getMessage()]
    assert len(salvas) == 3 and all(registro.dev == f"path={tmp_path / 'config.ini'}" for registro in salvas)
    assert "senha-sintetica" not in caplog.text


def toggle_many(store: ConfigStore, kind: str, times: int) -> None:
    """Alterna uma chave viva várias vezes (corpo das threads do teste de concorrência)."""
    for index in range(times):
        if kind == "debug":
            store.set_debug(index % 2 == 0)
        elif kind == "logado":
            store.set_processar_logado(index % 2 == 0)
        else:
            store.set_scheduler(index % 2 == 0, f"{index % 24:02d}:00", "06:00")


def test_gravacoes_concorrentes_nao_corrompem_o_arquivo(tmp_path: Path):
    store = make_store(tmp_path)
    threads = [
        threading.Thread(target=toggle_many, args=(store, kind, 15)) for kind in ("debug", "logado", "sched")
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    legado = legacy_read(tmp_path)
    final = store.current()
    assert legado.get("General", "debug") == str(final.debug).lower() == "true"
    assert legado.get("GoogleSheets", "processar_logado") == "true"
    assert legado.get("Scheduler", "scheduler_start") == final.scheduler_start == "14:00"
    assert legado.get("P5", "ip") == "203.0.113.10" and [p.name for p in tmp_path.iterdir()] == ["config.ini"]
    assert (tmp_path / "config.ini").read_text(encoding="utf-8").startswith("# comentário do usuário\n")


class Meddler:
    """Assinante de teste que, ao receber a primeira mudança, faz outra mudança (em outra thread ou não)."""

    def __init__(self, store: ConfigStore, in_thread: bool) -> None:
        """Guarda a configuração viva e se a segunda mudança parte de outra thread."""
        self.store = store
        self.in_thread = in_thread
        self.done = False

    def __call__(self, before: Settings, after: Settings) -> None:
        """Na primeira chamada, desliga o debug e só volta depois que essa gravação terminou."""
        if self.done:
            return
        self.done = True
        if not self.in_thread:
            self.store.set_debug(False)
            return
        other = threading.Thread(target=self.store.set_debug, args=(False,))
        other.start()
        other.join(timeout=10)
        assert not other.is_alive(), "a outra thread ficou presa esperando os assinantes"


@pytest.mark.parametrize("in_thread", [True, False])
def test_assinantes_recebem_as_mudancas_na_ordem_em_que_aconteceram(tmp_path: Path, in_thread: bool):
    store = make_store(tmp_path)
    recorder = Recorder()
    store.subscribe(Meddler(store, in_thread))
    store.subscribe(recorder)
    store.set_debug(True)
    assert [(a.debug, d.debug) for a, d in recorder.calls] == [(False, True), (True, False)]
    assert recorder.calls[-1][1] is store.current() and store.current().debug is False


def flip_many(store: ConfigStore, times: int) -> None:
    """Liga e desliga "Processar Logado" várias vezes (corpo das threads do teste de ordem)."""
    for index in range(times):
        store.set_processar_logado(index % 2 == 0)


def test_avisos_concorrentes_formam_uma_cadeia_sem_buraco(tmp_path: Path):
    store = make_store(tmp_path)
    recorder = Recorder()
    store.subscribe(recorder)
    threads = [threading.Thread(target=flip_many, args=(store, 12)) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert recorder.calls and recorder.calls[0][0].processar_logado is False
    assert all(
        antes[1] == depois[0] for antes, depois in zip(recorder.calls, recorder.calls[1:], strict=False)
    )
    assert recorder.calls[-1][1] == store.current()


def test_mudanca_e_registrada_com_antes_e_depois_mascarados(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    store = make_store(tmp_path)
    with caplog.at_level(logging.INFO, logger="storio.archiver.config"):
        store.set_values("P5", {"password": "senha-nova-sintetica"})
    mudanca = [registro for registro in caplog.records if registro.getMessage() == "Configuração alterada."][
        -1
    ]
    assert mudanca.dev == "p5_password: '***' -> '***'; ssh_password: '***' -> '***'" and not mudanca.args
    assert mudanca.code == "CONFIG-CHANGED"
    assert "sintetica" not in caplog.text + mudanca.dev

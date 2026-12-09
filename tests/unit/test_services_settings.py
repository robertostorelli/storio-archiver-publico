"""SettingsService: cada set_* grava a chave certa, vale na hora, publica SETTINGS e não vaza segredo."""

from __future__ import annotations

import configparser
import json
import threading
from pathlib import Path
from typing import Any

import pytest
from settings_service_support import (
    ID_PLANILHA,
    SENHA_P5,
    SENHA_SSH,
    FakeRuntime,
    Published,
    captured_logs,
    make_runtime,
)

from storio_archiver.config import store as store_module
from storio_archiver.services.settings_service import EVENT_TYPE, SettingsService
from storio_archiver.web.security import hash_password

HASH = "scrypt$1024$8$1$" + "ab" * 16 + "$" + "cd" * 32
OUTRO_HASH = "scrypt$1024$8$1$" + "12" * 16 + "$" + "34" * 32
CHAVES = {
    "config_exists",
    "portable",
    "p5_ip",
    "p5_volume",
    "use_ssh",
    "ssh_text",
    "spreadsheet_page",
    "spreadsheet_id",
    "processar_logado",
    "scheduler_enabled",
    "scheduler_start",
    "scheduler_end",
    "debug",
    "language",
    "ui_scale",
    "port",
    "lan_access",
    "lan_allow_control",
    "password_set",
    "https",
    "https_ready",
    "https_fingerprint",
    "lan_addresses",
    "log_levels",
    "log_revert",
    "write_failed",
}


def montar(tmp_path: Path, **options: Any) -> tuple[FakeRuntime, SettingsService, Published]:
    """Monta runtime, serviço (já assinando o ConfigStore) e o coletor de eventos."""
    runtime = make_runtime(tmp_path, **options)
    service = SettingsService(runtime, addresses=lambda: ["192.168.50.10"])
    service.attach()
    return runtime, service, Published(runtime.bus)


def ini(runtime: FakeRuntime) -> configparser.ConfigParser:
    """Lê o config.ini do teste do disco, com as seções."""
    parser = configparser.ConfigParser()
    parser.read(runtime.paths.config_file, encoding="utf-8")
    return parser


def carimbo(runtime: FakeRuntime) -> tuple[int, bytes]:
    """Devolve a data de modificação e o conteúdo do config.ini (para provar que não foi tocado)."""
    path = runtime.paths.config_file
    return path.stat().st_mtime_ns, path.read_bytes()


def quebrar_disco(monkeypatch: pytest.MonkeyPatch) -> None:
    """Faz toda gravação do config.ini falhar, como um disco cheio ou sem permissão."""

    def falha(*args: Any, **kwargs: Any) -> None:
        raise PermissionError("disco somente leitura em /caminho/secreto/config.ini")

    monkeypatch.setattr(store_module, "set_ini_values", falha)


def test_retrato_das_configuracoes(tmp_path: Path) -> None:
    runtime, service, _events = montar(tmp_path)
    snap = service.snapshot()
    assert set(snap) == CHAVES
    assert snap == {
        "config_exists": True,
        "portable": False,
        "p5_ip": "192.0.2.1",
        "p5_volume": "/Volumes/acervo",
        "use_ssh": False,
        "ssh_text": "Inativa (Local / AWSock)",
        "spreadsheet_page": "Aba de teste",
        "spreadsheet_id": "ID-F***",
        "processar_logado": False,
        "scheduler_enabled": False,
        "scheduler_start": "21:00",
        "scheduler_end": "06:00",
        "debug": False,
        "language": "pt-BR",
        "ui_scale": 100,
        "port": 8765,
        "lan_access": False,
        "lan_allow_control": False,
        "password_set": False,
        "https": False,
        "https_ready": False,
        "https_fingerprint": "",
        "lan_addresses": ["192.168.50.10"],
        "log_levels": {"ingest": "DEBUG", "jsonl": "DEBUG", "transcript": "DEBUG", "screen": "DEBUG"},
        "log_revert": {},
        "write_failed": False,
    }
    json.dumps(snap)


def test_retrato_com_ssh_e_sem_config(tmp_path: Path) -> None:
    com = tmp_path / "ssh"
    com.mkdir()
    _runtime, service, _events = montar(com, ssh=True)
    assert service.snapshot()["use_ssh"] is True
    assert service.snapshot()["ssh_text"] == "Ativa (fita@192.0.2.9)"
    sem = tmp_path / "sem"
    sem.mkdir()
    _runtime, vazio, _events = montar(sem, config=False)
    snap = vazio.snapshot()
    assert snap["config_exists"] is False and snap["spreadsheet_id"] == "" and set(snap) == CHAVES


def test_retrato_sem_segredo_nem_caminho(tmp_path: Path) -> None:
    runtime, service, events = montar(tmp_path)
    assert service.set_password_hash(HASH, "janela") == "saved"
    text = json.dumps([service.snapshot(), *events.settings()], ensure_ascii=False)
    for segredo in (HASH, "ab" * 16, SENHA_P5, SENHA_SSH, ID_PLANILHA, str(tmp_path), "config.ini"):
        assert segredo not in text, segredo
    assert service.snapshot()["password_set"] is True and events.settings()[-1]["password_set"] is True


def test_processar_logado_com_a_mensagem_do_legado(tmp_path: Path) -> None:
    runtime, service, events = montar(tmp_path)
    with captured_logs() as logs:
        assert service.set_processar_logado(True, "janela") == "saved"
        assert runtime.store.current().processar_logado is True  # vale na hora
        assert ini(runtime)["GoogleSheets"]["processar_Logado"] == "true"
        assert service.set_processar_logado(True) == "unchanged"
        assert service.set_processar_logado(False, "rede 192.168.50.77") == "saved"
    assert logs.messages("SVC-CONFIG-NOTE") == [
        "[CONFIG] Opção 'Processar Logado' alterada para: True. "
        "Status considerados: 'Processar', 'AutoLogagem' e 'Logado'.",
        "[CONFIG] Opção 'Processar Logado' alterada para: False. "
        "Status considerados: 'Processar' e 'AutoLogagem'.",
    ]
    notes = logs.of("SVC-CONFIG-NOTE")
    assert {record.name for record in notes} == {"storio.archiver.ui"}
    assert {record.levelname for record in notes} == {"INFO"}
    assert [snap["processar_logado"] for snap in events.settings()] == [True, False]
    assert ini(runtime)["GoogleSheets"]["processar_Logado"] == "false"


def test_agendador_liga_e_desliga_com_a_mensagem_do_legado(tmp_path: Path) -> None:
    runtime, service, events = montar(tmp_path)
    with captured_logs() as logs:
        assert service.set_scheduler_enabled(True, "janela") == "saved"
        assert runtime.store.current().scheduler_enabled is True
        assert ini(runtime)["Scheduler"]["scheduler_enabled"] == "true"
        assert service.set_scheduler_enabled(True) == "unchanged"
        assert service.set_scheduler_enabled(False) == "saved"
    assert logs.messages("SVC-CONFIG-NOTE") == [
        "[CONFIG] Agendador Ativado. Janela: 21:00 às 06:00.",
        "[CONFIG] Agendador Desativado. Janela: 21:00 às 06:00.",
    ]
    assert [snap["scheduler_enabled"] for snap in events.settings()] == [True, False]
    assert (ini(runtime)["Scheduler"]["scheduler_start"], ini(runtime)["Scheduler"]["scheduler_end"]) == (
        "21:00",
        "06:00",
    )


def test_salvar_horario_valido_invalido_e_sem_mudanca(tmp_path: Path) -> None:
    runtime, service, events = montar(tmp_path)
    with captured_logs() as logs:
        assert service.save_scheduler(True, " 22:30 ", "05:15", "janela") == "saved"
        current = runtime.store.current()
        assert (current.scheduler_enabled, current.scheduler_start, current.scheduler_end) == (
            True,
            "22:30",
            "05:15",
        )
        section = ini(runtime)["Scheduler"]
        assert (section["scheduler_enabled"], section["scheduler_start"], section["scheduler_end"]) == (
            "true",
            "22:30",
            "05:15",
        )
        before = carimbo(runtime)
        assert service.save_scheduler(True, "22:30", "05:15") == "unchanged"
        for start, end in (
            ("", "05:00"),
            ("22:00", "  "),
            ("25:00", "05:00"),
            ("22:00", "5h"),
            ("22:60", "1:00"),
        ):
            assert service.save_scheduler(True, start, end) == "invalid", (start, end)
        assert carimbo(runtime) == before  # nada foi gravado
        assert runtime.store.current().scheduler_start == "22:30"
    assert logs.messages("SVC-CONFIG-NOTE") == [
        "[CONFIG] Horário do Agendador salvo no config.ini: 22:30 às 05:15 (Ativo: True)."
    ]
    invalid = logs.of("SVC-CONFIG-INVALID")
    assert [r.getMessage() for r in invalid] == ["[CONFIG] Horário inválido fornecido para o agendador."] * 5
    assert {r.levelname for r in invalid} == {"WARNING"} and {r.name for r in invalid} == {
        "storio.archiver.ui"
    }
    assert len(events.settings()) == 1  # uma gravação por mudança


def test_salvar_horario_ao_iniciar_sem_mensagens(tmp_path: Path) -> None:
    runtime, service, _events = montar(tmp_path)
    before = carimbo(runtime)
    with captured_logs() as logs:
        assert service.save_times_on_start(False, "21:00", "06:00") == "unchanged"
        assert service.save_times_on_start(True, "", "06:00") == "unchanged"  # campo vazio é pulado
        assert service.save_times_on_start(True, "23:00", " ") == "unchanged"
        assert service.save_times_on_start(True, "9h", "06:00") == "invalid"  # não grava; o início segue
        assert carimbo(runtime) == before
        assert service.save_times_on_start(True, "20:00", "07:00") == "saved"
    current = runtime.store.current()
    assert (current.scheduler_enabled, current.scheduler_start, current.scheduler_end) == (
        True,
        "20:00",
        "07:00",
    )
    assert logs.messages("SVC-CONFIG-NOTE") == [] and logs.messages("SVC-CONFIG-INVALID") == []


def test_debug_idioma_e_tamanho(tmp_path: Path) -> None:
    runtime, service, events = montar(tmp_path)
    assert service.set_debug(True, "janela") == "saved" and runtime.store.current().debug is True
    assert ini(runtime)["General"]["debug"] == "true" and service.set_debug(True) == "unchanged"
    assert service.set_language("en-US") == "saved" and runtime.store.current().web_language == "en-US"
    assert ini(runtime)["Web"]["web_language"] == "en-US"
    assert service.set_language("en-US") == "unchanged"
    for errado in ("fr-FR", "", "pt-br", None):
        assert service.set_language(errado) == "invalid"  # type: ignore[arg-type]
    assert service.set_ui_scale(130) == "saved" and runtime.store.current().web_ui_scale == 130
    assert ini(runtime)["Web"]["web_ui_scale"] == "130" and service.set_ui_scale(130) == "unchanged"
    for errado in (110, 0, "130", True, None, 1.5):
        assert service.set_ui_scale(errado) == "invalid"  # type: ignore[arg-type]
    assert runtime.store.current().web_ui_scale == 130
    assert [(s["debug"], s["language"], s["ui_scale"]) for s in events.settings()] == [
        (True, "pt-BR", 100),
        (True, "en-US", 100),
        (True, "en-US", 130),
    ]


def test_ligar_a_rede_sem_senha_e_recusado(tmp_path: Path) -> None:
    runtime, service, events = montar(tmp_path)
    before = carimbo(runtime)
    assert service.set_lan(True, False) == "invalid" and service.set_lan(True, True) == "invalid"
    assert carimbo(runtime) == before and events.settings() == []
    assert service.set_lan(False, True, "janela") == "saved"  # controle sem acesso é gravado como está
    web = ini(runtime)["Web"]
    assert (web["web_lan_access"], web["web_lan_allow_control"]) == ("false", "true")
    assert service.set_password_hash(HASH) == "saved"
    assert service.set_lan(True, True) == "saved" and service.set_lan(True, True) == "unchanged"
    current = runtime.store.current()
    assert (current.web_lan_access, current.web_lan_allow_control) == (True, True)
    assert ini(runtime)["Web"]["web_lan_access"] == "true"
    assert service.set_lan(False, False) == "saved"  # desligar não exige nada


def test_enderecos_sao_recalculados_so_ao_ligar_e_mexer_na_rede(tmp_path: Path) -> None:
    runtime = make_runtime(tmp_path)
    calls: list[int] = []
    answers = [["192.168.50.10"], ["10.0.0.4"], ["10.0.0.5"]]

    service = SettingsService(runtime, addresses=Contador(calls, answers))
    assert service.snapshot()["lan_addresses"] == [] and calls == []  # nada no __init__ nem no retrato
    service.attach()
    for _ in range(5):
        assert service.snapshot()["lan_addresses"] == ["192.168.50.10"]
    assert len(calls) == 1
    service.set_lan(False, True)
    assert service.snapshot()["lan_addresses"] == ["10.0.0.4"]
    service.set_https(True)
    assert service.snapshot()["lan_addresses"] == ["10.0.0.5"] and len(calls) == 3
    service.set_debug(True)
    assert len(calls) == 3
    falho = SettingsService(runtime, addresses=Contador([], []))
    falho.attach()
    assert falho.snapshot()["lan_addresses"] == []  # quem lista os endereços falhou: lista vazia
    falho.detach()
    service.detach()


class Contador:
    """Lista de endereços roteirizada, que conta quantas vezes foi consultada."""

    def __init__(self, calls: list[int], answers: list[list[str]]) -> None:
        """Guarda as respostas, uma por chamada."""
        self.calls, self.answers = calls, answers

    def __call__(self) -> list[str]:
        """Devolve a próxima resposta; sem resposta, levanta."""
        self.calls.append(1)
        return self.answers[len(self.calls) - 1]


def test_senha_chega_como_hash_e_formato_estranho_e_recusado(tmp_path: Path) -> None:
    runtime, service, events = montar(tmp_path)
    with captured_logs() as logs:
        ruins = ("", "senha em claro", "scrypt$1024$8$1$zz$cd", "bcrypt$1$1$1$ab$cd", "scrypt$1$1$1$ab")
        for ruim in (*ruins, HASH + "\n", HASH + "$x", None, "scrypt$a$8$1$ab$cd", "scrypt$1$8$1$$cd"):
            assert service.set_password_hash(ruim) == "invalid", ruim  # type: ignore[arg-type]
        assert runtime.store.current().web_password_hash == "" and events.settings() == []
        assert service.clear_password() == "unchanged"
        assert service.set_password_hash(HASH, "janela") == "saved"
        assert runtime.store.current().web_password_hash == HASH
        assert ini(runtime)["Web"]["web_password_hash"] == HASH
        assert service.set_password_hash(HASH) == "unchanged"
        assert service.set_password_hash(OUTRO_HASH) == "saved"
        assert service.clear_password("janela") == "saved"
    assert runtime.store.current().web_password_hash == "" and ini(runtime)["Web"]["web_password_hash"] == ""
    assert logs.messages("SVC-CONFIG-PASSWORD") == [
        "Senha de acesso pela rede criada.",
        "Senha de acesso pela rede trocada.",
        "Senha de acesso pela rede removida.",
    ]
    text = logs.everything()
    assert HASH not in text and OUTRO_HASH not in text and "ab" * 16 not in text
    assert [snap["password_set"] for snap in events.settings()] == [True, True, False][
        -len(events.settings()) :
    ]


def test_hash_de_verdade_da_web_e_aceito(tmp_path: Path) -> None:
    _runtime, service, _events = montar(tmp_path)
    assert service.set_password_hash(hash_password("senha-sintetica-de-teste", n=2**10)) == "saved"


def test_limpar_a_senha_nao_mexe_em_mais_nada(tmp_path: Path) -> None:
    runtime, service, _events = montar(tmp_path)
    service.set_password_hash(HASH)
    service.set_lan(True, True)
    service.set_https(True)
    assert service.clear_password() == "saved"
    current = runtime.store.current()
    assert (current.web_lan_access, current.web_lan_allow_control, current.web_https) == (True, True, True)


def test_https_e_certificado(tmp_path: Path) -> None:
    runtime, service, events = montar(tmp_path)
    assert service.tls_files() is None  # tudo desligado
    assert service.set_https(True, "janela") == "saved" and service.set_https(True) == "unchanged"
    assert ini(runtime)["Web"]["web_https"] == "true"
    assert service.tls_files() is None and not (tmp_path / "tls").exists()  # HTTPS ligado, rede desligada
    service.set_password_hash(HASH)
    service.set_lan(True, False)
    assert service.snapshot()["https_ready"] is False
    files = service.tls_files()
    assert files is not None and files.certfile.parent == tmp_path / "tls" and files.keyfile.is_file()
    snap = service.snapshot()
    assert snap["https_ready"] is True and snap["https_fingerprint"] == files.fingerprint
    assert events.settings()[-1]["https_fingerprint"] == files.fingerprint  # publicado ao gerar
    count = len(events.settings())
    assert service.tls_files() == files and len(events.settings()) == count  # reaproveita, sem evento
    outro = SettingsService(runtime, addresses=lambda: ["192.168.50.10"])
    outro.attach()
    assert outro.snapshot()["https_fingerprint"] == files.fingerprint  # lido do disco ao ligar
    outro.detach()
    service.set_https(False)
    assert service.tls_files() is None


def test_falha_no_certificado_fecha_a_rede_e_fica_no_log(tmp_path: Path) -> None:
    runtime, service, _events = montar(tmp_path)
    service.set_password_hash(HASH)
    service.set_lan(True, False)
    service.set_https(True)
    (tmp_path / "tls").write_text("um arquivo no lugar da pasta", encoding="utf-8")
    with captured_logs() as logs:
        assert service.tls_files() is None
    assert logs.codes() == ["SVC-TLS-FAIL"] and logs.of("SVC-TLS-FAIL")[0].levelname == "ERROR"
    assert service.snapshot()["https_ready"] is False


def test_niveis_de_log(tmp_path: Path) -> None:
    runtime, service, events = montar(tmp_path)
    assert service.set_log_level("ingest", "info", origin="janela") == "saved"  # caixa não importa
    assert runtime.logging.changes == [("ingest", "INFO")]
    assert not ini(runtime).has_section("Log")  # sem guardar, o config.ini não muda
    assert events.settings()[-1]["log_levels"]["ingest"] == "INFO"  # publicado mesmo sem passar pelo store
    assert service.set_log_level("ingest", "INFO") == "unchanged"
    assert service.set_log_level("ingest", "INFO", persist=True) == "saved"  # só faltava guardar
    assert ini(runtime)["Log"]["log_level_ingest"] == "INFO" and runtime.logging.changes == [
        ("ingest", "INFO")
    ]
    assert service.set_log_level("ingest", "INFO", persist=True) == "unchanged"
    assert service.set_log_level("jsonl", "WARNING", persist=True) == "saved"
    assert service.set_log_level("transcript", "ERROR", persist=True) == "saved"
    assert dict(ini(runtime)["Log"]) == {
        "log_level_ingest": "INFO",
        "log_level_jsonl": "WARNING",
        "log_level_transcript": "ERROR",
    }
    assert service.set_log_level("screen", "SUCCESS", persist=True) == "saved"  # a tela não tem chave
    assert "log_level_screen" not in ini(runtime)["Log"]
    assert service.snapshot()["log_levels"] == {
        "ingest": "INFO",
        "jsonl": "WARNING",
        "transcript": "ERROR",
        "screen": "SUCCESS",
    }


def test_nivel_volta_ao_padrao_no_prazo(tmp_path: Path) -> None:
    runtime, service, events = montar(tmp_path, extra="\n[Log]\nlog_level_ingest = WARNING\n")
    assert service.set_log_level("ingest", "INFO", revert_minutes=15) == "saved"
    assert service.set_log_level("screen", "ERROR", revert_minutes=60) == "saved"
    revert = service.snapshot()["log_revert"]
    assert revert == {"ingest": "2026-11-28T21:15:05", "screen": "2026-11-28T22:00:05"}
    with captured_logs() as logs:
        runtime.clock.advance(14 * 60)
        runtime.bus.publish("TICK", {}, "tick")
        assert runtime.logging.current["ingest"] == "INFO"  # ainda não venceu
        runtime.clock.advance(60)
        runtime.bus.publish("TICK", {}, "tick")
    assert runtime.logging.current["ingest"] == "WARNING", "volta ao nível do config.ini"
    assert runtime.logging.current["screen"] == "ERROR"
    assert list(service.snapshot()["log_revert"]) == ["screen"]
    assert logs.messages("SVC-CONFIG-LOG-REVERT") == ["O nível do log voltou ao padrão."]
    assert events.settings()[-1]["log_levels"]["ingest"] == "WARNING", "publicado depois de voltar"
    runtime.clock.advance(3600)
    runtime.bus.publish("NADA", {})  # só o TICK interessa
    assert runtime.logging.current["screen"] == "ERROR"
    service.detach()
    runtime.bus.publish("TICK", {}, "tick")  # sem assinatura, nada volta
    assert runtime.logging.current["screen"] == "ERROR"


def test_guardar_vence_a_duracao(tmp_path: Path) -> None:
    runtime, service, _events = montar(tmp_path)
    assert service.set_log_level("ingest", "INFO", revert_minutes=15) == "saved"
    assert service.snapshot()["log_revert"] != {}
    assert service.set_log_level("ingest", "INFO", persist=True, revert_minutes=15) == "saved"
    assert service.snapshot()["log_revert"] == {}, "gravar no config.ini é para sempre"
    runtime.clock.advance(3600)
    runtime.bus.publish("TICK", {}, "tick")
    assert runtime.logging.current["ingest"] == "INFO"


def test_voltar_ao_padrao_agora(tmp_path: Path) -> None:
    runtime, service, events = montar(tmp_path)
    assert service.set_log_level("jsonl", "ERROR", revert_minutes=240) == "saved"
    assert service.reset_log_level("jsonl", "janela") == "saved"
    assert runtime.logging.current["jsonl"] == "DEBUG" and service.snapshot()["log_revert"] == {}
    assert events.settings()[-1]["log_levels"]["jsonl"] == "DEBUG"
    assert service.reset_log_level("jsonl") == "unchanged"
    assert service.reset_log_level("console") == "invalid"
    assert service.reset_log_level("") == "invalid"


def test_nivel_ou_destino_fora_da_lista_e_trace_sem_debug(tmp_path: Path) -> None:
    runtime, service, events = montar(tmp_path)
    for destino, nivel in (
        ("console", "INFO"),
        ("", "INFO"),
        ("ingest", "BARULHO"),
        ("ingest", ""),
        ("x", "y"),
    ):
        assert service.set_log_level(destino, nivel, persist=True) == "invalid", (destino, nivel)
    assert service.set_log_level("ingest", "TRACE") == "invalid"  # TRACE só com debug
    assert service.set_log_level("ingest", "trace", persist=True) == "invalid"
    assert runtime.logging.changes == [] and events.settings() == []
    service.set_debug(True)
    assert service.set_log_level("ingest", "TRACE", persist=True) == "saved"
    assert (
        runtime.logging.changes == [("ingest", "TRACE")]
        and ini(runtime)["Log"]["log_level_ingest"] == "TRACE"
    )
    del runtime.logging.current["screen"]  # destino desligado nesta execução (sem barramento)
    assert service.set_log_level("screen", "INFO") == "invalid"


def test_sem_mudanca_nao_toca_no_arquivo_nem_registra(tmp_path: Path) -> None:
    runtime, service, events = montar(tmp_path)
    service.set_password_hash(HASH)
    before, count = carimbo(runtime), len(events.settings())
    with captured_logs() as logs:
        assert service.set_processar_logado(False) == "unchanged"
        assert service.set_scheduler_enabled(False) == "unchanged"
        assert service.save_scheduler(False, "21:00", "06:00") == "unchanged"
        assert service.save_times_on_start(False, "21:00", "06:00") == "unchanged"
        assert service.set_debug(False) == "unchanged"
        assert service.set_language("pt-BR") == "unchanged"
        assert service.set_ui_scale(100) == "unchanged"
        assert service.set_lan(False, False) == "unchanged"
        assert service.set_password_hash(HASH) == "unchanged"
        assert service.set_https(False) == "unchanged"
        assert service.set_log_level("ingest", "DEBUG", persist=True) == "unchanged"
    assert carimbo(runtime) == before  # a data de modificação e os bytes não mudaram
    assert logs.records == [] and len(events.settings()) == count


def test_sem_config_nada_e_gravado(tmp_path: Path) -> None:
    runtime, service, events = montar(tmp_path, config=False)
    assert service.set_processar_logado(True) == "no_config"
    assert service.set_scheduler_enabled(False) == "no_config"
    assert service.save_scheduler(False, "22:00", "05:00") == "no_config"
    assert service.save_times_on_start(False, "22:00", "05:00") == "no_config"
    assert service.set_debug(True) == "no_config"
    assert service.set_language("en-US") == "no_config"
    assert service.set_ui_scale(130) == "no_config"
    assert service.set_lan(False, True) == "no_config"
    assert service.set_lan(True, True) == "no_config"  # sem config.ini, o aviso é o de config ausente
    assert service.set_password_hash(HASH) == "no_config"
    assert service.set_https(True) == "no_config"
    assert service.set_log_level("ingest", "INFO", persist=True) == "no_config"
    assert runtime.logging.changes == []  # com guardar pedido e sem config.ini, nada muda
    assert service.save_scheduler(False, "", "05:00") == "invalid"  # valor ruim continua sendo valor ruim
    assert service.set_language("xx") == "invalid"
    assert not runtime.paths.config_file.exists() and events.settings() == []
    assert runtime.store.current().processar_logado is False and runtime.store.current().debug is False
    assert service.set_log_level("ingest", "INFO") == "saved"  # sem guardar, vale ao vivo
    assert runtime.logging.changes == [("ingest", "INFO")] and not runtime.paths.config_file.exists()


def test_gravacao_que_falha_vale_na_memoria(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    runtime, service, events = montar(tmp_path)
    before = carimbo(runtime)
    quebrar_disco(monkeypatch)
    with captured_logs() as logs:
        assert service.set_processar_logado(True) == "write_failed"
        assert runtime.store.last_write_error and service.snapshot()["write_failed"] is True
        assert service.set_scheduler_enabled(True) == "write_failed"
        assert service.save_scheduler(True, "22:00", "05:00") == "write_failed"
        assert service.set_debug(True) == "write_failed"
        assert service.set_language("en-US") == "write_failed"
        assert service.set_password_hash(HASH) == "write_failed"
        assert service.set_log_level("jsonl", "INFO", persist=True) == "write_failed"
    current = runtime.store.current()
    assert (current.processar_logado, current.scheduler_start, current.debug, current.web_language) == (
        True,
        "22:00",
        True,
        "en-US",
    )
    assert carimbo(runtime) == before and events.settings()[-1]["write_failed"] is True
    assert "/caminho/secreto" not in json.dumps(events.settings())  # o texto do erro fica só no log
    assert "/caminho/secreto" in logs.everything()
    assert len(logs.messages("SVC-CONFIG-NOTE")) == 3  # as linhas do legado saem mesmo assim
    monkeypatch.undo()
    assert service.set_ui_scale(115) == "saved" and service.snapshot()["write_failed"] is False


def test_settings_publicado_a_cada_mudanca_com_o_retrato_inteiro(tmp_path: Path) -> None:
    runtime, service, events = montar(tmp_path)
    assert EVENT_TYPE == "SETTINGS"
    service.set_processar_logado(True)
    service.set_ui_scale(150)
    runtime.store.set_debug(True)  # mudança que não veio do serviço também publica
    service.publish()
    published = [event for event in events.events if event.type == "SETTINGS"]
    assert len(published) == 4 and {event.topic for event in published} == {"state"}
    assert all(
        set(event.data) == {"settings"} and set(event.data["settings"]) == CHAVES for event in published
    )
    assert published[-1].data["settings"] == service.snapshot()
    service.attach()  # duas vezes não duplica a assinatura
    service.set_ui_scale(90)
    assert len(events.settings()) == 5
    service.detach()
    service.detach()
    service.set_ui_scale(100)
    assert len(events.settings()) == 5  # depois de soltar, só o publish() manual


def test_publicar_nunca_levanta(tmp_path: Path) -> None:
    runtime, service, _events = montar(tmp_path)
    runtime.logging.levels = None  # type: ignore[assignment]  # o retrato quebra
    with captured_logs() as logs:
        service.publish()
    assert logs.codes() == ["SVC-CONFIG-PUBLISH-FAIL"]


def test_abrir_a_pasta_de_dados(tmp_path: Path) -> None:
    runtime = make_runtime(tmp_path)
    opened: list[Path] = []
    service = SettingsService(runtime, opener=opened.append, addresses=list)
    assert service.open_data_folder("janela") == "ok" and opened == [tmp_path]
    assert not runtime.paths.config_file.read_bytes() == b""

    falho = SettingsService(runtime, opener=Recusa(), addresses=list)
    with captured_logs() as logs:
        assert falho.open_data_folder("janela") == "invalid"
    assert logs.codes() == ["SVC-CONFIG-OPEN-FAIL"] and logs.records[0].levelname == "WARNING"


class Recusa:
    """Abridor de pasta que falha, como um sistema sem gerenciador de arquivos."""

    def __call__(self, path: Path) -> None:
        """Sempre levanta."""
        raise OSError("xdg-open não encontrado")


def test_mudancas_simultaneas_gravam_tudo(tmp_path: Path) -> None:
    runtime, service, _events = montar(tmp_path)
    barrier = threading.Barrier(6)
    results: list[str] = []

    workers = [
        threading.Thread(target=Disparo(barrier, results, service.set_ui_scale, 150)),
        threading.Thread(target=Disparo(barrier, results, service.set_ui_scale, 150)),
        threading.Thread(target=Disparo(barrier, results, service.set_language, "en-US")),
        threading.Thread(target=Disparo(barrier, results, service.set_debug, True)),
        threading.Thread(target=Disparo(barrier, results, service.set_debug, True)),
        threading.Thread(target=Disparo(barrier, results, service.set_processar_logado, True)),
    ]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(10)
    assert sorted(results) == ["saved"] * 4 + ["unchanged"] * 2  # cada valor é gravado uma vez só
    parser = ini(runtime)
    assert parser["Web"]["web_ui_scale"] == "150" and parser["Web"]["web_language"] == "en-US"
    assert parser["General"]["debug"] == "true" and parser["GoogleSheets"]["processar_Logado"] == "true"


class Disparo:
    """Chama uma ação do serviço depois que todas as threads estiverem prontas."""

    def __init__(self, barrier: threading.Barrier, results: list[str], action: Any, value: Any) -> None:
        """Guarda a barreira, a lista de resultados e a chamada."""
        self.barrier, self.results, self.action, self.value = barrier, results, action, value

    def __call__(self) -> None:
        """Espera a barreira e chama."""
        self.barrier.wait(10)
        self.results.append(self.action(self.value))

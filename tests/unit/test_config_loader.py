"""Testes do carregador: leitura plana, padrões encadeados, chaves novas, .env e nada gravado."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest

from storio_archiver.config.loader import (
    load_dotenv_into,
    load_settings,
    parse_bool,
    parse_ini_flat,
    settings_from_flat,
)
from storio_archiver.config.model import Settings
from storio_archiver.core.paths import AppPaths


def make_paths(root: Path) -> AppPaths:
    """Monta caminhos de teste com a pasta de dados em `root`."""
    return AppPaths(
        root, root / "logs", root, root / "config.ini", root / "ingest.log", root / ".lock", False
    )


def write_ini(root: Path, text: str) -> AppPaths:
    """Grava um config.ini sintético e devolve os caminhos."""
    (root / "config.ini").write_bytes(text.encode("utf-8"))
    return make_paths(root)


def test_parse_bool_como_o_legado():
    assert all(parse_bool(text) for text in ("true", "TRUE", "1", "yes", "Yes"))
    assert not any(parse_bool(text) for text in ("", "on", "sim", "0", "false", " true "))
    assert parse_bool("ON", ("on",)) and not parse_bool("on")


def test_leitura_plana_ultima_vence_e_chaves_em_minusculas(tmp_path: Path):
    paths = write_ini(
        tmp_path, "[A]\nID = um\nPage = Aba\nprocessar_Logado = yes\nIP = 203.0.113.1\n[B]\nid = dois\n"
    )
    assert parse_ini_flat(paths.config_file) == {
        "id": "dois",
        "page": "Aba",
        "processar_logado": "yes",
        "ip": "203.0.113.1",
    }


def test_arquivo_ausente_usa_padroes_e_nao_cria_nada(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    with caplog.at_level(logging.WARNING, logger="storio.archiver.config"):
        settings = load_settings(make_paths(tmp_path), {})
    assert settings == Settings() and settings.config_exists is False
    assert (
        settings.spreadsheet_id == ""
        and settings.ssh_use_awsock is True
        and settings.scheduler_enabled is True
    )
    assert list(tmp_path.iterdir()) == []
    assert "não foi encontrado" in caplog.text


def test_padroes_encadeados_do_ssh(tmp_path: Path):
    paths = write_ini(tmp_path, "[P5]\nip = 203.0.113.2\nuser = ana\npassword = senha-sintetica\n")
    settings = load_settings(paths, {})
    assert (settings.ssh_host, settings.ssh_user, settings.ssh_password) == (
        "203.0.113.2",
        "ana",
        "senha-sintetica",
    )
    assert settings.ssh_port == 22 and settings.config_exists is True
    vazio = load_settings(write_ini(tmp_path, "[P5]\nip = 203.0.113.2\nssh_host =\nssh_use_awsock =\n"), {})
    assert vazio.ssh_host == "" and vazio.ssh_use_awsock is False


def test_agendador_aceita_on_e_tira_espacos(tmp_path: Path):
    paths = write_ini(
        tmp_path, "[S]\nscheduler_enabled = On\nscheduler_start = 22:00\ndebug = on\nuse_ssh = on\n"
    )
    settings = load_settings(paths, {})
    assert settings.scheduler_enabled is True and settings.scheduler_start == "22:00"
    assert settings.debug is False and settings.use_ssh is False


@pytest.mark.parametrize("valor", ["", "abc", "22.5"])
def test_ssh_port_invalido_cai_no_padrao_com_aviso(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, valor: str
):
    with caplog.at_level(logging.WARNING, logger="storio.archiver.config"):
        settings = load_settings(write_ini(tmp_path, f"[P5]\nssh_port = {valor}\n"), {})
    assert settings.ssh_port == 22 and "ssh_port" in caplog.text
    assert caplog.records[-1].code == "CONFIG-INVALID" and not caplog.records[-1].args


def test_float_do_ambiente_invalido_cai_no_padrao(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    env = {"LTO_WRITE_SPEED_MB": "x", "LTO_FILE_OVERHEAD": "0.2", "NSDCHAT_PATH": "/opt/nsdchat"}
    with caplog.at_level(logging.WARNING, logger="storio.archiver.config"):
        settings = load_settings(make_paths(tmp_path), env)
    assert (settings.lto_write_speed_mb, settings.lto_file_overhead) == (120.0, 0.2)
    assert settings.env_nsdchat_path == "/opt/nsdchat" and "LTO_WRITE_SPEED_MB" in caplog.text


def test_porcento_solto_e_lido_literal_sem_expor_o_valor(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    paths = write_ini(
        tmp_path, "[P5]\npassword = abc%def\nuser = 50%%\nssh_host = %(ip)s\nip = 203.0.113.3\n"
    )
    with caplog.at_level(logging.WARNING, logger="storio.archiver.config"):
        settings = load_settings(paths, {})
    assert (settings.p5_password, settings.p5_user, settings.ssh_host) == ("abc%def", "50%", "203.0.113.3")
    assert "password" in caplog.text and "abc%def" not in caplog.text


def test_arquivo_invalido_vira_padroes_com_erro(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    paths = write_ini(tmp_path, "[P5]\nip = 203.0.113.4\nip = 203.0.113.5\n")
    with caplog.at_level(logging.ERROR, logger="storio.archiver.config"):
        settings = load_settings(paths, {})
    assert settings.p5_ip == "192.168.1.11" and settings.config_exists is True
    assert "Falha ao processar arquivo config.ini." in caplog.text
    assert "exception=DuplicateOptionError (linha 3)" in caplog.records[-1].dev


def test_erro_de_leitura_nao_copia_a_linha_que_pode_ter_senha(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
):
    paths = write_ini(tmp_path, "password = senha-sintetica-9\n[P5]\nip = 203.0.113.4\n")
    with caplog.at_level(logging.DEBUG, logger="storio.archiver.config"):
        assert parse_ini_flat(paths.config_file) == {}
    registro = caplog.records[-1]
    assert registro.dev.endswith("exception=MissingSectionHeaderError (linha 1)")
    assert "senha-sintetica-9" not in registro.getMessage() + registro.dev


def test_mensagens_de_leitura_sao_as_do_legado(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    paths = write_ini(tmp_path, "[P5]\nip = 203.0.113.4\n[GoogleSheets]\nID = ID-FALSO\n")
    with caplog.at_level(logging.DEBUG, logger="storio.archiver.config"):
        parse_ini_flat(paths.config_file)
        parse_ini_flat(tmp_path / "nao-existe.ini")
    lido, ausente = caplog.records[-2:]
    assert (lido.levelname, lido.getMessage()) == ("INFO", "Arquivo config.ini lido com sucesso.")
    assert lido.dev == f"path={paths.config_file}, sections=['P5', 'GoogleSheets'], total_keys=2"
    assert (lido.code, ausente.code) == ("CONFIG-LOADED", "CONFIG-MISSING")
    assert ausente.levelname == "WARNING" and ausente.dev == f"base_dir={tmp_path}"
    assert (
        ausente.getMessage() == f"Arquivo de configuração '{tmp_path / 'nao-existe.ini'}' não foi encontrado."
    )


def test_bom_e_aceito(tmp_path: Path):
    (tmp_path / "config.ini").write_bytes(b"\xef\xbb\xbf[P5]\r\nip = 203.0.113.6\r\n")
    assert load_settings(make_paths(tmp_path), {}).p5_ip == "203.0.113.6"


def test_credencial_google_apelidos_ambiente_e_caminho_relativo(tmp_path: Path):
    base = tmp_path
    creds = settings_from_flat({"json": "d.json", "credentials": "b.json"}, {}, base, True)
    assert creds.google_creds_path == str(base / "b.json")
    absoluto = str(tmp_path / "fora" / "chave.json")
    assert settings_from_flat({"json_path": absoluto}, {}, base, True).google_creds_path == absoluto
    env = {"GOOGLE_APPLICATION_CREDENTIALS": "env.json"}
    assert settings_from_flat({"credentials_path": ""}, env, base, True).google_creds_path == str(
        base / "env.json"
    )
    assert settings_from_flat({}, {}, base, True).google_creds_path is None
    assert settings_from_flat({"json": "~/x.json"}, {}, base, True).google_creds_path == str(
        base / "~" / "x.json"
    )


def test_chaves_novas_padroes_e_valores(tmp_path: Path):
    assert load_settings(write_ini(tmp_path, "[Web]\nweb_port =\n"), {}).web_port == 8765
    texto = (
        "[Web]\nweb_port = 9000\nweb_lan_access = on\nweb_lan_allow_control = yes\nweb_https = 1\n"
        "web_password_hash = scrypt$sintetico\nweb_language = EN-us\nweb_ui_scale = 130\n"
        "[Log]\nlog_level_ingest = info\nlog_level_jsonl = Trace\nlog_max_mb = 50\nlog_backups = 0\n"
        "[P5]\np5_plan_id = 10007\np5_client = cliente-teste\n"
        "[PathMap]\npath_map_y = /Volumes/teste\npath_map_Z = /Volumes/outro\npath_map_rede = /x\n"
        "path_map_w =\n"
    )
    settings = load_settings(write_ini(tmp_path, texto), {})
    assert (settings.web_port, settings.web_lan_access, settings.web_lan_allow_control) == (9000, True, True)
    assert (settings.web_https, settings.web_password_hash) == (True, "scrypt$sintetico")
    assert (settings.web_language, settings.web_ui_scale) == ("en-US", 130)
    assert (settings.log_level_ingest, settings.log_level_jsonl, settings.log_level_transcript) == (
        "INFO",
        "TRACE",
        "DEBUG",
    )
    assert (settings.log_max_mb, settings.log_backups) == (50, 0)
    assert (settings.p5_plan_id, settings.p5_client) == ("10007", "cliente-teste")
    assert settings.path_map == {"Y:": "/Volumes/teste", "Z:": "/Volumes/outro"}


def test_chaves_novas_invalidas_caem_no_padrao(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    texto = "[Web]\nweb_port = 70000\nweb_language = fr-FR\nweb_ui_scale = 97\n"
    texto += "log_level_ingest = alto\nlog_max_mb = 0\n"
    with caplog.at_level(logging.WARNING, logger="storio.archiver.config"):
        settings = load_settings(write_ini(tmp_path, texto), {})
    assert (settings.web_port, settings.web_language, settings.web_ui_scale) == (8765, "pt-BR", 100)
    assert (settings.log_level_ingest, settings.log_max_mb) == ("DEBUG", 10)
    for chave in ("web_port", "web_language", "web_ui_scale", "log_level_ingest", "log_max_mb"):
        assert chave in caplog.text


def test_dotenv_nao_sobrescreve_e_expande_variaveis(tmp_path: Path):
    (tmp_path / ".env").write_text(
        "LTO_WRITE_SPEED_MB=80\nBASE=/do-dotenv\nNSDCHAT_PATH=${BASE}/nsdchat\nNOVA='com espaço'\n",
        encoding="utf-8",
    )
    env = {"LTO_WRITE_SPEED_MB": "150", "BASE": "/do-ambiente"}
    load_dotenv_into(env, make_paths(tmp_path))
    assert env == {
        "LTO_WRITE_SPEED_MB": "150",
        "BASE": "/do-ambiente",
        "NSDCHAT_PATH": "/do-ambiente/nsdchat",
        "NOVA": "com espaço",
    }


def test_dotenv_ausente_desligado_ou_ilegivel_nao_muda_nada(tmp_path: Path):
    env: dict[str, str] = {}
    load_dotenv_into(env, make_paths(tmp_path))
    (tmp_path / ".env").write_bytes(b"A=1\n")
    desligado = {"PYTHON_DOTENV_DISABLED": "1"}
    load_dotenv_into(desligado, make_paths(tmp_path))
    (tmp_path / ".env").write_bytes(b"A=\xff\xfe\n")
    load_dotenv_into(env, make_paths(tmp_path))
    assert env == {} and desligado == {"PYTHON_DOTENV_DISABLED": "1"}

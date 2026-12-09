"""Testes do modelo: padrões, p5_config() e masked()."""

from __future__ import annotations

import dataclasses

import pytest

from storio_archiver.config.model import Settings, mask_id

P5_KEYS = [
    "ip",
    "user",
    "password",
    "volume",
    "nsdchat_path",
    "use_ssh",
    "ssh_host",
    "ssh_port",
    "ssh_user",
    "ssh_password",
    "ssh_key_path",
    "ssh_use_sudo",
    "ssh_use_awsock",
    "ssh_nsdchat_path",
]


def test_padroes_do_contrato():
    padrao = Settings()
    assert (padrao.p5_ip, padrao.p5_user, padrao.p5_volume) == (
        "192.168.1.11",
        "administrador",
        "/Volumes/volume_ocf",
    )
    assert (padrao.ssh_port, padrao.ssh_use_awsock, padrao.ssh_nsdchat_path) == (
        22,
        True,
        "/usr/local/aw/bin/nsdchat",
    )
    assert (padrao.spreadsheet_id, padrao.spreadsheet_page) == ("", "CLIENTE EXEMPLO")
    assert (padrao.scheduler_enabled, padrao.scheduler_start, padrao.scheduler_end) == (
        True,
        "21:00",
        "06:00",
    )
    assert (padrao.lto_write_speed_mb, padrao.lto_file_overhead) == (120.0, 0.05)
    assert (padrao.p5_plan_id, padrao.p5_client, padrao.web_port) == ("10002", "localhost", 8765)
    assert (padrao.web_language, padrao.web_ui_scale, padrao.log_max_mb, padrao.log_backups) == (
        "pt-BR",
        100,
        10,
        10,
    )
    assert padrao.path_map == {} and padrao.google_creds_path is None and padrao.config_exists is False


def test_settings_e_imutavel():
    with pytest.raises(dataclasses.FrozenInstanceError):
        Settings().debug = True  # type: ignore[misc]


def test_settings_tem_hash_mesmo_com_path_map():
    um, outro = Settings(path_map={"Y:": "/Volumes/teste"}), Settings(path_map={"Y:": "/Volumes/teste"})
    assert um == outro and hash(um) == hash(outro) and len({um, outro, Settings()}) == 2
    assert um != Settings(path_map={"Z:": "/Volumes/teste"})


def test_p5_config_tem_as_14_chaves_na_ordem_do_legado():
    settings = Settings(p5_ip="203.0.113.9", p5_password="senha-sintetica", ssh_port=2222, use_ssh=True)
    config = settings.p5_config()
    assert list(config) == P5_KEYS
    assert (config["ip"], config["password"], config["ssh_port"], config["use_ssh"]) == (
        "203.0.113.9",
        "senha-sintetica",
        2222,
        True,
    )


def test_masked_troca_segredos_e_mantem_o_resto():
    settings = Settings(
        p5_password="senha-sintetica-1",
        ssh_password="senha-sintetica-2",
        web_password_hash="scrypt$sintetico",
        spreadsheet_id="ID-FALSO-0000000000000000",
        path_map={"Y:": "/Volumes/teste"},
    )
    mascarado = settings.masked()
    assert set(mascarado) == {item.name for item in dataclasses.fields(Settings)}
    assert (mascarado["p5_password"], mascarado["ssh_password"], mascarado["web_password_hash"]) == (
        "***",
    ) * 3
    assert mascarado["spreadsheet_id"] == "ID-F***"
    assert mascarado["p5_ip"] == "192.168.1.11" and mascarado["path_map"] == {"Y:": "/Volumes/teste"}
    assert "sintetic" not in repr(mascarado) and "0000" not in repr(mascarado)


def test_masked_deixa_vazio_como_vazio():
    mascarado = Settings().masked()
    assert (mascarado["p5_password"], mascarado["ssh_password"], mascarado["spreadsheet_id"]) == ("", "", "")


def test_mask_id_nao_revela_identificador_curto():
    assert mask_id("") == "" and mask_id("abcdefgh") == "***" and mask_id("abcdefghi") == "abcd***"

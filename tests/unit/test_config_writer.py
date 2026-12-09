"""Testes do editor de linhas do config.ini: preservação byte a byte e gravação atômica."""

from __future__ import annotations

import configparser
import os
import stat
from pathlib import Path

import pytest

from storio_archiver.config import writer
from storio_archiver.config.loader import parse_ini_flat
from storio_archiver.config.writer import edit_ini_bytes, replace_with_retry, set_ini_values

BOM = b"\xef\xbb\xbf"
ORIGINAL = (
    "; Configuração da ilha 3 (não apagar)\r\n"
    "[P5]\r\n"
    "  IP = 203.0.113.10   \r\n"
    "  password=senha-sintetica\r\n"
    "\r\n"
    "# planilha\r\n"
    "[GoogleSheets]\r\n"
    "ID : ID-FALSO-000\r\n"
    "processar_Logado = false\r\n"
    "\r\n"
    "[Scheduler]\r\n"
    "Scheduler_Start=21:00\r\n"
    "scheduler_end = 06:00"
).encode()


def test_ida_e_volta_byte_a_byte_com_comentarios_bom_e_crlf(tmp_path: Path):
    arquivo = tmp_path / "config.ini"
    arquivo.write_bytes(BOM + ORIGINAL)
    set_ini_values(arquivo, "GoogleSheets", {"processar_Logado": "true"})
    esperado = BOM + ORIGINAL.replace(b"processar_Logado = false", b"processar_Logado = true")
    assert arquivo.read_bytes() == esperado
    set_ini_values(arquivo, "GoogleSheets", {"processar_Logado": "false"})
    assert arquivo.read_bytes() == BOM + ORIGINAL


def test_gravar_o_mesmo_valor_nao_regrava_o_arquivo(tmp_path: Path):
    arquivo = tmp_path / "config.ini"
    arquivo.write_bytes(ORIGINAL)
    os.utime(arquivo, ns=(1_000_000_000, 1_000_000_000))
    set_ini_values(arquivo, "GoogleSheets", {"PROCESSAR_LOGADO": "false"})
    assert arquivo.read_bytes() == ORIGINAL and arquivo.stat().st_mtime_ns == 1_000_000_000


def test_troca_em_qualquer_secao_mantendo_nome_recuo_e_separador():
    novo = edit_ini_bytes(
        ORIGINAL, "Scheduler", {"scheduler_start": "22:15", "id": "ID-FALSO-111", "PASSWORD": "x1"}
    )
    assert b"Scheduler_Start=22:15\r\n" in novo and b"ID : ID-FALSO-111\r\n" in novo
    assert b"  password=x1\r\n" in novo
    assert novo.count(b"\r\n") == ORIGINAL.count(b"\r\n") and not novo.endswith(b"\n")
    assert len(novo.splitlines()) == len(ORIGINAL.splitlines())


def test_troca_todas_as_ocorrencias_para_o_valor_valer_na_leitura_plana(tmp_path: Path):
    arquivo = tmp_path / "config.ini"
    arquivo.write_bytes(b"[A]\ndebug = false\n[B]\nDebug = false\n")
    set_ini_values(arquivo, "General", {"debug": "true"})
    assert arquivo.read_bytes() == b"[A]\ndebug = true\n[B]\nDebug = true\n"
    assert parse_ini_flat(arquivo)["debug"] == "true"


def test_acrescenta_ao_fim_da_secao_pedida_sem_mexer_no_resto():
    novo = edit_ini_bytes(ORIGINAL, "P5", {"use_ssh": "true"})
    assert novo == ORIGINAL.replace(
        b"  password=senha-sintetica\r\n", b"  password=senha-sintetica\r\n  use_ssh = true\r\n"
    )
    fim = edit_ini_bytes(ORIGINAL, "scheduler", {"scheduler_enabled": "true"})
    assert fim == ORIGINAL + b"\r\nscheduler_enabled = true"


def test_cria_a_secao_quando_ela_nao_existe():
    novo = edit_ini_bytes(ORIGINAL, "General", {"debug": "true"})
    assert novo == ORIGINAL + b"\r\n\r\n[General]\r\ndebug = true"
    assert edit_ini_bytes(b"[P5]\nip = 203.0.113.1\n", "Web", {"web_port": "9000", "web_https": ""}) == (
        b"[P5]\nip = 203.0.113.1\n\n[Web]\nweb_port = 9000\nweb_https =\n"
    )


def test_arquivo_novo_e_criado_com_a_secao(tmp_path: Path):
    arquivo = tmp_path / "config.ini"
    set_ini_values(arquivo, "General", {"debug": "false"})
    assert arquivo.read_bytes() == f"[General]{os.linesep}debug = false{os.linesep}".encode()
    assert [item.name for item in tmp_path.iterdir()] == ["config.ini"]


def test_valor_em_varias_linhas_e_trocado_por_inteiro():
    original = b"[P5]\nvolume = /Volumes/a\n    continua\n  # nota\nip = 203.0.113.1\n"
    assert edit_ini_bytes(original, "P5", {"volume": "/Volumes/b"}) == (
        b"[P5]\nvolume = /Volumes/b\n  # nota\nip = 203.0.113.1\n"
    )


def test_linha_mais_recuada_e_continuacao_do_valor_como_no_configparser():
    original = b"[P5]\nip = 203.0.113.1\n\tpassword = parece-chave\n"
    novo = edit_ini_bytes(original, "P5", {"password": "senha-sintetica"})
    assert novo == original + b"password = senha-sintetica\n"
    legado = configparser.ConfigParser()
    legado.read_string(novo.decode())
    assert legado.get("P5", "password") == "senha-sintetica"


def read_like_legacy(data: bytes) -> dict[str, dict[str, str]]:
    """Lê os bytes com o configparser do legado: {seção: {chave: valor}}."""
    legado = configparser.ConfigParser()
    legado.read_string(data.decode("utf-8"))
    return {section: dict(legado.items(section)) for section in legado.sections()}


def test_chave_nova_em_arquivo_recuado_nao_engole_as_secoes_seguintes():
    original = b"  [P5]\n  ip = 203.0.113.1\n  [Scheduler]\n  scheduler_start = 21:00\n"
    novo = edit_ini_bytes(original, "P5", {"use_ssh": "true"})
    assert novo == original.replace(b"  [Scheduler]", b"  use_ssh = true\n  [Scheduler]")
    assert read_like_legacy(novo) == {
        "P5": {"ip": "203.0.113.1", "use_ssh": "true"},
        "Scheduler": {"scheduler_start": "21:00"},
    }
    com_tab = edit_ini_bytes(b"[P5]\n\tip = 203.0.113.1\n\t  continua\n\t[S]\n", "P5", {"user": "ana"})
    assert com_tab == b"[P5]\n\tip = 203.0.113.1\n\t  continua\n\tuser = ana\n\t[S]\n"
    assert read_like_legacy(com_tab) == {"P5": {"ip": "203.0.113.1\ncontinua", "user": "ana"}, "S": {}}


def test_chave_nova_em_secao_vazia_seguida_de_cabecalho_recuado():
    original = b"[General]\n# sem chaves\n  [Scheduler]\n  scheduler_start = 21:00\n"
    novo = edit_ini_bytes(original, "General", {"debug": "true"})
    assert novo == b"[General]\n  debug = true\n# sem chaves\n  [Scheduler]\n  scheduler_start = 21:00\n"
    assert read_like_legacy(novo) == {"General": {"debug": "true"}, "Scheduler": {"scheduler_start": "21:00"}}


def test_porcento_e_dobrado_para_o_legado_ler_o_mesmo_valor(tmp_path: Path):
    arquivo = tmp_path / "config.ini"
    arquivo.write_bytes(b"[P5]\npassword = antiga\n")
    set_ini_values(arquivo, "P5", {"password": "50%-sintetica", "ssh_password": "100%"})
    assert b"password = 50%%-sintetica\n" in arquivo.read_bytes()
    legado = configparser.ConfigParser()
    legado.read(arquivo, encoding="utf-8")
    assert dict(legado.items("P5")) == {"password": "50%-sintetica", "ssh_password": "100%"}
    assert parse_ini_flat(arquivo) == {"password": "50%-sintetica", "ssh_password": "100%"}


def test_bytes_fora_do_utf8_sao_preservados():
    original = b"# opera\xe7\xe3o\n[P5]\nip = 203.0.113.1\n"
    assert (
        edit_ini_bytes(original, "P5", {"ip": "203.0.113.2"}) == b"# opera\xe7\xe3o\n[P5]\nip = 203.0.113.2\n"
    )


def test_edicao_manual_concorrente_em_outra_chave_sobrevive(tmp_path: Path):
    arquivo = tmp_path / "config.ini"
    arquivo.write_bytes(ORIGINAL)
    set_ini_values(arquivo, "General", {"debug": "true"})
    manual = (
        arquivo.read_bytes().replace(b"IP = 203.0.113.10   ", b"IP = 203.0.113.99")
        + b"\r\n; anotado \xc3\xa0 m\xc3\xa3o"
    )
    arquivo.write_bytes(manual)
    set_ini_values(arquivo, "Scheduler", {"scheduler_end": "07:00"})
    final = arquivo.read_bytes()
    assert final == manual.replace(b"scheduler_end = 06:00", b"scheduler_end = 07:00")
    assert b"IP = 203.0.113.99" in final and "; anotado à mão".encode() in final and b"debug = true" in final


@pytest.mark.parametrize(
    ("secao", "valores"),
    [
        ("", {"a": "1"}),
        ("A]", {"a": "1"}),
        ("A", {"": "1"}),
        ("A", {"a=b": "1"}),
        ("A", {"a:b": "1"}),
        ("A", {" a": "1"}),
        ("A", {"#a": "1"}),
        ("A", {"a": "1\n[Injetada]\nb = 2"}),
        ("A", {"a\nb": "1"}),
        ("A", {"Debug": "1", "debug": "2"}),
    ],
)
def test_recusa_nomes_e_valores_que_quebrariam_o_arquivo(tmp_path: Path, secao: str, valores: dict[str, str]):
    arquivo = tmp_path / "config.ini"
    arquivo.write_bytes(ORIGINAL)
    with pytest.raises(ValueError):
        set_ini_values(arquivo, secao, valores)
    assert arquivo.read_bytes() == ORIGINAL


def test_gravacao_atomica_nao_deixa_temporario_e_mantem_permissao(tmp_path: Path):
    arquivo = tmp_path / "config.ini"
    arquivo.write_bytes(ORIGINAL)
    os.chmod(arquivo, 0o600)
    set_ini_values(arquivo, "General", {"debug": "true"})
    assert [item.name for item in tmp_path.iterdir()] == ["config.ini"]
    if os.name != "nt":
        assert stat.S_IMODE(arquivo.stat().st_mode) == 0o600


@pytest.mark.skipif(os.name == "nt", reason="permissões de arquivo do Unix")
def test_temporario_com_senhas_nunca_fica_mais_aberto_que_o_original(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    arquivo = tmp_path / "config.ini"
    arquivo.write_bytes(ORIGINAL)
    os.chmod(arquivo, 0o600)
    modos: list[int] = []
    monkeypatch.setattr(writer.os, "fsync", lambda fd: modos.append(stat.S_IMODE(os.fstat(fd).st_mode)))
    antigo = os.umask(0o022)
    try:
        set_ini_values(arquivo, "General", {"debug": "true"})
    finally:
        os.umask(antigo)
    assert modos == [0o600] and stat.S_IMODE(arquivo.stat().st_mode) == 0o600


class ReplaceInstavel:
    """Dublê de os.replace que falha com PermissionError nas primeiras chamadas."""

    def __init__(self, falhas: int) -> None:
        """Guarda quantas vezes falhar antes de trocar o arquivo de verdade."""
        self.falhas = falhas
        self.chamadas = 0
        self._real = os.replace

    def __call__(self, origem: Path, destino: Path) -> None:
        """Falha enquanto houver falhas pendentes; depois troca o arquivo."""
        self.chamadas += 1
        if self.chamadas <= self.falhas:
            raise PermissionError("arquivo em uso")
        self._real(origem, destino)


def test_nova_tentativa_curta_quando_o_arquivo_esta_em_uso(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    arquivo = tmp_path / "config.ini"
    arquivo.write_bytes(ORIGINAL)
    instavel, esperas = ReplaceInstavel(falhas=2), []
    monkeypatch.setattr(writer.os, "replace", instavel)
    monkeypatch.setattr(writer.time, "sleep", esperas.append)
    temporario = tmp_path / "novo.tmp"
    temporario.write_bytes(b"[P5]\n")
    replace_with_retry(temporario, arquivo, sleep=esperas.append)
    assert arquivo.read_bytes() == b"[P5]\n" and instavel.chamadas == 3 and esperas == [0.05, 0.1]


def test_desiste_depois_das_tentativas_sem_estragar_o_original(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    arquivo = tmp_path / "config.ini"
    arquivo.write_bytes(ORIGINAL)
    instavel = ReplaceInstavel(falhas=99)
    monkeypatch.setattr(writer.os, "replace", instavel)
    monkeypatch.setattr(writer.time, "sleep", lambda _segundos: None)
    with pytest.raises(PermissionError):
        set_ini_values(arquivo, "General", {"debug": "true"})
    assert instavel.chamadas == len(writer.RETRY_DELAYS) + 1
    assert arquivo.read_bytes() == ORIGINAL and [item.name for item in tmp_path.iterdir()] == ["config.ini"]

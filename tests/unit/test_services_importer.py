"""Importação do Bufalos em pasta sintética: copia config.ini, chave relativa e .env; nunca sobrescreve."""

from __future__ import annotations

from pathlib import Path

import pytest
from settings_service_support import SENHA_P5, Published, captured_logs, make_paths, make_runtime

from storio_archiver.services import importer
from storio_archiver.services.importer import import_bufalos
from storio_archiver.services.settings_service import SettingsService

SEGREDO_DA_CHAVE = "conteudo-sintetico-da-credencial-0123456789"
SEGREDO_DO_ENV = "valor-sintetico-do-env-0123456789"
INI = (
    "; comentário do Bufalos\r\n[P5]\r\nip = 192.0.2.7\r\npassword = " + SENHA_P5 + "\r\n\r\n"
    "[GoogleSheets]\r\nID = ID-FALSO-PLANILHA-0123456789\r\n{credencial}\r\n"
    "[Scheduler]\r\nscheduler_enabled = false\r\n"
)


def bufalos(root: Path, credencial: str = "credentials_path = chaves/conta.json") -> Path:
    """Monta uma pasta sintética do Bufalos com config.ini, chave em subpasta e .env."""
    folder = root / "Bufalos"
    (folder / "chaves").mkdir(parents=True)
    (folder / "config.ini").write_bytes(b"\xef\xbb\xbf" + INI.format(credencial=credencial).encode("utf-8"))
    (folder / "chaves" / "conta.json").write_text('{"tipo": "' + SEGREDO_DA_CHAVE + '"}', encoding="utf-8")
    (folder / ".env").write_text("NSDCHAT_PATH=" + SEGREDO_DO_ENV + "\n", encoding="utf-8")
    return folder


def dados(root: Path) -> Path:
    """Devolve a pasta de dados vazia do teste (ainda não criada)."""
    return root / "dados"


def test_copia_config_chave_relativa_e_env(tmp_path: Path) -> None:
    origem, destino = bufalos(tmp_path), dados(tmp_path)
    with captured_logs() as logs:
        result = import_bufalos(origem, make_paths(destino))
    assert result == {"code": "imported", "copied": ["config.ini", "chaves/conta.json", ".env"], "detail": ""}
    assert (destino / "config.ini").read_bytes() == (origem / "config.ini").read_bytes()  # bytes idênticos
    assert (destino / "chaves" / "conta.json").read_bytes() == (origem / "chaves" / "conta.json").read_bytes()
    assert (destino / ".env").read_bytes() == (origem / ".env").read_bytes()
    assert "SVC-IMPORT" in logs.codes()
    text = logs.everything()
    assert SEGREDO_DA_CHAVE not in text and SEGREDO_DO_ENV not in text and SENHA_P5 not in text


def test_aceita_o_caminho_do_proprio_config(tmp_path: Path) -> None:
    origem = bufalos(tmp_path)
    result = import_bufalos(origem / "config.ini", make_paths(dados(tmp_path)))
    assert result["code"] == "imported" and result["copied"][0] == "config.ini"


def test_nunca_sobrescreve_um_config_existente(tmp_path: Path) -> None:
    origem, destino = bufalos(tmp_path), dados(tmp_path)
    destino.mkdir()
    (destino / "config.ini").write_text("[P5]\nip = 198.51.100.1\n", encoding="utf-8")
    result = import_bufalos(origem, make_paths(destino))
    assert result == {"code": "exists", "copied": [], "detail": ""}
    assert (destino / "config.ini").read_text(encoding="utf-8") == "[P5]\nip = 198.51.100.1\n"
    assert not (destino / ".env").exists() and not (destino / "chaves").exists()


def test_nao_sobrescreve_chave_nem_env_que_ja_existem(tmp_path: Path) -> None:
    origem, destino = bufalos(tmp_path), dados(tmp_path)
    (destino / "chaves").mkdir(parents=True)
    (destino / "chaves" / "conta.json").write_text("chave do app novo", encoding="utf-8")
    (destino / ".env").write_text("JA=EXISTE\n", encoding="utf-8")
    result = import_bufalos(origem, make_paths(destino))
    assert result["code"] == "imported" and result["copied"] == ["config.ini"]
    assert "conta.json" in result["detail"] and str(destino) not in result["detail"]
    assert (destino / "chaves" / "conta.json").read_text(encoding="utf-8") == "chave do app novo"
    assert (destino / ".env").read_text(encoding="utf-8") == "JA=EXISTE\n"


@pytest.mark.parametrize("origem", ["nao-existe", "vazia", "vazia/config.ini", ""])
def test_origem_inexistente_ou_sem_config(tmp_path: Path, origem: str) -> None:
    (tmp_path / "vazia").mkdir()
    destino = dados(tmp_path)
    result = import_bufalos(tmp_path / origem if origem else tmp_path / "vazia", make_paths(destino))
    assert result == {"code": "not_found", "copied": [], "detail": ""}
    assert not destino.exists()


@pytest.mark.parametrize(
    "credencial",
    ["credentials_path = {abs}", "credentials = ../fora/conta.json", "json = chaves/../../fora/conta.json"],
)
def test_credencial_absoluta_ou_que_sai_da_pasta_nao_e_copiada(tmp_path: Path, credencial: str) -> None:
    fora = tmp_path / "fora"
    fora.mkdir()
    (fora / "conta.json").write_text(SEGREDO_DA_CHAVE, encoding="utf-8")
    origem = bufalos(tmp_path, credencial.format(abs=(fora / "conta.json").as_posix()))
    destino = dados(tmp_path)
    result = import_bufalos(origem, make_paths(destino))
    assert result["code"] == "imported" and result["copied"] == ["config.ini", ".env"]
    assert "conta.json" in result["detail"] and str(fora) not in result["detail"]  # só o nome
    assert [path.name for path in destino.rglob("*.json")] == []
    assert not (tmp_path / "dados" / ".." / "fora" / "copiado").exists()


def test_caminho_de_windows_com_unidade_nao_e_copiado(tmp_path: Path) -> None:
    origem = bufalos(tmp_path, "credentials_path = C:\\Chaves\\conta.json")
    result = import_bufalos(origem, make_paths(dados(tmp_path)))
    assert result["code"] == "imported" and result["copied"] == ["config.ini", ".env"]
    assert "conta.json" in result["detail"]


def test_apelidos_na_ordem_do_legado_e_chave_ausente(tmp_path: Path) -> None:
    origem = bufalos(tmp_path, "json = chaves/outra.json\r\ncredentials = chaves/conta.json")
    result = import_bufalos(origem, make_paths(dados(tmp_path)))
    assert result["copied"] == [
        "config.ini",
        "chaves/conta.json",
        ".env",
    ]  # "credentials" vem antes de "json"
    sem = tmp_path / "b"
    sem.mkdir()
    origem2 = bufalos(sem, "json_path = chaves/sumiu.json")
    result2 = import_bufalos(origem2, make_paths(sem / "dados"))
    assert result2["code"] == "imported" and result2["copied"] == ["config.ini", ".env"]
    assert "sumiu.json" in result2["detail"]
    sem_chave = tmp_path / "c"
    sem_chave.mkdir()
    origem3 = bufalos(sem_chave, "; sem credencial")
    (origem3 / ".env").unlink()
    result3 = import_bufalos(origem3, make_paths(sem_chave / "dados"))
    assert result3 == {"code": "imported", "copied": ["config.ini"], "detail": ""}


def test_erro_de_disco_no_meio_devolve_failed_e_mantem_o_copiado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    origem, destino = bufalos(tmp_path), dados(tmp_path)
    real = importer.shutil.copyfileobj
    calls: list[int] = []

    monkeypatch.setattr(importer.shutil, "copyfileobj", Flaky(real, calls, fail_on=2))
    with captured_logs() as logs:
        result = import_bufalos(origem, make_paths(destino))
    assert result["code"] == "failed" and result["copied"] == ["config.ini"]
    assert "conta.json" in result["detail"] and "OSError" in result["detail"]
    assert str(destino) not in result["detail"]
    assert (destino / "config.ini").exists() and not (destino / "chaves" / "conta.json").exists()
    assert "SVC-IMPORT-FAIL" in logs.codes() and SEGREDO_DA_CHAVE not in logs.everything()


def test_config_pela_metade_nao_fica(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    origem, destino = bufalos(tmp_path), dados(tmp_path)
    monkeypatch.setattr(importer.shutil, "copyfileobj", Flaky(importer.shutil.copyfileobj, [], fail_on=1))
    result = import_bufalos(origem, make_paths(destino))
    assert result["code"] == "failed" and result["copied"] == []
    assert not (destino / "config.ini").exists()  # um config.ini truncado travaria a próxima importação
    monkeypatch.undo()
    assert import_bufalos(origem, make_paths(destino))["code"] == "imported"


class Flaky:
    """Cópia que falha na enésima chamada, como um disco que enche no meio."""

    def __init__(self, real: object, calls: list[int], fail_on: int) -> None:
        """Guarda a cópia de verdade e em qual chamada falhar."""
        self.real, self.calls, self.fail_on = real, calls, fail_on

    def __call__(self, source: object, target: object) -> None:
        """Copia de verdade, a não ser na chamada marcada para falhar."""
        self.calls.append(1)
        if len(self.calls) == self.fail_on:
            raise OSError("disco cheio")
        self.real(source, target)  # type: ignore[operator]


def test_servico_importa_rele_e_publica(tmp_path: Path) -> None:
    origem, destino = bufalos(tmp_path), dados(tmp_path)
    destino.mkdir()
    runtime = make_runtime(destino, config=False)
    service = SettingsService(runtime, addresses=list)
    assert service.snapshot()["config_exists"] is False and service.snapshot()["p5_ip"] != "192.0.2.7"
    assert service.set_debug(True) == "no_config"  # antes de importar nada grava
    assert not (destino / "config.ini").exists()
    assert service.import_from_bufalos("   ")["code"] == "not_found"
    assert service.import_from_bufalos(str(tmp_path / "nada"))["code"] == "not_found"
    assert service.import_from_bufalos("caminho\x00torto")["code"] in ("not_found", "failed")
    events = Published(runtime.bus)
    result = service.import_from_bufalos(f'  "{origem}"  ', origin="janela")
    assert result["code"] == "imported"
    snap = service.snapshot()
    assert snap["config_exists"] is True and snap["p5_ip"] == "192.0.2.7"  # store.reload() feito
    assert events.settings()[-1]["config_exists"] is True
    assert service.import_from_bufalos(str(origem))["code"] == "exists"
    assert service.import_from_bufalos("   ")["code"] == "not_found"


def test_credencial_com_caractere_nulo_nao_quebra_a_importacao(tmp_path: Path) -> None:
    origem, destino = (
        bufalos(tmp_path, credencial="credentials_path = chaves\x00/conta.json"),
        dados(tmp_path),
    )
    destino.mkdir()
    runtime = make_runtime(destino, config=False)
    service = SettingsService(runtime, addresses=list)
    result = service.import_from_bufalos(str(origem))
    assert result["code"] == "imported" and result["copied"] == ["config.ini", ".env"]  # nunca levanta
    assert "não foi achada" in result["detail"]
    assert service.snapshot()["config_exists"] is True  # o config.ini copiado foi relido


def test_erro_inesperado_ao_copiar_vira_failed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    origem, destino = bufalos(tmp_path), dados(tmp_path)
    monkeypatch.setattr(importer.shutil, "copyfileobj", CopiaTorta())
    result = import_bufalos(origem, make_paths(destino))
    assert result["code"] == "failed" and result["copied"] == []
    assert "config.ini" in result["detail"] and not (destino / "config.ini").exists()


class CopiaTorta:
    """Cópia que falha com ValueError (caminho ou dado que o sistema não aceita)."""

    def __call__(self, *args: object) -> None:
        """Sempre levanta."""
        raise ValueError("caractere nulo")

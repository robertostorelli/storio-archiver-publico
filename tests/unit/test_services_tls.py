"""Certificado local do HTTPS: gera, reaproveita, regenera, guarda em tls/ e nunca registra a chave."""

from __future__ import annotations

import ipaddress
import os
import socket
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from settings_service_support import captured_logs, make_paths

from storio_archiver.services import tls
from storio_archiver.services.tls import (
    TlsFiles,
    ensure_certificate,
    local_addresses,
    local_names,
    peek_certificate,
    tls_dir,
)

NOW = datetime(2026, 11, 28, 21, 0, 5)
NAMES = ["localhost", "127.0.0.1", "::1", "estacao-fita", "192.168.50.10"]
MARCA_DE_CHAVE = "PRIV" + "ATE KEY"


def load(files: TlsFiles) -> x509.Certificate:
    """Abre o certificado gravado."""
    return x509.load_pem_x509_certificate(files.certfile.read_bytes())


def test_pasta_e_nomes(tmp_path: Path) -> None:
    assert tls_dir(make_paths(tmp_path)) == tmp_path / "tls"
    names = local_names("estacao-fita", ["192.168.50.10", "192.168.50.10", "", "10.0.0.4"])
    assert names == ["localhost", "127.0.0.1", "::1", "estacao-fita", "192.168.50.10", "10.0.0.4"]
    assert local_names("", []) == ["localhost", "127.0.0.1", "::1"]
    assert local_names("localhost", ["127.0.0.1"]) == ["localhost", "127.0.0.1", "::1"]


def test_gera_certificado_ec_p256_com_os_nomes_e_825_dias(tmp_path: Path) -> None:
    folder = tmp_path / "tls"
    files = ensure_certificate(folder, NAMES, NOW)
    assert files.certfile == folder / "storio-archiver-cert.pem"
    assert files.keyfile == folder / "storio-archiver-key.pem"
    assert sorted(path.name for path in folder.iterdir()) == [files.certfile.name, files.keyfile.name]
    certificate = load(files)
    key = serialization.load_pem_private_key(files.keyfile.read_bytes(), password=None)
    assert isinstance(key, ec.EllipticCurvePrivateKey) and key.curve.name == "secp256r1"
    assert certificate.issuer == certificate.subject  # autoassinado
    sans = certificate.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    assert sans.get_values_for_type(x509.DNSName) == ["localhost", "estacao-fita"]
    assert set(sans.get_values_for_type(x509.IPAddress)) == {
        ipaddress.ip_address("127.0.0.1"),
        ipaddress.ip_address("::1"),
        ipaddress.ip_address("192.168.50.10"),
    }
    moment = NOW.astimezone(UTC)
    assert certificate.not_valid_after_utc == files.not_after == moment + timedelta(days=825)
    assert certificate.not_valid_before_utc <= moment
    digest = certificate.fingerprint(hashes.SHA256()).hex().upper()
    assert files.fingerprint == ":".join(digest[i : i + 2] for i in range(0, 64, 2))
    assert len(files.fingerprint) == 95 and files.fingerprint.count(":") == 31


@pytest.mark.skipif(sys.platform == "win32", reason="permissão POSIX")
def test_chave_so_do_usuario(tmp_path: Path) -> None:
    files = ensure_certificate(tmp_path / "tls", NAMES, NOW)
    assert os.stat(files.keyfile).st_mode & 0o777 == 0o600
    assert os.stat(tmp_path / "tls").st_mode & 0o077 == 0


def test_reaproveita_o_que_existe(tmp_path: Path) -> None:
    folder = tmp_path / "tls"
    first = ensure_certificate(folder, NAMES, NOW)
    key_bytes = first.keyfile.read_bytes()
    again = ensure_certificate(folder, list(reversed(NAMES)), NOW + timedelta(days=700))
    assert again == first and again.keyfile.read_bytes() == key_bytes
    assert ensure_certificate(folder, [*NAMES, "LOCALHOST", " 127.0.0.1 "], NOW) == first  # repetidos


def test_regenera_perto_de_vencer(tmp_path: Path) -> None:
    folder = tmp_path / "tls"
    first = ensure_certificate(folder, NAMES, NOW)
    still = ensure_certificate(folder, NAMES, NOW + timedelta(days=825 - 31))
    assert still.fingerprint == first.fingerprint
    renewed = ensure_certificate(folder, NAMES, NOW + timedelta(days=825 - 29))
    assert renewed.fingerprint != first.fingerprint
    assert renewed.not_after == (NOW + timedelta(days=825 - 29)).astimezone(UTC) + timedelta(days=825)
    assert ensure_certificate(folder, NAMES, NOW + timedelta(days=3000)).fingerprint != renewed.fingerprint


def test_regenera_quando_os_nomes_mudam(tmp_path: Path) -> None:
    folder = tmp_path / "tls"
    first = ensure_certificate(folder, NAMES, NOW)
    moved = ensure_certificate(folder, [*NAMES[:-1], "192.168.50.99"], NOW)
    assert moved.fingerprint != first.fingerprint
    sans = load(moved).extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    assert ipaddress.ip_address("192.168.50.99") in sans.get_values_for_type(x509.IPAddress)
    assert ensure_certificate(folder, NAMES[:-1], NOW).fingerprint != moved.fingerprint  # nome a menos


@pytest.mark.parametrize("damage", ["sem_chave", "sem_certificado", "lixo", "chave_de_outro"])
def test_regenera_se_faltar_ou_estragar_arquivo(tmp_path: Path, damage: str) -> None:
    folder = tmp_path / "tls"
    first = ensure_certificate(folder, NAMES, NOW)
    if damage == "sem_chave":
        first.keyfile.unlink()
    elif damage == "sem_certificado":
        first.certfile.unlink()
    elif damage == "lixo":
        first.certfile.write_bytes(b"isto nao e um certificado")
    else:
        other = ensure_certificate(tmp_path / "outro", NAMES, NOW)
        first.keyfile.write_bytes(other.keyfile.read_bytes())
    assert peek_certificate(folder, NOW) is None
    again = ensure_certificate(folder, NAMES, NOW)
    assert again.fingerprint != first.fingerprint
    assert peek_certificate(folder, NOW) == again


def test_nome_que_nao_cabe_no_certificado_fica_de_fora(tmp_path: Path) -> None:
    files = ensure_certificate(tmp_path / "tls", [*NAMES, "estação da fita", "máquina"], NOW)
    sans = load(files).extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    assert sans.get_values_for_type(x509.DNSName) == ["localhost", "estacao-fita"]
    assert ensure_certificate(tmp_path / "tls", [*NAMES, "máquina"], NOW) == files  # e não regenera à toa


def test_espiar_nao_gera_nada(tmp_path: Path) -> None:
    folder = tmp_path / "tls"
    assert peek_certificate(folder, NOW) is None and not folder.exists()
    files = ensure_certificate(folder, NAMES, NOW)
    assert peek_certificate(folder, NOW) == files
    assert peek_certificate(folder, NOW + timedelta(days=826)) is None  # vencido
    assert peek_certificate(folder, NOW - timedelta(days=5)) is None  # ainda não vale


def test_a_chave_nunca_aparece_em_log(tmp_path: Path) -> None:
    with captured_logs() as logs:
        files = ensure_certificate(tmp_path / "tls", NAMES, NOW)
        ensure_certificate(tmp_path / "tls", NAMES, NOW)
    assert logs.codes() == ["SVC-TLS-NEW", "SVC-TLS-REUSE"]
    text = logs.everything()
    key_lines = [line for line in files.keyfile.read_text().splitlines() if "-----" not in line]
    assert MARCA_DE_CHAVE not in text and key_lines and not any(line in text for line in key_lines)
    assert MARCA_DE_CHAVE in files.keyfile.read_text() and MARCA_DE_CHAVE not in files.certfile.read_text()


def test_falha_de_disco_sobe_para_quem_chamou(tmp_path: Path) -> None:
    blocker = tmp_path / "tls"
    blocker.write_text("um arquivo no lugar da pasta")
    with pytest.raises(OSError):
        ensure_certificate(blocker, NAMES, NOW)


def test_enderecos_locais_sem_loopback_e_sem_levantar(monkeypatch: pytest.MonkeyPatch) -> None:
    infos = [(socket.AF_INET, 0, 0, "", (ip, 0)) for ip in ("127.0.0.1", "192.168.50.10", "10.0.0.4")]
    monkeypatch.setattr(tls, "_route_address", lambda: ["192.168.50.10"])
    monkeypatch.setattr(tls.socket, "getaddrinfo", lambda *args, **kwargs: infos)
    assert local_addresses() == ["192.168.50.10", "10.0.0.4"]
    monkeypatch.setattr(tls, "_route_address", lambda: (_ for _ in ()).throw(OSError("sem rede")))
    assert local_addresses() == ["192.168.50.10", "10.0.0.4"]
    monkeypatch.setattr(tls.socket, "getaddrinfo", lambda *args, **kwargs: (_ for _ in ()).throw(OSError()))
    assert local_addresses() == []
    monkeypatch.setattr(tls, "_route_address", lambda: ["0.0.0.0", "nao-e-ip", "::1", "127.0.0.2"])
    assert local_addresses() == []

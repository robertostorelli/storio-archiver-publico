"""Certificado local do HTTPS: autoassinado, chave EC P-256, guardado em <pasta de dados>/tls/."""

from __future__ import annotations

import ipaddress
import os
import socket
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Protocol

from storio_archiver.logs.api import get_logger

LOG_AREA = "services"
TLS_DIR_NAME = "tls"
CERT_NAME = "storio-archiver-cert.pem"
KEY_NAME = "storio-archiver-key.pem"
COMMON_NAME = "Storio-Archiver"
VALID_DAYS = 825
RENEW_DAYS = 30
BACKDATE_DAYS = 1
KEY_MODE = 0o600
DIR_MODE = 0o700
FIXED_NAMES = ("localhost", "127.0.0.1", "::1")
PROBE_ADDRESS = ("192.0.2.1", 9)  # faixa de documentação: o connect de UDP só escolhe a rota, não envia nada


class PathsLike(Protocol):
    """Os caminhos do app como este módulo os enxerga (core.paths.AppPaths atende)."""

    data_dir: Path


@dataclass(frozen=True)
class TlsFiles:
    """Os dois arquivos do HTTPS e o que a tela mostra do certificado."""

    certfile: Path
    keyfile: Path
    fingerprint: str
    not_after: datetime


def tls_dir(paths: PathsLike) -> Path:
    """Devolve a pasta do certificado: <pasta de dados>/tls."""
    return paths.data_dir / TLS_DIR_NAME


def local_addresses() -> list[str]:
    """Lista os IPv4 desta máquina que não são loopback ([] se não achar); nunca levanta."""
    found: list[str] = []
    for probe in (_route_address, _host_addresses):
        try:
            found.extend(probe())
        except Exception:
            continue
    return [text for text in dict.fromkeys(found) if _usable_ipv4(text)]


def _route_address() -> list[str]:
    """Descobre o IP da interface de saída (soquete UDP sem enviar nenhum pacote)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.connect(PROBE_ADDRESS)
        return [str(probe.getsockname()[0])]


def _host_addresses() -> list[str]:
    """Pergunta ao sistema os IPv4 do nome desta máquina."""
    infos = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
    return [str(info[4][0]) for info in infos]


def _usable_ipv4(text: str) -> bool:
    """Diz se o texto é um IPv4 que serve para outra máquina chegar aqui."""
    try:
        address = ipaddress.ip_address(text)
    except ValueError:
        return False
    return address.version == 4 and not (address.is_loopback or address.is_unspecified)


def local_names(hostname: str, addresses: Iterable[str]) -> list[str]:
    """Monta os nomes do certificado: localhost, 127.0.0.1, ::1, o nome da máquina e os IPs, sem repetir."""
    names = [*FIXED_NAMES, hostname, *addresses]
    return list(dict.fromkeys(name.strip() for name in names if name and name.strip()))


def ensure_certificate(folder: Path, names: Iterable[str], now: datetime) -> TlsFiles:
    """Devolve o certificado da pasta; gera outro se faltar, se vencer em 30 dias ou se os nomes mudaram."""
    wanted = _normalize(names)
    moment = _as_utc(now)
    certfile, keyfile = folder / CERT_NAME, folder / KEY_NAME
    current = _load(certfile, keyfile)
    log = get_logger(LOG_AREA)
    if current is not None and _still_good(current, wanted, moment):
        log.debug("Certificado do HTTPS reaproveitado.", f"nomes={len(wanted)}", code="SVC-TLS-REUSE")
        return _files(certfile, keyfile, current)
    certificate = _generate(folder, wanted, moment)
    dev = f"nomes={', '.join(wanted)} validade_dias={VALID_DAYS}"
    log.info("Certificado do HTTPS gerado.", dev, code="SVC-TLS-NEW")
    return _files(certfile, keyfile, certificate)


def peek_certificate(folder: Path, now: datetime) -> TlsFiles | None:
    """Lê o certificado que já existe, sem gerar nada; None se faltar, não abrir ou não estiver válido."""
    certfile, keyfile = folder / CERT_NAME, folder / KEY_NAME
    moment = _as_utc(now)
    try:
        current = _load(certfile, keyfile)
        if current is None or not current.not_valid_before_utc <= moment < current.not_valid_after_utc:
            return None
        return _files(certfile, keyfile, current)
    except Exception:
        return None


def _as_utc(now: datetime) -> datetime:
    """Converte a hora do relógio do app (local, sem fuso) para UTC."""
    return now.astimezone(UTC)


def _normalize(names: Iterable[str]) -> list[str]:
    """Deixa só os nomes que cabem em um certificado (IP ou nome ASCII), em minúsculas e sem repetir."""
    kept: list[str] = []
    for name in names:
        text = str(name).strip().lower()
        if text and (_is_ip(text) or (text.isascii() and " " not in text)):
            kept.append(str(ipaddress.ip_address(text)) if _is_ip(text) else text)
    return list(dict.fromkeys(kept))


def _is_ip(text: str) -> bool:
    """Diz se o texto é um endereço IP (v4 ou v6)."""
    try:
        ipaddress.ip_address(text)
    except ValueError:
        return False
    return True


def _load(certfile: Path, keyfile: Path) -> Any:
    """Lê o certificado guardado; None se faltar arquivo, se não abrir ou se a chave não for a dele."""
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization

    try:
        certificate = x509.load_pem_x509_certificate(certfile.read_bytes())
        key = serialization.load_pem_private_key(keyfile.read_bytes(), password=None)
        same = key.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        ) == certificate.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        )
    except (OSError, ValueError, TypeError):
        return None
    return certificate if same else None


def _still_good(certificate: Any, wanted: list[str], moment: datetime) -> bool:
    """Diz se o certificado ainda serve: já vale, não vence em 30 dias e tem exatamente os nomes pedidos."""
    if certificate.not_valid_before_utc > moment:
        return False
    if certificate.not_valid_after_utc - moment < timedelta(days=RENEW_DAYS):
        return False
    return set(_names_of(certificate)) == set(wanted)


def _names_of(certificate: Any) -> list[str]:
    """Lê os nomes alternativos do certificado como texto."""
    from cryptography import x509

    try:
        extension = certificate.extensions.get_extension_for_class(x509.SubjectAlternativeName)
    except x509.ExtensionNotFound:
        return []
    names = extension.value
    return [*names.get_values_for_type(x509.DNSName), *map(str, names.get_values_for_type(x509.IPAddress))]


def _generate(folder: Path, wanted: list[str], moment: datetime) -> Any:
    """Cria a chave e o certificado novos e grava os dois (a chave só com permissão do usuário)."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    certificate = _build(key, wanted, moment)
    key_bytes = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    folder.mkdir(parents=True, exist_ok=True)
    _restrict(folder, DIR_MODE)
    _write_private(folder / KEY_NAME, key_bytes)
    _replace(folder / CERT_NAME, certificate.public_bytes(serialization.Encoding.PEM), 0o644)
    return certificate


def _build(key: Any, wanted: list[str], moment: datetime) -> Any:
    """Monta o certificado autoassinado com os nomes alternativos e a validade de 825 dias."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, COMMON_NAME)])
    alternatives = [
        x509.IPAddress(ipaddress.ip_address(name)) if _is_ip(name) else x509.DNSName(name) for name in wanted
    ]
    builder = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(moment - timedelta(days=BACKDATE_DAYS))
        .not_valid_after(moment + timedelta(days=VALID_DAYS))
        .add_extension(x509.SubjectAlternativeName(alternatives), critical=False)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
    )
    return builder.sign(key, hashes.SHA256())


def _write_private(path: Path, data: bytes) -> None:
    """Grava a chave privada em arquivo que já nasce só do usuário e o põe no lugar de uma vez."""
    _replace(path, data, KEY_MODE)


def _replace(path: Path, data: bytes, mode: int) -> None:
    """Grava em um arquivo temporário vizinho (criado já com a permissão) e troca pelo definitivo."""
    temp = path.with_name(path.name + ".novo")
    temp.unlink(missing_ok=True)
    descriptor = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), mode)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
        _restrict(temp, mode)
        os.replace(temp, path)
    except OSError:
        temp.unlink(missing_ok=True)
        raise


def _restrict(path: Path, mode: int) -> None:
    """Aperta a permissão do arquivo ou da pasta (onde o sistema não tem chmod de verdade, segue)."""
    try:
        os.chmod(path, mode)
    except OSError:
        return


def _files(certfile: Path, keyfile: Path, certificate: Any) -> TlsFiles:
    """Monta a resposta com a impressão digital SHA-256 ("AA:BB:...") e o vencimento (UTC)."""
    from cryptography.hazmat.primitives import hashes

    digest = certificate.fingerprint(hashes.SHA256()).hex().upper()
    fingerprint = ":".join(digest[index : index + 2] for index in range(0, len(digest), 2))
    return TlsFiles(certfile, keyfile, fingerprint, certificate.not_valid_after_utc)

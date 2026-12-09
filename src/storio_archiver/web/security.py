"""Segurança da web: papéis, senha com scrypt, checagem de Host e de origem, e cabeçalhos."""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import re
import secrets
from dataclasses import dataclass
from urllib.parse import urlsplit

from fastapi import HTTPException, Request

ROLE_LOCAL = "local"
ROLE_CONTROL = "remote_control"
ROLE_VIEW = "remote_view"
ROLE_RANKS = {ROLE_VIEW: 1, ROLE_CONTROL: 2, ROLE_LOCAL: 3}

PUBLIC_PATHS = ("/health", "/entrar")
PUBLIC_PREFIXES = ("/static/",)
API_PREFIX = "/api/"
SAFE_METHODS = ("GET", "HEAD", "OPTIONS")
LOOPBACK_NAMES = ("localhost", "127.0.0.1", "::1")
PORT_TAIL = re.compile(r"(:[0-9]{1,5})?")

SCRYPT_PREFIX = "scrypt"
SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32
SCRYPT_MAX_COST = 2**21
PASSWORD_MAX_CHARS = 1024
PASSWORD_MIN_CHARS = 8
PASSWORD_SHORT = "short"
PASSWORD_LONG = "long"
PASSWORD_MISMATCH = "mismatch"

CSP = (
    "default-src 'self'; style-src 'self'; script-src 'self'; connect-src 'self'; "
    "img-src 'self' data:; frame-ancestors 'none'"
)
SECURITY_HEADERS = (
    ("Content-Security-Policy", CSP),
    ("X-Content-Type-Options", "nosniff"),
    ("Referrer-Policy", "same-origin"),
    ("X-Frame-Options", "DENY"),
    ("Cross-Origin-Opener-Policy", "same-origin"),
    ("Cross-Origin-Resource-Policy", "same-origin"),
)


def hash_password(password: str, n: int = SCRYPT_N, r: int = SCRYPT_R, p: int = SCRYPT_P) -> str:
    """Gera o hash da senha no formato "scrypt$n$r$p$salt$hash" (salt e hash em hexadecimal)."""
    if not password or len(password) > PASSWORD_MAX_CHARS:
        raise ValueError("A senha não pode ser vazia nem ter mais de 1024 caracteres.")
    salt = secrets.token_bytes(16)
    digest = _scrypt(password, salt, n, r, p, SCRYPT_DKLEN)
    return f"{SCRYPT_PREFIX}${n}${r}${p}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """Confere a senha contra o hash guardado; qualquer formato estranho devolve False."""
    parts = (stored or "").split("$")
    if len(parts) != 6 or parts[0] != SCRYPT_PREFIX or not password or len(password) > PASSWORD_MAX_CHARS:
        return False
    try:
        n, r, p = int(parts[1]), int(parts[2]), int(parts[3])
        salt, expected = bytes.fromhex(parts[4]), bytes.fromhex(parts[5])
        if n < 2 or r < 1 or p < 1 or n * r * p > SCRYPT_MAX_COST or not salt or not expected:
            return False
        digest = _scrypt(password, salt, n, r, p, len(expected))
    except (ValueError, OverflowError, MemoryError):
        return False
    return hmac.compare_digest(digest, expected)


def validate_new_password(password: str, repeat: str) -> str:
    """Confere uma senha nova: "" se serve; senão "short", "long" ou "mismatch" (código, não texto)."""
    if len(password or "") < PASSWORD_MIN_CHARS:
        return PASSWORD_SHORT
    if len(password) > PASSWORD_MAX_CHARS:
        return PASSWORD_LONG
    if not hmac.compare_digest(password.encode("utf-8"), (repeat or "").encode("utf-8")):
        return PASSWORD_MISMATCH
    return ""


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int, dklen: int) -> bytes:
    """Calcula o scrypt com o limite de memória ajustado ao custo pedido."""
    maxmem = 132 * n * r * p + 2**20
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=dklen, maxmem=maxmem)


def tokens_match(given: str | None, expected: str | None) -> bool:
    """Compara dois tokens em tempo constante; vazio nunca confere."""
    if not given or not expected:
        return False
    return hmac.compare_digest(given.encode("utf-8"), expected.encode("utf-8"))


def parse_ip(value: str | None) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    """Lê um endereço IP; IPv4 embutido em IPv6 volta como IPv4; texto inválido vira None."""
    try:
        address = ipaddress.ip_address((value or "").strip().strip("[]"))
    except ValueError:
        return None
    mapped = getattr(address, "ipv4_mapped", None)
    return mapped or address


def is_loopback(client_host: str | None) -> bool:
    """Diz se o endereço do cliente é desta própria máquina (127.0.0.0/8 ou ::1)."""
    address = parse_ip(client_host)
    return bool(address and address.is_loopback)


def hostname_of(host_header: str | None) -> str:
    """Extrai o nome do cabeçalho Host, sem porta e sem colchetes; formato torto vira ""."""
    value = (host_header or "").strip().lower()
    if value.startswith("["):
        name, closing, tail = value[1:].partition("]")
        if not closing or parse_ip(name) is None:
            return ""
    else:
        name, colon, port = value.partition(":")
        tail = colon + port
    return name if PORT_TAIL.fullmatch(tail) else ""


def host_allowed(host_header: str | None, server_ip: str | None) -> bool:
    """Aceita só localhost, 127.0.0.1, ::1 e o IP local do socket que recebeu a conexão."""
    name = hostname_of(host_header)
    if not name:
        return False
    if name in LOOPBACK_NAMES:
        return True
    given, local = parse_ip(name), parse_ip(server_ip)
    return given is not None and given == local


def origin_matches(origin: str | None, referer: str | None, host_header: str | None) -> bool:
    """Confere se o Origin (ou, na falta dele, o Referer) é do mesmo Host da requisição."""
    source = origin or referer
    host = (host_header or "").strip().lower()
    if not source or not host:
        return False
    parts = urlsplit(source)
    return parts.scheme in ("http", "https") and parts.netloc.lower() == host


def is_public(path: str) -> bool:
    """Diz se a rota dispensa papel (/health, /entrar e /static)."""
    return path in PUBLIC_PATHS or path.startswith(PUBLIC_PREFIXES)


def is_api(path: str) -> bool:
    """Diz se a rota é da API (responde JSON em vez de redirecionar)."""
    return path.startswith(API_PREFIX)


def safe_next(value: str | None) -> str:
    """Devolve um caminho local seguro para voltar depois de um POST; o resto vira "/"."""
    target = value or ""
    bad = not target.startswith("/") or target.startswith("//") or "\\" in target or "://" in target
    if bad or any(ord(char) < 32 for char in target):
        return "/"
    return target


@dataclass(frozen=True)
class Access:
    """Quem está fazendo a requisição: papel, sessão, idioma e origem."""

    role: str = ""
    loopback: bool = False
    lang: str = "pt-BR"
    csrf: str = ""
    session_id: str = ""
    client: str = ""
    path: str = "/"

    def allows(self, minimum: str) -> bool:
        """Diz se o papel atual alcança o papel mínimo pedido."""
        return ROLE_RANKS.get(self.role, 0) >= ROLE_RANKS.get(minimum, 99)

    @property
    def can_control(self) -> bool:
        """Diz se a pessoa pode iniciar, parar, varrer e adicionar."""
        return self.allows(ROLE_CONTROL)

    @property
    def is_local(self) -> bool:
        """Diz se é a janela ou o navegador desta máquina."""
        return self.role == ROLE_LOCAL


def access_of(request: Request) -> Access:
    """Devolve o acesso que o guardião calculou para esta requisição (sem papel, se não houver)."""
    access = getattr(request.state, "access", None)
    return access if isinstance(access, Access) else Access()


class RoleGuard:
    """Dependência do FastAPI que exige um papel mínimo."""

    def __init__(self, minimum: str) -> None:
        """Guarda o papel mínimo; papel desconhecido é erro de programação."""
        if minimum not in ROLE_RANKS:
            raise ValueError(f"Papel desconhecido: {minimum!r}")
        self.minimum = minimum

    def __call__(self, request: Request) -> Access:
        """Devolve o acesso ou recusa com 401 (sem sessão) ou 403 (papel insuficiente)."""
        access = access_of(request)
        if not access.role:
            raise HTTPException(status_code=401, detail="Entre para continuar.")
        if not access.allows(self.minimum):
            raise HTTPException(status_code=403, detail="Seu acesso é somente para acompanhar.")
        return access


def require_role(minimum: str) -> RoleGuard:
    """Cria a dependência que exige o papel mínimo: "remote_view", "remote_control" ou "local"."""
    return RoleGuard(minimum)


def guard_of(route: object) -> str | None:
    """Devolve o papel mínimo que a rota declara com require_role; None se ela não declara nenhum."""
    dependant = getattr(route, "dependant", None)
    return None if dependant is None else _guard_in(dependant)


def _guard_in(dependant: object) -> str | None:
    """Procura o primeiro RoleGuard nas dependências (parâmetros e dependencies=[...]), em profundidade."""
    for dependency in getattr(dependant, "dependencies", None) or ():
        call = getattr(dependency, "call", None)
        if isinstance(call, RoleGuard):
            return call.minimum
        inner = _guard_in(dependency)
        if inner is not None:
            return inner
    return None

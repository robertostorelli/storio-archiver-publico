"""Máscara de segredos para log, tela e pacote de suporte."""

from __future__ import annotations

import json
import re
import threading
from collections.abc import Iterable

from storio_archiver.config.model import ID_VISIBLE_CHARS, MASK, SECRET_FIELDS, Settings

MIN_SECRET_LENGTH = 4
# A senha vai até o último "@" antes do servidor e pode ter espaços (awsock://usuário:senha@servidor).
_AWSOCK_RE = re.compile(r"(awsock://[^:@/\s]*:)[^\n]*?(@)(?=[^\s@]*(?:\s|$))")
_PRIVATE_KEY_RE = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|\Z)", re.S
)
_PRIVATE_KEY_MASK = "[chave privada " + MASK + "]"


class Redactor:
    """Troca segredos conhecidos e padrões sensíveis por "***" em qualquer texto."""

    def __init__(self, secrets: Iterable[str] = ()) -> None:
        """Cria o mascarador já com os segredos informados."""
        self._lock = threading.Lock()
        self._entries: tuple[tuple[str, str], ...] = ()
        for secret in secrets:
            self.add(secret)

    def add(self, secret: str, keep: int = 0) -> None:
        """Registra um segredo (ignora vazio e menor que 4 caracteres); `keep` mantém o começo visível."""
        if not secret or len(secret) < MIN_SECRET_LENGTH:
            return
        visible = secret[:keep] if keep and len(secret) > keep * 2 else ""
        with self._lock:
            entries = {text: mask for text, mask in self._entries}
            entries.update(dict.fromkeys(secret_forms(secret), visible + MASK))
            self._entries = tuple(sorted(entries.items(), key=lambda item: -len(item[0])))

    def redact(self, text: str) -> str:
        """Devolve o texto com segredos, senha de awsock:// e chaves privadas mascarados."""
        for secret, mask in self._entries:
            text = text.replace(secret, mask)
        text = _AWSOCK_RE.sub(r"\1" + MASK + r"\2", text)
        return _PRIVATE_KEY_RE.sub(_PRIVATE_KEY_MASK, text)


def secret_forms(secret: str) -> set[str]:
    """Devolve o segredo como ele aparece cru, dentro de um repr() e dentro de um JSON (com e sem \\u)."""
    escaped = (repr(secret), json.dumps(secret), json.dumps(secret, ensure_ascii=False))
    return {secret, *(text[1:-1] for text in escaped)}


def add_settings_secrets(redactor: Redactor, settings: Settings) -> None:
    """Registra no mascarador os segredos de uma configuração (use também quando ela mudar)."""
    for name in SECRET_FIELDS:
        redactor.add(getattr(settings, name))
    redactor.add(settings.spreadsheet_id, keep=ID_VISIBLE_CHARS)


def redactor_for(settings: Settings) -> Redactor:
    """Cria o mascarador com as senhas, o hash da senha web e o ID da planilha (4 primeiros visíveis)."""
    redactor = Redactor()
    add_settings_secrets(redactor, settings)
    return redactor

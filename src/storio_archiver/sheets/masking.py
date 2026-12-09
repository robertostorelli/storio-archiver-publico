"""Máscara própria da planilha: ID da planilha e e-mail da conta de serviço nunca vão inteiros ao log."""

from __future__ import annotations

from storio_archiver.config.model import ID_VISIBLE_CHARS
from storio_archiver.config.redaction import Redactor
from storio_archiver.logs.api import as_text

NO_EMAIL = "N/A"
EMAIL_MARK = "@"


class SheetMasker:
    """Troca o ID da planilha e o e-mail da conta por um texto que mantém só os 4 primeiros caracteres."""

    def __init__(self, spreadsheet_id: object = "") -> None:
        """Cria a máscara já com o ID da planilha (ID com menos de 4 caracteres não é mascarado)."""
        self._redactor = Redactor()
        self.add(spreadsheet_id)

    def add(self, secret: object) -> None:
        """Registra mais um texto a esconder em todas as linhas seguintes deste cliente."""
        text = as_text(secret) if secret is not None else ""
        if text:
            self._redactor.add(text, keep=ID_VISIBLE_CHARS)

    def track_id(self, spreadsheet_id: object) -> None:
        """Põe na máscara o ID em uso agora (o atributo é público e pode ter sido trocado depois)."""
        self.add(spreadsheet_id)

    def add_email(self, email: object) -> bool:
        """Registra o e-mail da conta de serviço; só vale texto com "@" (o resto não é e-mail)."""
        text = as_text(email) if email is not None else ""
        if EMAIL_MARK not in text:
            return False
        self.add(text)
        return True

    def text(self, value: object) -> str:
        """Devolve o valor como texto, com o ID, o e-mail, senhas de awsock e chaves mascarados."""
        return self._redactor.redact(as_text(value))

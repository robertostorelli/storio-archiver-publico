"""Testes do filtro que explica a queda de SSH ocioso registrada pelo paramiko."""

from __future__ import annotations

import logging

from storio_archiver.logs.third_party import SSH_DROP_CODE, SshDropFilter

DROP = "Socket exception: Foi forçado o cancelamento de uma conexão existente pelo host remoto (10054)"


def _record(name: str, level: int, msg: str) -> logging.LogRecord:
    """Cria uma linha de log como a do paramiko."""
    return logging.LogRecord(name, level, __file__, 1, msg, (), None)


def test_socket_drop_becomes_explained_warning() -> None:
    """O ERROR 10054 vira WARNING com código, explicação e a mensagem original no detalhe."""
    record = _record("paramiko.transport", logging.ERROR, DROP)
    assert SshDropFilter().filter(record)
    assert (record.levelno, record.levelname) == (logging.WARNING, "WARNING")
    assert record.code == SSH_DROP_CODE  # type: ignore[attr-defined]
    assert "abre outra sozinho" in record.getMessage()
    assert DROP in record.dev  # type: ignore[attr-defined]


def test_other_lines_stay_as_they_are() -> None:
    """Outros erros do paramiko e linhas de outras bibliotecas passam sem mudança."""
    for record in (
        _record("paramiko.transport", logging.ERROR, "Authentication failed."),
        _record("paramiko.transport", logging.INFO, DROP),
        _record("gspread", logging.ERROR, DROP),
    ):
        level, msg = record.levelno, record.msg
        assert SshDropFilter().filter(record)
        assert (record.levelno, record.msg) == (level, msg)

"""Testes dos níveis de log e do catálogo de códigos."""

from __future__ import annotations

import logging
import re

import pytest

from storio_archiver.logs import codes
from storio_archiver.logs.levels import (
    LEVEL_NAMES,
    SUCCESS,
    TRACE,
    level_from_name,
    level_name,
    register_levels,
)


def test_niveis_novos_ficam_entre_os_do_python():
    assert TRACE == 5 and SUCCESS == 25
    assert TRACE < logging.DEBUG < logging.INFO < SUCCESS < logging.WARNING
    assert LEVEL_NAMES == ("TRACE", "DEBUG", "INFO", "SUCCESS", "WARNING", "ERROR", "CRITICAL")


def test_register_levels_pode_repetir():
    register_levels()
    register_levels()
    assert logging.getLevelName(TRACE) == "TRACE"
    assert logging.getLevelName(SUCCESS) == "SUCCESS"


@pytest.mark.parametrize(
    ("nome", "numero"),
    [
        ("trace", TRACE),
        ("SUCCESS", SUCCESS),
        ("warning", logging.WARNING),
        (" Debug ", logging.DEBUG),
        ("warn", logging.WARNING),
        ("fatal", logging.CRITICAL),
        ("Info", logging.INFO),
        ("ERROR", logging.ERROR),
    ],
)
def test_level_from_name_aceita_qualquer_caixa(nome, numero):
    assert level_from_name(nome) == numero


def test_level_from_name_recusa_nome_desconhecido_em_portugues():
    with pytest.raises(ValueError, match="Nível de log desconhecido"):
        level_from_name("verboso")


def test_level_name_devolve_o_nome_oficial():
    assert [level_name(level_from_name(nome)) for nome in LEVEL_NAMES] == list(LEVEL_NAMES)
    assert level_name(0) == "TRACE"
    assert level_name(15) == "DEBUG"
    assert level_name(99) == "CRITICAL"


def test_catalogo_tem_os_codigos_do_m0():
    esperados = {
        "APP-START",
        "APP-STOP",
        "CONFIG-LOADED",
        "CONFIG-MISSING",
        "CONFIG-CHANGED",
        "LOG-LEVEL-CHANGED",
        "WEB-START",
        "WEB-LOGIN-OK",
        "WEB-LOGIN-FAIL",
        "WEB-ACTION",
    }
    assert esperados <= set(codes.CODES)


def test_catalogo_e_bem_formado():
    formato = re.compile(r"^[A-Z0-9]+(-[A-Z0-9]+)+$")
    for code, info in codes.CODES.items():
        assert formato.match(code), code
        assert info["level"] in LEVEL_NAMES, code
        assert info["pt"].strip() and info["en"].strip(), code
        assert info["pt"] != info["en"], code


def test_describe_por_idioma_e_codigo_desconhecido():
    assert codes.describe("APP-START", "pt-BR") == "O app foi aberto."
    assert codes.describe("APP-START") == "O app foi aberto."
    assert codes.describe("APP-START", "en-US") == "The app started."
    assert codes.describe("APP-START", "EN") == "The app started."
    assert codes.describe("NAO-EXISTE", "pt-BR") == ""
    assert codes.is_known("WEB-ACTION") and not codes.is_known("NAO-EXISTE")
    assert codes.level_of("WEB-LOGIN-FAIL") == "WARNING" and codes.level_of("NAO-EXISTE") == ""

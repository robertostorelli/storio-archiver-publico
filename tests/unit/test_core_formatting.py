"""Formatações herdadas da tela do legado (core/formatting.py)."""

from __future__ import annotations

import pytest

from storio_archiver.core.formatting import format_bytes_br, format_eta, format_gb, format_thousands_br


@pytest.mark.parametrize(
    ("segundos", "esperado"),
    [
        (0, "Finalizado"),
        (-5, "Finalizado"),
        (-0.1, "Finalizado"),
        (0.4, "00:00"),
        (1, "00:01"),
        (59.9, "00:59"),
        (60, "01:00"),
        (3599, "59:59"),
        (3600, "01:00:00"),
        (3661, "01:01:01"),
        (86399, "23:59:59"),
        (360000, "100:00:00"),
    ],
)
def test_tempo_restante(segundos: float, esperado: str) -> None:
    """format_eta segue gui.py:957-964: "Finalizado" até zero, MM:SS abaixo de uma hora, senão HH:MM:SS."""
    assert format_eta(segundos) == esperado


def test_tempo_restante_invalido_falha_como_no_legado() -> None:
    """Preservado: NaN e infinito não são tratados (int() levanta), como na tela do legado."""
    with pytest.raises(ValueError):
        format_eta(float("nan"))
    with pytest.raises(OverflowError):
        format_eta(float("inf"))


def test_gb_com_uma_casa() -> None:
    """format_gb segue gui.py:1000-1001: bytes divididos por 1024³ com uma casa decimal."""
    assert format_gb(0) == "0.0 GB"
    assert format_gb(1024**3) == "1.0 GB"
    assert format_gb(int(310.14 * 1024**3)) == "310.1 GB"
    assert format_gb(1024**3 // 10 + 1) == "0.1 GB"


def test_bytes_com_ponto_de_milhar() -> None:
    """format_bytes_br segue scanner.py:621 e 632: ponto como separador de milhar e o sufixo " B"."""
    assert format_thousands_br(0) == "0" and format_thousands_br(999) == "999"
    assert format_thousands_br(1000) == "1.000" and format_thousands_br(140660178944) == "140.660.178.944"
    assert format_bytes_br(7600) == "7.600 B" and format_bytes_br(1) == "1 B"
    assert format_bytes_br(-1234567) == "-1.234.567 B"

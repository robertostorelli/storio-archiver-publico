"""Unidade: contas do monitor (p5/ops/telemetry.py): velocidade, bytes, percentual e tempo restante."""

from __future__ import annotations

import pytest

from storio_archiver.p5.ops.telemetry import (
    base_duration,
    bytes_from_report,
    compute_sample,
    estimate_eta,
    measure_bytes,
    measure_percent,
    measure_speed,
    simulated_eta,
    speed_from_text,
)

MIB = 1024 * 1024
GIB = 1024**3


def test_base_duration() -> None:
    """Duração estimada = bytes / (MB/s configurados) + arquivos x custo por arquivo."""
    assert base_duration(120 * MIB, 0, 120.0, 0.05) == 1.0
    assert base_duration(0, 100, 120.0, 0.05) == 5.0
    assert base_duration(240 * MIB, 10, 120, 0.5) == 7.0
    assert base_duration(0, 0, 120.0, 0.05) == 0.0
    assert base_duration(120 * MIB, 0, -120.0, 0.0) == -1.0


@pytest.mark.parametrize("speed", [0, 0.0])
def test_base_duration_com_velocidade_zero_divide_por_zero(speed: float) -> None:
    """Preservado: velocidade configurada zero levanta ZeroDivisionError (o legado não protege)."""
    with pytest.raises(ZeroDivisionError):
        base_duration(GIB, 1, speed, 0.05)


def test_simulated_eta() -> None:
    """Em 0 % o que falta é a estimativa inteira; depois, proporcional ao que falta."""
    assert simulated_eta(200.0, 0) == 200.0
    assert simulated_eta(200.0, 10) == 180.0
    assert simulated_eta(200.0, 100) == 0.0


@pytest.mark.parametrize(
    ("text", "speed"),
    [
        ("198.38 MB/sec", 198.38),
        ("198.38 MB/s", 198.38),
        ("198,38 MB/s", 198.38),
        ("rate: 80.5mb/s", 80.5),
        ("2 GB/sec", 2048.0),
        ("1,5 gb/s", 1536.0),
        ("512 KB/s", 0.5),
        ("1024kb/sec", 1.0),
        ("10 MB/s e depois 99 MB/s", 10.0),
        ("P5_MON|running|1024|1|taxa 7 MB/s", 7.0),
        ("0 MB/s", 0.0),
        ("1.2.3 MB/s", 0.0),
        (", MB/s", 0.0),
        ("12 MB", 0.0),
        ("12 MB/min", 0.0),
        ("12 TB/s", 0.0),
        ("", 0.0),
        ("5 MB/second", 5.0),
    ],
)
def test_speed_from_text(text: str, speed: float) -> None:
    """Lê "número + KB|MB|GB + /s ou /sec" (primeira ocorrência) e devolve MB/s; inválido vale 0."""
    assert speed_from_text(text) == pytest.approx(speed)


def test_measure_speed_prefere_o_texto_do_p5() -> None:
    """Com velocidade no texto, a variação de KB e a média nem são consideradas."""
    assert measure_speed("50 MB/s", 2048, 1024, 10.0, 20.0, 20.0) == (50.0, "texto do P5")
    assert measure_speed("50 MB/s", 0, None, None, 20.0, 20.0) == (50.0, "texto do P5")


def test_measure_speed_por_variacao_de_kb() -> None:
    """Sem texto, usa (KB novos / 1024) / segundos desde o ciclo anterior."""
    speed, source = measure_speed("", 3072, 1024, 10.0, 12.0, 100.0)
    assert speed == pytest.approx(1.0) and source == "variação de KB entre ciclos"


@pytest.mark.parametrize(
    ("last_kb", "last_time", "now"),
    [(None, None, 20.0), (2048, 10.0, 20.0), (4096, 10.0, 20.0), (1024, 20.0, 20.0), (1024, 30.0, 20.0)],
)
def test_measure_speed_cai_na_media(last_kb: int | None, last_time: float | None, now: float) -> None:
    """Sem ciclo anterior, sem KB novo ou sem tempo decorrido entre ciclos: média desde o início."""
    speed, source = measure_speed("", 2048, last_kb, last_time, now, 4.0)
    assert speed == pytest.approx(0.5) and source == "média desde o início"


def test_measure_speed_sem_dado() -> None:
    """Sem KB gravado (ou sem tempo decorrido) e sem texto, a velocidade fica em zero."""
    assert measure_speed("", 0, 1024, 10.0, 20.0, 20.0) == (0.0, "sem dado")
    assert measure_speed("", -5, None, None, 20.0, 20.0) == (0.0, "sem dado")
    assert measure_speed("", 2048, None, None, 20.0, 0.0) == (0.0, "sem dado")
    assert measure_speed("0 MB/s", 0, None, None, 20.0, 20.0) == (0.0, "sem dado")


@pytest.mark.parametrize(
    ("report", "expected"),
    [
        ("151.34 GB written", int(151.34 * GIB)),
        ("2 TB", 2 * 1024**4),
        ("500 MB", 500 * MIB),
        ("512,5 mb", int(512.5 * MIB)),
        ("120 MB/sec", 0),
        ("120 MB /s", 0),
        ("120 MB/sec e 3 GB", 3 * GIB),
        ("3 GB a 120 MB/sec", 3 * GIB),
        ("1.2.3 GB", 0),
        ("12 KB", 0),
        ("", 0),
        ("0 GB", 0),
        ("7GBx", 7 * GIB),
    ],
)
def test_bytes_from_report(report: str, expected: int) -> None:
    """Lê o primeiro "número + TB|GB|MB" que não seja velocidade; inválido ou ausente vale 0."""
    assert bytes_from_report(report) == expected


def test_measure_bytes() -> None:
    """KB do job vezes 1024 tem prioridade; com KB zero (ou negativo) vale o texto do report."""
    assert measure_bytes(2048, "9 GB") == (2048 * 1024, "totalkbytes do job")
    assert measure_bytes(0, "1 GB") == (GIB, "texto do report")
    assert measure_bytes(-7, "1 GB") == (GIB, "texto do report")
    assert measure_bytes(0, "sem número") == (0, "sem dado")


@pytest.mark.parametrize(
    ("total", "current", "report", "status", "pct"),
    [
        (1000, 500, "", "running", 50),
        (1000, 999, "", "running", 99),
        (1000, 1000, "", "running", 99),
        (1000, 5000, "", "running", 99),
        (1000, 1, "", "running", 0),
        (0, 500, "", "running", 0),
        (1000, 0, "", "running", 0),
        (1000, 500, "progress 45%", "running", 50),
        (1000, 500, "progress 80%", "running", 80),
        (1000, 500, "150% of estimate", "running", 150),
        (0, 0, "Percent Done: 77", "running", 77),
        (0, 0, "percent   done:12", "running", 12),
        (0, 0, "10% depois 90%", "running", 10),
        (0, 0, "percent done: 5 e 60%", "running", 60),
        (1000, 500, "", "completed", 100),
        (0, 0, "3%", "finished", 100),
        (1000, 5000, "150%", "completed", 100),
        (-10, 5, "", "running", 0),
    ],
)
def test_measure_percent(total: int, current: int, report: str, status: str, pct: int) -> None:
    """Bytes/total com teto 99, depois o maior entre isso e o "%" do report; job concluído vale 100."""
    assert measure_percent(total, current, report, status)[0] == pct


def test_measure_percent_diz_a_origem() -> None:
    """A origem do percentual acompanha o número, para o log de decisão."""
    assert measure_percent(1000, 500, "", "running")[1] == "bytes gravados / total (teto 99)"
    assert measure_percent(1000, 500, "80%", "running")[1] == "percentual escrito no report"
    assert measure_percent(1000, 500, "10%", "running")[1] == "bytes gravados / total (teto 99)"
    assert measure_percent(0, 0, "", "running")[1] == "sem dado"
    assert measure_percent(0, 0, "", "completed")[1] == "status de conclusão"


@pytest.mark.parametrize(
    ("speed", "total", "current", "pct", "elapsed", "base", "eta", "source"),
    [
        (10.0, 100 * MIB, 50 * MIB, 50, 5.0, 99.0, 5, "bytes restantes / velocidade"),
        (10.0, 100 * MIB, 500 * MIB, 99, 5.0, 99.0, 0, "bytes restantes / velocidade"),
        (0.3, 100 * MIB, 0, 0, 5.0, 99.0, 333, "bytes restantes / velocidade"),
        (10.0, 0, 0, 25, 30.0, 99.0, 90, "proporção do percentual"),
        (0.0, 100 * MIB, 0, 25, 30.0, 99.0, 90, "proporção do percentual"),
        (0.0, 100 * MIB, 0, 150, 30.0, 99.0, -10, "proporção do percentual"),
        (0.0, 100 * MIB, 0, 0, 30.0, 99.9, 69, "duração estimada pela configuração"),
        (0.0, 100 * MIB, 0, 0, 300.0, 99.9, 0, "duração estimada pela configuração"),
        (0.0, 100 * MIB, 0, 50, 0.0, 10.0, 10, "duração estimada pela configuração"),
        (-5.0, 100 * MIB, 0, 0, 1.0, -3.0, 0, "duração estimada pela configuração"),
    ],
)
def test_estimate_eta(
    speed: float, total: int, current: int, pct: int, elapsed: float, base: float, eta: int, source: str
) -> None:
    """Falta/velocidade quando há velocidade e total; senão proporção do percentual; senão a estimativa."""
    assert estimate_eta(speed, total, current, pct, elapsed, base) == (eta, source)


def test_compute_sample_junta_as_quatro_contas() -> None:
    """Um ciclo completo: velocidade do texto, bytes do job, percentual pelos bytes e tempo pelo que falta."""
    out_mon = "P5_MON|running|51200|10|100 MB/s 10%"
    sample = compute_sample(
        out_mon, "100 MB/s 10%", "running", 51200, None, None, 1000.0, 20.0, 100 * MIB, 999.0
    )
    assert sample.elapsed == 20.0
    assert (sample.speed_mb, sample.speed_source) == (100.0, "texto do P5")
    assert (sample.current_bytes, sample.bytes_source) == (50 * MIB, "totalkbytes do job")
    assert (sample.pct, sample.pct_source) == (50, "bytes gravados / total (teto 99)")
    assert (sample.eta, sample.eta_source) == (0, "bytes restantes / velocidade")


def test_compute_sample_velocidade_vem_da_saida_inteira_e_bytes_do_report() -> None:
    """Preservado: a velocidade é procurada na saída inteira; bytes e percentual, só no report."""
    out_mon = "taxa 20 MB/s 90%\nP5_MON|running|0|0|2 GB"
    sample = compute_sample(out_mon, "2 GB", "running", 0, None, None, 0.0, 10.0, 4 * GIB, 0.0)
    assert sample.speed_mb == 20.0
    assert sample.current_bytes == 2 * GIB and sample.pct == 50
    assert sample.eta == int(2 * GIB / (20.0 * MIB))

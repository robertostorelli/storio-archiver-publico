"""Porte dos 8 testes de legado/Bufalos/test_v2_features.py, agora com pytest e contra os módulos novos.

Cada teste mantém as verificações do original, na mesma ordem. O que muda é só de onde vêm as peças:
`FolderScanner` de `scanner/service.py`, o rastreador P5 por instância, os status de `sheets/statuses.py`,
a telemetria de `p5/ops/telemetry.py` e o `SheetClient` no lugar do `SpreadsheetReader`.
"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from storio_archiver.p5.ops import telemetry
from storio_archiver.p5.tcl.parsers import parse_monitor_output
from storio_archiver.scanner import sorting
from storio_archiver.scanner.service import FolderScanner
from storio_archiver.sheets import SheetClient, SheetDeps
from storio_archiver.sheets.statuses import target_statuses

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_path_conversion() -> None:
    """Teste 1: conversão de caminhos 1:1 (Windows -> volume do P5)."""
    scanner = FolderScanner(writer=None, dry_run=True)
    test_paths = [
        (
            "Y:\\01_CLIENTE_A\\260922_CLIENTE_A_CAMPANHA",
            "/Volumes/volume_ocf/01_CLIENTE_A/260922_CLIENTE_A_CAMPANHA",
        ),
        (
            "Y:/01_CLIENTE_A/260922_CLIENTE_A_CAMPANHA",
            "/Volumes/volume_ocf/01_CLIENTE_A/260922_CLIENTE_A_CAMPANHA",
        ),
        ("D:\\PROJETOS\\VIDEO_01", "/Volumes/volume_ocf/PROJETOS/VIDEO_01"),
    ]
    for input_p, expected in test_paths:
        res = scanner.convert_path(input_p)
        assert res == expected, f"Falha na conversão: {res} != {expected}"


def test_parse_input() -> None:
    """Teste 2: parse da entrada colada (várias linhas, aspas, pasta individual e hierarquia)."""
    scanner = FolderScanner(writer=None, dry_run=True)
    multi_input = """
    "Y:\\01_CLIENTE_A\\260922_CLIENTE_A_CAMPANHA"
    Y:\\01_CLIENTE_A\\260923_CLIENTE_A_TESTE
    'Y:\\02_CLIENTE\\PROJETO_A'
    """
    paths = scanner.parse_input_paths(multi_input)
    assert len(paths) == 3, f"Esperado 3 caminhos, obtido {len(paths)}"
    assert paths[0] == "Y:\\01_CLIENTE_A\\260922_CLIENTE_A_CAMPANHA"

    single_p = "Y:\\01_CLIENTE_A\\260922_CLIENTE_A_CAMPANHA"
    p_exact = scanner.parse_input_paths(single_p, expand_subdirs=False)
    assert len(p_exact) == 1 and p_exact[0] == single_p

    assert scanner.is_drive_root("Y:\\") is True
    assert scanner.is_drive_root("Y:/") is True
    assert scanner.is_drive_root("Y:\\00_NOVOS_NEGOCIOS") is False

    assert scanner.is_project_folder("Y:\\00_NOVOS_NEGOCIOS\\250315_PROGRAMA_Z_MARCO") is True
    assert scanner.is_project_folder("Y:\\00_NOVOS_NEGOCIOS") is False

    p_proj = "Y:\\00_NOVOS_NEGOCIOS\\250315_PROGRAMA_Z_MARCO"
    res_proj = scanner.parse_input_paths(p_proj)
    assert len(res_proj) == 1 and res_proj[0] == p_proj

    # No legado o P5Tracker era estado global de classe; agora é o rastreador da instância em uso.
    snap = scanner.tracker.get_snapshot()
    assert "current_action" in snap


def test_scan_and_compare_mock() -> None:
    """Teste 3: varredura e comparação tripla (local x P5 x planilha) em modo simulado."""
    scanner = FolderScanner(writer=None, dry_run=True)
    mock_df = pd.DataFrame(
        [
            {"Caminho no Servidor": "Y:\\01_CLIENTE_A\\260227_MAKING_OFF_CONVIDADO", "Status": "Concluido"},
            {"Caminho no Servidor": "Y:\\01_CLIENTE_A\\260922_CLIENTE_A_CAMPANHA", "Status": "Processando"},
        ]
    )
    input_text = """
    Y:\\01_CLIENTE_A\\260227_MAKING_OFF_CONVIDADO
    Y:\\01_CLIENTE_A\\260922_CLIENTE_A_CAMPANHA
    Y:\\01_CLIENTE_A\\NOVA_PASTA_NAO_GRAVADA
    """
    records = scanner.scan_and_compare(input_text, df_sheet=mock_df)
    assert len(records) == 3, f"Esperado 3 registros, obtido {len(records)}"
    rec_concluido, rec_processando, rec_novo = records

    assert rec_concluido["in_sheet"] is True
    assert rec_concluido["sheet_status"] == "Concluido"
    assert rec_concluido["is_p5_indexed"] is True, (
        "Item concluído na planilha deve ser reconhecido como logado"
    )
    assert rec_concluido["selected"] is False, "Item já concluído não deve ser recomendado para seleção"
    assert "Logado" in rec_concluido["p5_status_str"]
    assert "(Concluído Planilha)" not in rec_concluido["p5_status_str"]
    assert "archive_date" in rec_concluido
    assert "archive_size" in rec_concluido
    assert "lto_tape" in rec_concluido

    assert rec_processando["in_sheet"] is True
    assert rec_processando["sheet_status"] == "Processando"

    assert rec_novo["in_sheet"] is False
    assert rec_novo["sheet_status"] == "Não Cadastrado"
    assert rec_novo["selected"] is True
    assert rec_novo["is_p5_indexed"] is False


def test_autologagem_in_target_statuses() -> None:
    """Teste 4: o status "AutoLogagem" é reconhecido pela automação."""
    statuses = target_statuses(False)
    assert "autologagem" in statuses
    assert statuses == ["processar", "autologagem"]


def test_sheet_unicode_and_quotes_matching() -> None:
    """Teste 5: correspondência com aspas na célula, acento decomposto (NFD) e nome de pasta."""
    scanner = FolderScanner(writer=None, dry_run=True)
    mock_df = pd.DataFrame(
        [
            {"Caminho": '"Y:\\01_CLIENTE_A\\260922_CLIENTE_A_CAMPANHA"', "Status": "Concluido"},
            {"Caminho": "Y:\\00_NOVOS_NEGOCIOS\\260226_PRE\u0301-LIGHT_CONVIDADO", "Status": "Concluido"},
        ]
    )
    input_text = """
    Y:\\01_CLIENTE_A\\260922_CLIENTE_A_CAMPANHA
    Y:\\00_NOVOS_NEGOCIOS\\260226_PRÉ-LIGHT_CONVIDADO
    """
    records = scanner.scan_and_compare(input_text, df_sheet=mock_df)
    assert len(records) == 2

    assert records[0]["in_sheet"] is True
    assert records[0]["sheet_status"] == "Concluido"
    assert records[0]["is_p5_indexed"] is True

    assert records[1]["in_sheet"] is True
    assert records[1]["sheet_status"] == "Concluido"
    assert records[1]["is_p5_indexed"] is True


def test_sorting_and_metadata_columns() -> None:
    """Teste 6: metadados do archive (data, tamanho e fita/job) e ordenação cronológica."""
    scanner = FolderScanner(writer=None, dry_run=True)
    mock_df = pd.DataFrame(
        [
            {
                "Caminho": "Y:\\01_CLIENTE_A\\260922_CLIENTE_A_CAMPANHA",
                "Status": "Concluido",
                "Job ID": "11651",
                "Data": "22/09/2026",
                "Tamanho": "131 GB",
            },
            {
                "Caminho": "Y:\\00_NOVOS_NEGOCIOS\\260729_CLIENTE_C_DELEGACIA",
                "Status": "Concluido",
                "Job ID": "11267",
                "Data": "04/08/2026",
                "Tamanho": "580 GB",
            },
        ]
    )
    input_text = """
    Y:\\01_CLIENTE_A\\260922_CLIENTE_A_CAMPANHA
    Y:\\00_NOVOS_NEGOCIOS\\260729_CLIENTE_C_DELEGACIA
    """
    records = scanner.scan_and_compare(input_text, df_sheet=mock_df)
    assert len(records) == 2
    r1, r2 = records

    assert r1["lto_tape"] in ("11651", "LTO_MOCK_001")
    assert r2["lto_tape"] in ("11267", "LTO_MOCK_001")
    assert r2["archive_date"] == "04/08/2026"
    assert r2["archive_size"] in ("-- (Tam. P5 N/D)", "-- (P5 Offline)", "--") or "B" in r2["archive_size"]

    sorted_asc = sorted(records, key=_parse_d)
    assert sorted_asc[0]["folder_name"] == "260729_CLIENTE_C_DELEGACIA"  # 04/08/2026 vem antes de 22/09/2026
    # A mesma ordem sai da ordenação nova da tabela (coluna "Data Archive", crescente).
    assert (
        sorting.sort_records(list(records), "archive_date")[0]["folder_name"] == "260729_CLIENTE_C_DELEGACIA"
    )


def _parse_d(rec: dict[str, Any]) -> float:
    """Chave de data usada no teste 6 do legado (dd/mm/aaaa; inválida vale zero)."""
    try:
        return datetime.strptime(rec.get("archive_date", ""), "%d/%m/%Y").timestamp()
    except Exception:
        return 0.0


def test_quick_folder_stats_and_batch_query(monkeypatch: pytest.MonkeyPatch) -> None:
    """Teste 7: estatísticas rápidas com os.scandir e consulta em lote com callback."""
    scanner = FolderScanner(writer=None, dry_run=True)

    # O original media a pasta "src" do projeto a partir da pasta de trabalho.
    monkeypatch.chdir(REPO_ROOT)
    file_count, size_bytes, size_gb = scanner.get_quick_folder_stats("src")
    assert file_count > 0
    assert size_bytes > 0
    assert size_gb == round(size_bytes / (1024**3), 2)

    called_batches: list[str] = []
    res = scanner.query_p5_indexing(
        ["/Volumes/volume_ocf/proj1", "/Volumes/volume_ocf/proj2"],
        progress_callback=lambda pct, max_pct, msg: called_batches.append(msg),
    )
    assert len(res) == 2
    assert called_batches == []  # em simulação não há lote enviado ao P5 (igual ao legado)


def test_telemetry_and_live_status() -> None:
    """Teste 8: telemetria de velocidade do P5 e revalidação do status de uma linha em tempo real."""
    # 1. Extração de velocidade e tamanho gravado do report do P5.
    sample_report = "Total: 57 files/folders 151.34 GB | 198.38 MB/sec"
    m_speed = re.search(r"([\d.,]+)\s*([KMG]B/(?:s|sec))", sample_report, re.IGNORECASE)
    assert m_speed is not None
    speed_mb = float(m_speed.group(1).replace(",", "."))
    assert speed_mb == 198.38
    assert telemetry.speed_from_text(sample_report) == 198.38

    m_transf = re.search(r"([\d.,]+)\s*(TB|GB|MB)(?!\s*/(?:s|sec))", sample_report, re.IGNORECASE)
    assert m_transf is not None
    val_tr = float(m_transf.group(1).replace(",", "."))
    assert val_tr == 151.34
    assert telemetry.bytes_from_report(sample_report) == int(151.34 * (1024**3))

    total_bytes = 310.1 * (1024**3)
    curr_bytes = val_tr * (1024**3)
    pct = int((curr_bytes / total_bytes) * 100)
    assert pct == 48
    assert telemetry.measure_percent(int(total_bytes), int(curr_bytes), "", "running")[0] == 48

    # 2. Formato real emitido pelo P5 no print de produção.
    live_p5_output = "0\n0\n0\n0\nP5_MON|running|19094528|32|Total: 32 files/folders 18.21 GB @ 284.00 MB/sec"
    m_live_speed = re.search(r"([\d.,]+)\s*([KMG]B/(?:s|sec))", live_p5_output, re.IGNORECASE)
    assert m_live_speed is not None
    p5_speed = float(m_live_speed.group(1).replace(",", "."))
    assert p5_speed == 284.00
    assert telemetry.speed_from_text(live_p5_output) == 284.00
    reading = parse_monitor_output(live_p5_output)
    assert (reading.status, reading.current_kb, reading.current_files) == ("running", 19094528, 32)

    # 3. O leitor da planilha tem o método get_status_of_row.
    reader = SheetClient(spreadsheet_id="test", page_name="Ingest", deps=SheetDeps(gspread=None, env={}))
    assert hasattr(reader, "get_status_of_row")

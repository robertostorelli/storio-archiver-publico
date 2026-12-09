"""Serviço de varredura: exportação CSV e texto tabulado, iguais aos da tela do legado (área B)."""

from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Any

import pytest
from scan_service_support import WAIT, Kit, make_kit, make_record

from storio_archiver.logs.levels import SUCCESS
from storio_archiver.scanner import export

CABECALHO = [
    "Pasta / Projeto",
    "Status P5",
    "Status Planilha",
    "Data Archive",
    "Tam. Archive (Bytes)",
    "Fita / Job",
    "Tam. Origem (Bytes)",
    "Arquivos",
    "Caminho Completo (Windows)",
    "Caminho P5",
]


def csv_do_legado(registros: list[dict[str, Any]]) -> bytes:
    """Refaz, linha por linha, o que gui.py:801-852 gravava no arquivo (UTF-8 com BOM, ";" e aspas)."""
    linhas = [";".join(f'"{h}"' for h in CABECALHO)]
    for rec in registros:
        dados = [
            rec.get("folder_name", ""),
            rec.get("p5_status_str", ""),
            rec.get("sheet_status", ""),
            rec.get("archive_date", ""),
            str(rec.get("archive_size_bytes", 0)) if rec.get("archive_size_bytes", 0) > 0 else "",
            rec.get("lto_tape", ""),
            str(rec.get("size_bytes", 0)) if rec.get("size_bytes", 0) > 0 else "",
            str(rec.get("file_count", 0)),
            rec.get("local_path", ""),
            rec.get("p5_path", ""),
        ]
        linhas.append(";".join(f'"{str(c).replace(chr(34), chr(34) + chr(34))}"' for c in dados))
    return ("\n".join(linhas) + "\n").encode("utf-8-sig")


def pronto(root: Path, registros: list[dict[str, Any]] | None = None) -> Kit:
    """Devolve o serviço com uma varredura concluída."""
    kit = make_kit(root, registros)
    kit.scan()
    kit.seen.clear()
    return kit


def test_csv_nome_e_linha_de_log(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    kit = pronto(tmp_path)
    registros = kit.factories.scripted.records
    with caplog.at_level(logging.DEBUG, logger="storio.archiver"):
        resultado = kit.service.export_csv(origin="rede 192.0.2.7")
    assert resultado is not None
    nome, dados, linhas = resultado
    assert nome == "varredura_storio_20260101_120000.csv"  # o relógio do runtime, não o do sistema
    assert nome == export.default_csv_filename(kit.runtime.clock.now())
    assert linhas == 1  # só a linha marcada
    assert dados == export.build_csv_bytes(export.rows_to_export(registros))
    assert dados == csv_do_legado([registros[0]])
    assert dados.startswith(b"\xef\xbb\xbf") and dados.endswith(b"\n") and b"\r" not in dados
    texto = dados.decode("utf-8-sig").splitlines()
    assert len(texto) == 2 and texto[0].count(";") == 9
    da_tela = [r for r in caplog.records if r.name == "storio.archiver.ui"]
    assert len(da_tela) == 1 and da_tela[0].levelno == SUCCESS
    assert da_tela[0].getMessage() == f"[VARREDURA] 1 linhas exportadas para CSV: {nome}."  # gui.py:869
    assert da_tela[0].code == "SVC-EXPORT-CSV" and "origem=rede 192.0.2.7" in da_tela[0].dev
    assert kit.seen.events == [] and kit.rev() == 2  # exportar não muda o estado


def test_selecionadas_ou_todas(tmp_path: Path) -> None:
    kit = pronto(tmp_path)
    registros = kit.factories.scripted.records
    assert kit.service.select("none") == "ok"
    nome, dados, linhas = kit.service.export_csv()  # type: ignore[misc]
    assert linhas == 4 and dados == csv_do_legado(registros)  # nenhuma marcada: vão todas
    assert kit.service.snapshot()["export_text"] == "todos os 4 itens da varredura"
    assert kit.service.toggle(1, kit.rev()) == "ok" and kit.service.toggle(3, kit.rev()) == "ok"
    nome, dados, linhas = kit.service.export_csv()  # type: ignore[misc]
    assert linhas == 2 and dados == csv_do_legado([registros[1], registros[3]])
    assert kit.service.snapshot()["export_text"] == "2 item(ns) selecionado(s)"
    assert kit.service.sort("folder") == "ok"  # a exportação segue a ordem que a pessoa está vendo
    nome, dados, linhas = kit.service.export_csv()  # type: ignore[misc]
    assert dados == csv_do_legado([registros[0], registros[2]])
    assert [r["folder_name"] for r in (registros[0], registros[2])] == ["230909_delta", "250301_CHARLIE"]


def test_csv_byte_a_byte_com_aspas_acentos_e_separadores(tmp_path: Path) -> None:
    registros = [
        make_record('260105_"ALFA"; final', lto_tape="LTO;001", archive_size_bytes=5, size_bytes=0),
        make_record("250301_AÇÃO\tcom tab", local_path="Y:\\01\\AÇÃO\nlinha", file_count=0, size_bytes=7),
        make_record("240101_vazio", archive_date="", p5_path="", archive_size_bytes=0),
    ]
    kit = pronto(tmp_path, registros)
    nome, dados, linhas = kit.service.export_csv()  # type: ignore[misc]
    assert linhas == 3 and dados == csv_do_legado(registros)
    assert b'"260105_""ALFA""; final"' in dados and b'"LTO;001";"";' in dados
    assert "AÇÃO".encode() in dados
    tabulado = kit.service.export_tsv()
    assert tabulado == export.build_tsv_text(registros)
    linhas_tsv = tabulado.split("\n")  # type: ignore[union-attr]
    assert len(linhas_tsv) == 4 and all(linha.count("\t") == 9 for linha in linhas_tsv)
    assert "250301_AÇÃO com tab" in linhas_tsv[2] and "Y:\\01\\AÇÃO linha" in linhas_tsv[2]


def test_sem_resultado_nao_exporta(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    kit = make_kit(tmp_path)
    with caplog.at_level(logging.DEBUG, logger="storio.archiver"):
        assert kit.service.export_csv() is None and kit.service.export_tsv() is None
        vazio = make_kit(tmp_path, [])  # varredura que não achou nada também não tem o que exportar
        vazio.scan()
        assert vazio.service.export_csv() is None and vazio.service.export_tsv() is None
        # Durante uma varredura nova a tabela está vazia: nada a exportar.
        cheio = pronto(tmp_path)
        cheio.sheet.gate = threading.Event()
        cheio.sheet.entered.clear()
        assert cheio.service.start("Y:\\OUTRA", True) == "started" and cheio.sheet.entered.wait(WAIT)
        assert cheio.service.export_csv() is None and cheio.service.export_tsv() is None
        cheio.sheet.gate.set()
        assert cheio.service.join(WAIT) and cheio.service.export_csv() is not None
    assert [r for r in caplog.records if r.name == "storio.archiver.ui"][:-1] == []


def test_falha_registra_a_linha_do_legado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    kit = pronto(tmp_path)

    def quebrada(registros: list[dict[str, Any]]) -> bytes:
        raise UnicodeEncodeError("utf-8", "x", 0, 1, "caractere inválido")

    monkeypatch.setattr(export, "build_csv_bytes", quebrada)
    with caplog.at_level(logging.DEBUG, logger="storio.archiver"):
        with pytest.raises(UnicodeEncodeError) as erro:
            kit.service.export_csv(origin="janela")
    da_tela = [r for r in caplog.records if r.name == "storio.archiver.ui"]
    assert len(da_tela) == 1 and da_tela[0].levelno == logging.ERROR
    assert da_tela[0].getMessage() == f"[ERRO] Falha ao exportar CSV: {erro.value}"  # gui.py:872
    assert da_tela[0].code == "SVC-EXPORT-FAIL"
    monkeypatch.undo()
    assert kit.service.export_csv() is not None  # a trava não ficou presa pela exceção
    assert kit.service.toggle(0, kit.rev()) == "ok"


def test_texto_tabulado(tmp_path: Path) -> None:
    kit = pronto(tmp_path)
    registros = kit.factories.scripted.records
    tabulado = kit.service.export_tsv()
    assert tabulado == export.build_tsv_text([registros[0]])  # só a marcada, como o CSV
    assert tabulado.split("\n")[0] == "\t".join(CABECALHO)  # type: ignore[union-attr]
    assert not tabulado.endswith("\n") and '"' not in tabulado  # type: ignore[union-attr]
    assert kit.service.select("none") == "ok"
    assert kit.service.export_tsv() == export.build_tsv_text(registros)
    assert len(kit.service.export_tsv().split("\n")) == 5  # type: ignore[union-attr]


def test_exporta_durante_a_inclusao_sem_mexer_em_nada(tmp_path: Path) -> None:
    kit = pronto(tmp_path)
    registros = kit.factories.scripted.records
    kit.sheet.gate = threading.Event()
    assert kit.service.insert_selected(kit.rev()) == "started" and kit.sheet.entered.wait(WAIT)
    resultado = kit.service.export_csv()  # quem só acompanha pode exportar a qualquer momento
    assert resultado is not None and resultado[1] == csv_do_legado([registros[0]])
    assert kit.service.export_tsv() == export.build_tsv_text([registros[0]])
    assert kit.service.is_busy() is True
    kit.sheet.gate.set()
    assert kit.service.join(WAIT)

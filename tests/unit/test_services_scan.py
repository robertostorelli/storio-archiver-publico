"""Serviço de varredura: do começo ao fim, entrada vazia, erros, retrato, linhas e colunas (área B)."""

from __future__ import annotations

import logging
import threading
from pathlib import Path

import pandas as pd
import pytest
from scan_service_support import WAIT, FakeWatch, make_kit, make_runtime, sample_records

from storio_archiver.scanner import summary
from storio_archiver.services import scan_service, scan_state
from storio_archiver.services.scan_service import EVENT_TYPE, ScanService
from storio_archiver.services.scan_state import ScanState, column_views, is_unproven, row_view, scan_to_dict

RETRATO_INICIAL = {
    "phase": "idle",
    "busy": False,
    "inserting": False,
    "scan_no": 0,
    "rev": 0,
    "progress_pct": 0,
    "status_text": "Pronto para escanear.",
    "text_input": "",
    "expand_subdirs": True,
    "total": 0,
    "selected": 0,
    "selection_text": "Selecionadas: 0 / 0",
    "can_insert": False,
    "export_text": "",
    "sort_column": "",
    "sort_descending": False,
    "counts": {"total": 0, "logged": 0, "pending": 0, "in_sheet": 0},
    "unproven": 0,
    "notice": None,
}
PACOTE = Path(scan_service.__file__).parent


def pastas_de_teste(root: Path) -> list[Path]:
    """Cria três pastas de projeto com um arquivo cada (uma delas o catálogo simulado dá como arquivada)."""
    pastas = [root / "base" / nome for nome in ("260105_ALFA", "250301_concluido", "240101_Bravo")]
    for indice, pasta in enumerate(pastas, start=1):
        pasta.mkdir(parents=True)
        (pasta / "arquivo.bin").write_bytes(b"x" * (10 * indice))
    return pastas


def test_retrato_inicial_e_o_do_contrato(tmp_path: Path) -> None:
    kit = make_kit(tmp_path)
    assert kit.service.snapshot() == RETRATO_INICIAL
    assert list(kit.service.snapshot()) == list(RETRATO_INICIAL)  # as chaves, na ordem escrita no contrato
    assert scan_to_dict(ScanState()) == RETRATO_INICIAL
    assert kit.service.rows() == [] and kit.service.is_busy() is False
    assert kit.service.join(0) is True  # sem thread nenhuma, não há o que esperar
    assert EVENT_TYPE == "SCAN" and kit.seen.events == []


def test_varredura_do_comeco_ao_fim(tmp_path: Path) -> None:
    pastas = pastas_de_teste(tmp_path)
    dados = tmp_path / "dados"
    dados.mkdir()
    kit = make_kit(dados, real_scanner=True)
    texto = "\n".join(str(pasta) for pasta in pastas) + "\n"
    kit.sheet.data = pd.DataFrame(
        [[str(pastas[0]), "Processar", "", "", ""]], columns=["Caminho", "Status", "Job ID", "Data", "Tam"]
    )

    assert kit.service.start(texto, False, origin="janela") == "started"
    assert kit.service.join(WAIT) is True

    nomes = kit.seen.names()
    assert nomes[0] == "SCAN_STARTED" and nomes[-2:] == ["SCAN_COMPLETE", "SCAN_ENDED"]
    assert set(nomes[1:-2]) == {"SCAN_PROGRESS"} and len(nomes) > 4  # a ordem dos eventos do legado
    assert all(evento.topic == "state" and evento.type == "SCAN" for evento in kit.seen.events)
    inicio = kit.seen.last("SCAN_STARTED")["scan"]
    assert (inicio["busy"], inicio["phase"], inicio["scan_no"], inicio["rev"]) == (True, "scanning", 1, 1)
    assert inicio["status_text"] == "Conectando à planilha e catálogo P5..." and inicio["progress_pct"] == 0
    assert inicio["text_input"] == texto and inicio["expand_subdirs"] is False and inicio["total"] == 0
    completo = kit.seen.last("SCAN_COMPLETE")["scan"]
    assert (completo["busy"], completo["phase"], completo["progress_pct"]) == (True, "done", 100)
    fim = kit.seen.last("SCAN_ENDED")["scan"]
    assert fim == kit.service.snapshot() and fim["busy"] is False

    assert fim["status_text"] == (
        "Varredura concluída: 3 pastas analisadas | 1 já arquivadas/logadas | 2 pendentes (1 na planilha)."
    )
    assert fim["counts"] == {"total": 3, "logged": 1, "pending": 2, "in_sheet": 1}
    assert (fim["rev"], fim["scan_no"], fim["total"], fim["phase"]) == (2, 1, 3, "done")
    assert fim["sort_column"] == "" and fim["notice"] is None
    linhas = kit.service.rows()
    assert [linha["cells"][0] for linha in linhas] == ["260105_ALFA", "250301_concluido", "240101_Bravo"]
    assert [linha["row_class"] for linha in linhas] == ["not_indexed", "indexed", "not_indexed"]
    assert linhas[0]["cells"][2] == "Processar" and linhas[0]["cells"][7] == str(pastas[0])
    # Como na tela do legado (gui.py:722-724): cliente P5 e varredura pedidos com dry_run=False.
    assert kit.factories.made("writer") == [("writer", False, False, "192.0.2.1")]
    assert kit.factories.made("scanner") == [("scanner", False, False, True)]
    assert kit.factories.made("reader") == [("reader", False, "Fila")]
    assert kit.sheet.threads == ["storio-varredura"]
    assert kit.watch.notes == [(False, "varredura")]


def test_texto_vazio_nao_inicia(tmp_path: Path) -> None:
    kit = make_kit(tmp_path)
    for texto in ("", "   ", "\n\t \n"):
        assert kit.service.start(texto, True) == "empty"
    assert kit.service.snapshot() == RETRATO_INICIAL and kit.seen.events == []
    assert kit.factories.log == [] and kit.service.join(0) is True
    # "empty" vem antes de "no_config" (a ordem do contrato).
    outra = tmp_path / "sem-config"
    outra.mkdir()
    sem_config = make_kit(outra, config=False)
    assert sem_config.service.start("  ", True) == "empty"


def test_sem_config_nao_inicia(tmp_path: Path) -> None:
    kit = make_kit(tmp_path, config=False)
    assert kit.service.start("Y:\\01_PROJETOS", True) == "no_config"
    assert kit.service.snapshot() == RETRATO_INICIAL and kit.seen.events == [] and kit.factories.log == []


def test_erro_na_varredura_vira_aviso(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    kit = make_kit(tmp_path)
    kit.sheet.read_error = RuntimeError("planilha fora do ar")
    with caplog.at_level(logging.DEBUG, logger="storio.archiver"):
        kit.scan()
    retrato = kit.service.snapshot()
    assert (retrato["phase"], retrato["busy"]) == ("error", False)
    assert retrato["status_text"] == "Erro na varredura: planilha fora do ar"
    assert retrato["notice"] == {
        "level": "erro",
        "title": "Erro na varredura",
        "text": "Não foi possível completar a varredura:\nplanilha fora do ar",
    }
    assert kit.seen.names() == ["SCAN_STARTED", "SCAN_ERROR", "SCAN_ENDED"]
    assert kit.seen.last("SCAN_ERROR")["scan"]["busy"] is True  # a marca só sai no fim da thread
    codigos = [getattr(registro, "code", "") for registro in caplog.records]
    assert "SCAN-RUN-FAIL" in codigos and "SVC-SCAN-CRASH" not in codigos
    assert kit.factories.made("writer") == []  # a falha foi antes de criar o cliente P5, como no legado
    # O erro do meio da varredura (depois do cliente criado) dá o mesmo aviso, e o seguinte funciona.
    outro = make_kit(tmp_path, error=ValueError("catálogo ilegível"))
    outro.scan()
    assert outro.service.snapshot()["notice"]["text"].endswith("\ncatálogo ilegível")
    outro.factories.scripted.error = None
    outro.scan()
    assert outro.service.snapshot()["phase"] == "done" and outro.service.snapshot()["notice"] is None


def test_erro_sem_texto_usa_o_padrao_do_legado() -> None:
    estado = ScanState()
    scan_state.apply_error(estado, {})
    assert estado.status_text == "Erro na varredura: Erro desconhecido"
    assert estado.notice["text"] == "Não foi possível completar a varredura:\nErro desconhecido"


def test_excecao_fora_do_run_scan_nao_prende_a_marca(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    kit = make_kit(tmp_path)

    def quebrada() -> None:
        raise RuntimeError("fábrica indisponível")

    monkeypatch.setattr(kit.factories, "non_interactive", quebrada)
    with caplog.at_level(logging.DEBUG, logger="storio.archiver"):
        kit.scan()
    retrato = kit.service.snapshot()
    assert (retrato["phase"], retrato["busy"]) == ("error", False)
    assert retrato["notice"]["title"] == "Erro na varredura"
    assert retrato["notice"]["text"] == "Não foi possível completar a varredura:\nfábrica indisponível"
    quebra = [registro for registro in caplog.records if getattr(registro, "code", "") == "SVC-SCAN-CRASH"]
    assert len(quebra) == 1 and quebra[0].levelno == logging.ERROR and quebra[0].exc_info is not None
    assert kit.seen.names() == ["SCAN_STARTED", "SCAN_ERROR", "SCAN_ENDED"]
    monkeypatch.undo()
    kit.scan()
    assert kit.service.snapshot()["phase"] == "done"


def test_resultado_torto_vira_erro_e_nao_fica_no_estado(tmp_path: Path) -> None:
    kit = make_kit(tmp_path)
    kit.factories.scripted.records = None  # type: ignore[assignment]  # o tratamento do SCAN_COMPLETE quebra
    kit.scan()
    retrato = kit.service.snapshot()  # o retrato continua saindo: o resultado torto não foi guardado
    assert (retrato["phase"], retrato["busy"], retrato["total"]) == ("error", False, 0)
    assert retrato["notice"]["title"] == "Erro na varredura" and kit.service.rows() == []
    assert kit.seen.names()[-2:] == ["SCAN_ERROR", "SCAN_ENDED"]


def test_falha_ao_criar_a_thread_nao_prende_a_marca(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    kit = make_kit(tmp_path)

    def sem_thread(self: threading.Thread) -> None:
        raise RuntimeError("can't start new thread")

    monkeypatch.setattr(threading.Thread, "start", sem_thread)
    with pytest.raises(RuntimeError, match="can't start new thread"):
        kit.service.start("Y:\\01_PROJETOS", True)
    monkeypatch.undo()
    retrato = kit.service.snapshot()
    assert (retrato["busy"], retrato["phase"]) == (False, "error")
    assert kit.seen.names() == ["SCAN_STARTED", "SCAN_ERROR", "SCAN_ENDED"] and kit.service.join(0) is True
    kit.scan()
    assert kit.service.snapshot()["phase"] == "done"


def test_linhas_e_colunas_para_a_tela(tmp_path: Path) -> None:
    kit = make_kit(tmp_path)
    kit.scan()
    linhas = kit.service.rows()
    assert linhas[0] == {
        "index": 0,
        "selected": True,
        "cells": [
            "260105_ALFA",
            "Não Logado",
            "Não Cadastrado",
            "--",
            "--",
            "--",
            "1.234 B",
            "Y:\\01_PROJETOS\\260105_ALFA",
        ],
        "row_class": "not_indexed",
        "unproven": False,
    }
    registros = kit.factories.scripted.records
    assert linhas == [row_view(indice, registro) for indice, registro in enumerate(registros)]
    assert [linha["cells"] for linha in linhas] == [list(summary.row_cells(r)[1:]) for r in registros]
    assert [linha["row_class"] for linha in linhas] == ["not_indexed", "indexed", "indexed", "error"]
    assert [linha["index"] for linha in linhas] == [0, 1, 2, 3]
    # PEND-01: "arquivado" sem fita nem data fica marcado; com fita e data, não.
    assert [linha["unproven"] for linha in linhas] == [False, False, True, False]
    assert kit.service.snapshot()["unproven"] == 1

    colunas = kit.service.columns()
    assert [coluna["key"] for coluna in colunas] == [
        "sel",
        "folder",
        "p5_status",
        "sheet_status",
        "archive_date",
        "archive_size",
        "tape",
        "size",
        "path",
    ]
    assert [coluna["title"] for coluna in colunas] == list(summary.TABLE_HEADINGS.values())
    assert all(coluna["sort"] == "" and coluna["arrow"] == "" for coluna in colunas)
    assert kit.service.sort("folder") == "ok"
    assert kit.service.columns()[1] == {
        "key": "folder",
        "title": "Pasta / Projeto",
        "sort": "ascending",
        "arrow": " ▲",
    }
    assert kit.service.sort("folder") == "ok"
    assert kit.service.columns()[1]["sort"] == "descending" and kit.service.columns()[1]["arrow"] == " ▼"
    assert [c["sort"] for c in kit.service.columns()].count("") == 8
    assert column_views(ScanState(sort_column="size", sort_descending=True))[7]["arrow"] == " ▼"


@pytest.mark.parametrize(
    ("mudancas", "esperado"),
    [
        ({"is_p5_indexed": True}, True),
        ({"is_p5_indexed": True, "archive_date": "--", "lto_tape": "--"}, True),
        ({"is_p5_indexed": True, "archive_date": "01/01/2026"}, False),
        ({"is_p5_indexed": True, "lto_tape": "LTO001"}, False),
        ({"is_p5_indexed": False}, False),
        ({}, False),
    ],
)
def test_sem_fita_nem_data(mudancas: dict, esperado: bool) -> None:
    assert is_unproven(mudancas) is esperado


def test_planilha_avisa_o_estado_so_depois_de_ler_dados(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    kit = make_kit(tmp_path)
    kit.scan()  # read_data devolveu None: nenhum aviso (um leitor novo nasce com read_only falso)
    assert kit.watch.notes == []
    kit.sheet.data = pd.DataFrame([["Y:\\A\\B", "Logado"]], columns=["Caminho", "Status"])
    kit.sheet.read_only = True
    kit.scan()
    assert kit.watch.notes == [(True, "varredura")]
    assert kit.factories.scripted.calls[-1]["df_sheet"] is kit.sheet.data
    kit.sheet.read_only = False
    kit.scan()
    assert kit.watch.notes == [(True, "varredura"), (False, "varredura")]
    # Um aviso que falha não derruba a varredura; sem SheetWatch, também funciona.
    kit.service._watch = FakeWatch(RuntimeError("ouvinte quebrado"))
    with caplog.at_level(logging.WARNING, logger="storio.archiver"):
        kit.scan()
    assert kit.service.snapshot()["phase"] == "done"
    assert "SVC-SCAN-WATCH-FAIL" in [getattr(registro, "code", "") for registro in caplog.records]
    runtime = make_runtime(tmp_path)
    sem_watch = ScanService(runtime, kit.factories)
    assert sem_watch.start("Y:\\A", True) == "started" and sem_watch.join(WAIT)
    assert sem_watch.snapshot()["phase"] == "done"


def test_interativo_so_quando_pedido(tmp_path: Path) -> None:
    kit = make_kit(tmp_path)
    kit.scan()
    assert {entrada[1] for entrada in kit.factories.log} == {False}  # pela rede: nunca abre o OAuth
    kit.factories.log.clear()
    kit.scan(interactive=True)
    assert {entrada[1] for entrada in kit.factories.log} == {True}
    assert [entrada[0] for entrada in kit.factories.log] == ["reader", "writer", "scanner"]


def test_progresso_repetido_nao_publica_de_novo(tmp_path: Path) -> None:
    kit = make_kit(tmp_path)
    kit.scan("Y:\\01_PROJETOS\n", False)
    assert kit.seen.names() == [
        "SCAN_STARTED",
        "SCAN_PROGRESS",  # o roteiro manda o mesmo progresso duas vezes: o retrato não mudou
        "SCAN_PROGRESS",
        "SCAN_COMPLETE",
        "SCAN_ENDED",
    ]
    progresso = [e.data["scan"] for e in kit.seen.events if e.data["event"] == "SCAN_PROGRESS"]
    assert [(p["progress_pct"], p["status_text"]) for p in progresso] == [
        (10, "Consultando catálogo do Archiware P5..."),
        (100, "Varredura e comparação finalizadas!"),
    ]
    assert kit.factories.scripted.calls == [
        {"text": "Y:\\01_PROJETOS", "df_sheet": None, "expand_subdirs": False}
    ]
    assert kit.service.snapshot()["text_input"] == "Y:\\01_PROJETOS\n"  # o campo recebe de volta o que veio


def test_limpar_entrada_e_dispensar_aviso(tmp_path: Path) -> None:
    kit = make_kit(tmp_path, error=RuntimeError("falhou"))
    kit.scan()
    kit.seen.clear()
    antes = kit.service.snapshot()
    assert antes["text_input"] and antes["notice"]
    assert kit.service.clear_input() == "ok"
    assert kit.service.snapshot() == {**antes, "text_input": ""}  # não mexe em mais nada
    assert kit.service.dismiss_notice() == "ok"
    assert kit.service.snapshot() == {**antes, "text_input": "", "notice": None}
    assert kit.seen.names() == ["INPUT_CLEARED", "NOTICE_DISMISSED"]
    assert kit.service.clear_input() == "ok" and kit.service.dismiss_notice() == "ok"
    assert kit.seen.names() == ["INPUT_CLEARED", "NOTICE_DISMISSED"]  # sem mudança, nada é publicado


def test_nova_varredura_zera_tabela_ordem_e_aviso(tmp_path: Path) -> None:
    kit = make_kit(tmp_path)
    kit.scan()
    assert kit.service.sort("size") == "ok" and kit.service.snapshot()["sort_column"] == "size"
    kit.sheet.gate = threading.Event()
    kit.sheet.entered.clear()
    assert kit.service.start("Y:\\OUTRA", False) == "started"
    assert kit.sheet.entered.wait(WAIT)
    durante = kit.service.snapshot()
    assert (durante["busy"], durante["phase"], durante["total"], durante["scan_no"]) == (
        True,
        "scanning",
        0,
        2,
    )
    assert kit.service.rows() == [] and kit.service.is_busy() is True
    assert durante["can_insert"] is False and durante["export_text"] == ""
    assert kit.service.join(0.05) is False  # a thread está presa no portão
    kit.sheet.gate.set()
    assert kit.service.join(WAIT) is True
    depois = kit.service.snapshot()
    assert (depois["sort_column"], depois["sort_descending"], depois["total"]) == ("", False, 4)
    assert depois["rev"] == durante["rev"] + 1


def test_log_de_inicio_nao_leva_as_pastas(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    kit = make_kit(tmp_path)
    with caplog.at_level(logging.DEBUG, logger="storio.archiver.services"):
        kit.scan("Y:\\SEGREDO_DO_CLIENTE\nY:\\OUTRA", origin="rede 192.0.2.7")
    inicio = [registro for registro in caplog.records if getattr(registro, "code", "") == "SVC-SCAN-START"]
    assert len(inicio) == 1 and inicio[0].levelno == logging.INFO
    assert inicio[0].dev == "origem=rede 192.0.2.7, subpastas=True, linhas=2"
    fim = [registro for registro in caplog.records if getattr(registro, "code", "") == "SVC-SCAN-END"]
    assert len(fim) == 1 and fim[0].context.get("origin") == "rede 192.0.2.7"
    assert len(fim[0].context["run_id"]) == 8


def test_modulos_da_area_nao_importam_outras_areas() -> None:
    proibidos = ("services.runtime", "services.sheet_watch", "services.hub", "storio_archiver.web", ".app.")
    for arquivo in sorted(PACOTE.glob("scan_*.py")):
        imports = [linha for linha in arquivo.read_text(encoding="utf-8").splitlines() if "import " in linha]
        assert not [linha for linha in imports if any(nome in linha for nome in proibidos)], arquivo.name


def test_registros_sao_os_do_scanner_sem_copia(tmp_path: Path) -> None:
    registros = sample_records()
    kit = make_kit(tmp_path, registros)
    kit.scan()
    assert kit.service._state.results is registros


def test_erro_com_segredo_nao_vai_para_a_tela(tmp_path: Path) -> None:
    kit = make_kit(tmp_path)
    segredos = ("ID-FALSO-0000000000000000", "senha-sintetica")
    kit.sheet.read_error = RuntimeError(
        "HttpError 403 em https://sheets.googleapis.com/v4/spreadsheets/ID-FALSO-0000000000000000/values"
        " (senha-sintetica)"
    )
    kit.scan()
    retrato = kit.service.snapshot()
    assert retrato["notice"]["text"].startswith("Não foi possível completar a varredura:\nHttpError 403 em")
    assert retrato["status_text"].startswith("Erro na varredura: HttpError 403 em")
    publicados = [str(evento.data) for evento in kit.seen.events]
    for segredo in segredos:  # o retrato vai para quem acompanha pela rede
        assert segredo not in str(retrato) and not any(segredo in texto for texto in publicados)
    # O mesmo vale para a exceção que escapa de run_scan.
    outro = make_kit(tmp_path)

    def quebrada() -> None:
        raise RuntimeError(f"falhou com {segredos[1]}")

    outro.factories.non_interactive = quebrada  # type: ignore[method-assign,assignment]
    outro.scan()
    assert outro.service.snapshot()["phase"] == "error" and segredos[1] not in str(outro.service.snapshot())


def test_falha_ao_montar_o_cliente_p5_e_erro_da_varredura(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    kit = make_kit(tmp_path)
    settings_cls = type(kit.runtime.store.current())

    def sem_p5(self: object) -> dict:
        raise KeyError("ip")

    monkeypatch.setattr(settings_cls, "p5_config", sem_p5)
    with caplog.at_level(logging.DEBUG, logger="storio.archiver"):
        kit.scan()
    codigos = [getattr(registro, "code", "") for registro in caplog.records]
    # Como no legado (gui.py:706-741): montar o cliente P5 fica dentro do try de run_scan.
    assert "SCAN-RUN-FAIL" in codigos and "SVC-SCAN-CRASH" not in codigos
    assert kit.factories.made("reader") and kit.factories.made("writer") == []
    assert kit.service.snapshot()["phase"] == "error" and kit.service.is_busy() is False

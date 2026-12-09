"""Serviço de varredura: alternar, seletores em grupo, ordenar, revisão vencida e tabela travada (área B)."""

from __future__ import annotations

import copy
import threading
from pathlib import Path

import pytest
from scan_service_support import WAIT, Kit, make_kit, sample_records

from storio_archiver.scanner import sorting, summary

SELETORES = {
    "unlogged_p5": summary.select_unlogged_p5,
    "not_in_sheet": summary.select_not_in_sheet,
}


def pronto(root: Path) -> Kit:
    """Devolve o serviço com uma varredura concluída (4 linhas, a primeira marcada)."""
    kit = make_kit(root)
    kit.scan()
    kit.seen.clear()
    return kit


def test_alternar_linha_e_rev(tmp_path: Path) -> None:
    kit = pronto(tmp_path)
    rev = kit.rev()
    assert kit.selected_names() == ["260105_ALFA"]
    assert kit.service.toggle(2, rev) == "ok"
    assert kit.selected_names() == ["260105_ALFA", "240101_Bravo"] and kit.rev() == rev + 1
    assert kit.seen.names() == ["SELECTION"]
    assert kit.seen.last("SELECTION")["scan"] == kit.service.snapshot()
    # A página antiga (rev vencido) não muda nada: o índice é a posição na ordem que a pessoa via.
    assert kit.service.toggle(2, rev) == "stale"
    assert kit.selected_names() == ["260105_ALFA", "240101_Bravo"] and kit.rev() == rev + 1
    assert kit.service.toggle(2, rev + 1) == "ok"  # clicar de novo desmarca
    assert kit.selected_names() == ["260105_ALFA"] and kit.rev() == rev + 2
    for indice in (4, 99, -1, "1", None, 1.0, True, False):  # bool não é índice
        assert kit.service.toggle(indice, kit.rev()) == "invalid"  # type: ignore[arg-type]
    assert kit.rev() == rev + 2 and kit.seen.names() == ["SELECTION", "SELECTION"]


def test_seletores_em_grupo(tmp_path: Path) -> None:
    kit = pronto(tmp_path)
    rev = kit.rev()
    assert kit.service.select("unlogged_p5") == "ok"  # SUBSTITUI a seleção (gui.py:658-662)
    assert kit.selected_names() == ["260105_ALFA", "230909_delta"]
    assert kit.service.select("not_in_sheet") == "ok"
    assert kit.selected_names() == ["260105_ALFA", "240101_Bravo"]
    assert kit.service.select("all") == "ok"
    assert len(kit.selected_names()) == 4
    assert kit.service.select("none") == "ok"
    assert kit.selected_names() == []
    assert kit.rev() == rev + 4 and kit.seen.names() == ["SELECTION"] * 4
    # Com rev informado, confere a lista como o alternar; sem rev, vale sobre a lista toda.
    assert kit.service.select("all", rev) == "stale" and kit.selected_names() == []
    assert kit.service.select("all", kit.rev()) == "ok" and len(kit.selected_names()) == 4
    for desconhecido in ("", "tudo", "ALL", "toggle_all"):
        assert kit.service.select(desconhecido) == "invalid"
    assert kit.rev() == rev + 5


@pytest.mark.parametrize("qual", sorted(SELETORES))
def test_seletor_da_o_mesmo_resultado_do_scanner(tmp_path: Path, qual: str) -> None:
    kit = pronto(tmp_path)
    esperado = sample_records()
    SELETORES[qual](esperado)
    assert kit.service.select(qual) == "ok"
    assert [linha["selected"] for linha in kit.service.rows()] == [bool(r["selected"]) for r in esperado]


def test_contador_de_selecao(tmp_path: Path) -> None:
    kit = pronto(tmp_path)
    retrato = kit.service.snapshot()
    assert (retrato["selection_text"], retrato["selected"], retrato["total"]) == ("Selecionadas: 1 / 4", 1, 4)
    assert retrato["can_insert"] is True and retrato["export_text"] == "1 item(ns) selecionado(s)"
    assert kit.service.select("none") == "ok"
    retrato = kit.service.snapshot()
    assert (retrato["selection_text"], retrato["selected"]) == ("Selecionadas: 0 / 4", 0)
    assert retrato["can_insert"] is False and retrato["export_text"] == "todos os 4 itens da varredura"
    assert kit.service.select("all") == "ok"
    retrato = kit.service.snapshot()
    assert retrato["selection_text"] == "Selecionadas: 4 / 4" and retrato["can_insert"] is True
    assert retrato["export_text"] == "4 item(ns) selecionado(s)"
    assert retrato["selection_text"] == summary.selection_text(kit.factories.scripted.records)


def test_ordenar_alterna_e_muda_o_rev(tmp_path: Path) -> None:
    kit = pronto(tmp_path)
    rev = kit.rev()
    assert kit.service.sort("folder") == "ok"
    retrato = kit.service.snapshot()
    assert (retrato["sort_column"], retrato["sort_descending"], retrato["rev"]) == ("folder", False, rev + 1)
    nomes = [linha["cells"][0] for linha in kit.service.rows()]
    assert nomes == ["230909_delta", "240101_Bravo", "250301_CHARLIE", "260105_ALFA"]
    assert kit.service.sort("folder") == "ok"  # de novo na mesma coluna inverte
    retrato = kit.service.snapshot()
    assert (retrato["sort_column"], retrato["sort_descending"], retrato["rev"]) == ("folder", True, rev + 2)
    assert [linha["cells"][0] for linha in kit.service.rows()] == nomes[::-1]
    assert kit.service.sort("size") == "ok"  # coluna nova começa crescente
    retrato = kit.service.snapshot()
    assert (retrato["sort_column"], retrato["sort_descending"], retrato["rev"]) == ("size", False, rev + 3)
    assert kit.seen.names() == ["SORTED"] * 3
    for desconhecida in ("", "nome", "FOLDER", "selected"):
        assert kit.service.sort(desconhecida) == "invalid"
    assert kit.rev() == rev + 3 and kit.service.snapshot()["sort_column"] == "size"
    assert [linha["index"] for linha in kit.service.rows()] == [0, 1, 2, 3]  # o índice é a posição atual


@pytest.mark.parametrize("coluna", sorting.COLUMNS)
def test_ordenar_pelas_nove_colunas(tmp_path: Path, coluna: str) -> None:
    assert len(sorting.COLUMNS) == 9
    kit = pronto(tmp_path)
    esperado = sample_records()
    for decrescente in (False, True):
        sorting.sort_records(esperado, coluna, decrescente)
        assert kit.service.sort(coluna) == "ok"
        assert kit.service.snapshot()["sort_descending"] is decrescente
        nomes = [linha["cells"][0] for linha in kit.service.rows()]
        assert nomes == [registro["folder_name"] for registro in esperado]


def test_indice_vale_na_ordem_atual(tmp_path: Path) -> None:
    kit = pronto(tmp_path)
    rev = kit.rev()
    assert kit.service.sort("folder") == "ok"
    assert kit.service.toggle(0, rev) == "stale"  # a página de antes da ordenação apontaria outra linha
    assert kit.service.toggle(0, kit.rev()) == "ok"
    assert kit.selected_names() == ["230909_delta", "260105_ALFA"]
    registros = kit.factories.scripted.records
    assert [r["folder_name"] for r in registros if r["selected"]] == ["230909_delta", "260105_ALFA"]


def test_selecao_altera_os_proprios_registros(tmp_path: Path) -> None:
    registros = sample_records()
    kit = make_kit(tmp_path, registros)
    kit.scan()
    antes = copy.deepcopy(registros)
    assert kit.service.toggle(1, kit.rev()) == "ok"
    assert registros[1]["selected"] is True and antes[1]["selected"] is False
    assert kit.service.sort("folder") == "ok"
    assert kit.service._state.results is registros  # ordena a própria lista, como a tela do legado


def test_sem_resultado_nada_muda(tmp_path: Path) -> None:
    kit = make_kit(tmp_path)
    assert kit.service.toggle(0, 0) == "empty"
    assert kit.service.select("all") == "empty" and kit.service.select("all", 0) == "empty"
    assert kit.service.sort("folder") == "empty"  # gui.py:534: ordenar sem resultado não faz nada
    assert kit.service.toggle(0, 7) == "stale" and kit.service.select("all", 7) == "stale"
    assert kit.service.sort("coluna-que-nao-existe") == "empty"
    assert kit.seen.events == [] and kit.rev() == 0
    vazio = make_kit(tmp_path, [])  # varredura que não achou pasta nenhuma
    vazio.scan()
    assert vazio.service.snapshot()["total"] == 0 and vazio.service.snapshot()["phase"] == "done"
    assert vazio.service.select("all") == "empty" and vazio.service.sort("size") == "empty"


def test_tudo_recusado_enquanto_ocupado(tmp_path: Path) -> None:
    kit = pronto(tmp_path)
    rev = kit.rev()
    kit.sheet.gate = threading.Event()
    kit.sheet.entered.clear()
    assert kit.service.insert_selected(rev) == "started"  # a inclusão fica presa na planilha falsa
    assert kit.sheet.entered.wait(WAIT)
    antes = kit.service.rows()
    assert kit.service.toggle(1, rev) == "busy"
    assert kit.service.toggle(1, rev + 50) == "busy"  # "busy" vem antes de "stale"
    assert kit.service.toggle(99, rev) == "busy"
    for qual in ("unlogged_p5", "not_in_sheet", "all", "none", "desconhecido"):
        assert kit.service.select(qual) == "busy" and kit.service.select(qual, rev) == "busy"
    assert kit.service.sort("folder") == "busy" and kit.service.sort("desconhecida") == "busy"
    assert kit.service.rows() == antes and kit.rev() == rev
    assert kit.seen.names() == ["INSERT_STARTED"]
    kit.sheet.gate.set()
    assert kit.service.join(WAIT)
    assert kit.service.toggle(1, kit.rev()) == "ok"

    kit.sheet.entered.clear()
    kit.sheet.gate = threading.Event()
    assert kit.service.start("Y:\\OUTRA", True) == "started"  # agora a varredura fica presa
    assert kit.sheet.entered.wait(WAIT)
    assert kit.service.toggle(0, kit.rev()) == "busy"
    assert kit.service.select("all") == "busy" and kit.service.sort("size") == "busy"
    kit.sheet.gate.set()
    assert kit.service.join(WAIT)
    assert kit.service.select("all") == "ok"


def test_cliques_simultaneos_na_mesma_pagina_so_um_vale(tmp_path: Path) -> None:
    kit = pronto(tmp_path)
    rev = kit.rev()
    barreira = threading.Barrier(8)
    codigos: list[str] = []

    def clicar() -> None:
        barreira.wait(WAIT)
        codigos.append(kit.service.toggle(1, rev))

    threads = [threading.Thread(target=clicar) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(WAIT)
    assert sorted(codigos) == ["ok"] + ["stale"] * 7
    assert kit.rev() == rev + 1 and kit.selected_names() == ["260105_ALFA", "250301_CHARLIE"]
    # O retrato que chega por último aos clientes é o atual (as publicações saem em ordem).
    assert kit.seen.events[-1].data["scan"] == kit.service.snapshot()


def test_publicacoes_concorrentes_terminam_no_retrato_atual(tmp_path: Path) -> None:
    kit = pronto(tmp_path)
    barreira = threading.Barrier(6)

    def mexer(numero: int) -> None:
        barreira.wait(WAIT)
        for _ in range(40):
            kit.service.select("all" if numero % 2 else "none")
            kit.service.sort(sorting.COLUMNS[numero])

    threads = [threading.Thread(target=mexer, args=(numero,)) for numero in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(WAIT)
    revs = [evento.data["scan"]["rev"] for evento in kit.seen.events]
    assert revs == sorted(revs)  # nenhum retrato velho passa na frente de um novo
    assert kit.seen.events[-1].data["scan"] == kit.service.snapshot()
    assert kit.rev() == 2 + 6 * 40 * 2

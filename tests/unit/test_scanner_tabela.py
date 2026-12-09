"""Ordenação, exportação, resumo e seleção da tabela da varredura (sorting, export, summary e sizes)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pytest

from storio_archiver.scanner import export, sorting, summary
from storio_archiver.scanner.sizes import parse_size_to_bytes


def _rec(name: str, **fields: Any) -> dict[str, Any]:
    """Monta um registro mínimo de varredura."""
    base = {
        "folder_name": name,
        "local_path": f"Y:\\01\\{name}",
        "p5_path": f"/v/01/{name}",
        "selected": False,
    }
    base.update(
        is_p5_indexed=False, in_sheet=False, p5_status_str="Não Logado", sheet_status="Não Cadastrado"
    )
    base.update(archive_date="--", archive_size="--", archive_size_bytes=0, lto_tape="--", file_count=0)
    base.update(size="--", size_bytes=0, size_gb=0.0)
    base.update(fields)
    return base


def _nomes(records: list[dict[str, Any]]) -> list[str]:
    """Devolve os nomes das pastas na ordem atual."""
    return [record["folder_name"] for record in records]


def test_ordenacao_por_texto_ignora_maiusculas_e_e_estavel() -> None:
    """Texto é comparado em minúsculas; empates mantêm a ordem anterior, nos dois sentidos."""
    records = [_rec("b"), _rec("A"), _rec("a"), _rec("C")]
    assert sorting.sort_records(records, "folder") is records
    assert _nomes(records) == ["A", "a", "b", "C"]
    assert _nomes(sorting.sort_records(records, "folder", descending=True)) == ["C", "b", "A", "a"]
    assert _nomes(sorting.sort_records(records, "coluna_desconhecida", True)) == ["C", "b", "A", "a"]


def test_ordenacao_por_data_aceita_os_4_formatos() -> None:
    """Data em dd/mm/aaaa [HH:MM] ou aaaa-mm-dd [HH:MM]; vazia, "--" e inválida valem zero."""
    datas = [
        "22/09/2026 10:30",
        "2026-01-15",
        "--",
        "04/08/2026",
        "ontem",
        "2026-01-15 08:00",
        "",
        " 01/01/2026 ",
    ]
    records = [_rec(str(index), archive_date=data) for index, data in enumerate(datas)]
    assert _nomes(sorting.sort_records(records, "archive_date")) == ["2", "4", "6", "7", "1", "5", "3", "0"]
    assert sorting.sort_key(records[0], "archive_date") == 0.0
    assert (
        sorting.sort_key(_rec("x", archive_date="04/08/2026"), "archive_date")
        == datetime(2026, 8, 4).timestamp()
    )


def test_ordenacao_por_numero_e_selecao() -> None:
    """Bytes são comparados como inteiro (None e vazio valem 0); seleção vale 1 ou 0."""
    records = [
        _rec("g", size_bytes=10**12),
        _rec("n", size_bytes=None),
        _rec("p", size_bytes=5, selected=True),
    ]
    assert _nomes(sorting.sort_records(records, "size")) == ["n", "p", "g"]
    assert _nomes(sorting.sort_records(records, "sel", descending=True)) == ["p", "n", "g"]
    assert sorting.sort_key(_rec("x", archive_size_bytes="7"), "archive_size") == 7
    assert sorting.sort_key(_rec("x", lto_tape=11651), "tape") == "11651"
    assert sorting.sort_key({}, "path") == "" and sorting.sort_key({}, "size") == 0
    assert sorting.COLUMNS == tuple(summary.TABLE_HEADINGS)


def test_alternancia_do_cabecalho() -> None:
    """Clicar de novo na mesma coluna inverte; coluna nova começa crescente."""
    assert sorting.toggle_sort(None, False, "folder") == ("folder", False)
    assert sorting.toggle_sort("folder", False, "folder") == ("folder", True)
    assert sorting.toggle_sort("folder", True, "folder") == ("folder", False)
    assert sorting.toggle_sort("folder", True, "size") == ("size", False)
    assert sorting.sort_arrow(False) == " ▲" and sorting.sort_arrow(True) == " ▼"


def test_csv_byte_a_byte() -> None:
    """CSV: BOM, ";", todas as células entre aspas (aspas duplicadas), "\\n" e bytes vazios quando <= 0."""
    records = [
        _rec(
            'A "1"; x',
            archive_size_bytes=1500,
            size_bytes=0,
            file_count=3,
            lto_tape="T1",
            archive_date="04/08/2026",
        ),
        _rec("Ação", archive_size_bytes=-1, size_bytes=7, p5_status_str="Logado"),
    ]
    data = export.build_csv_bytes(records)
    assert (
        data
        == (
            "\ufeff"
            '"Pasta / Projeto";"Status P5";"Status Planilha";"Data Archive";"Tam. Archive (Bytes)";'
            '"Fita / Job";"Tam. Origem (Bytes)";"Arquivos";"Caminho Completo (Windows)";"Caminho P5"\n'
            '"A ""1""; x";"Não Logado";"Não Cadastrado";"04/08/2026";"1500";"T1";"";"3";'
            '"Y:\\01\\A ""1""; x";"/v/01/A ""1""; x"\n'
            '"Ação";"Logado";"Não Cadastrado";"--";"";"--";"7";"0";"Y:\\01\\Ação";"/v/01/Ação"\n'
        ).encode()
    )
    assert export.build_csv_bytes([]).decode("utf-8-sig").count("\n") == 1
    assert export.build_csv_text(records).encode("utf-8-sig") == data


def test_texto_tabulado_para_colar() -> None:
    """TSV: cabeçalho sem aspas, tab e quebra de linha viram espaço, sem quebra no fim."""
    text = export.build_tsv_text([_rec("a\tb\nc", lto_tape='J"1', size_bytes=9)])
    linhas = text.split("\n")
    assert len(linhas) == 2 and linhas[0] == "\t".join(export.CSV_HEADERS) and not text.endswith("\n")
    assert linhas[1].split("\t") == [
        "a b c",
        "Não Logado",
        "Não Cadastrado",
        "--",
        "",
        'J"1',
        "9",
        "0",
        "Y:\\01\\a b c",
        "/v/01/a b c",
    ]


def test_regra_das_selecionadas_ou_todas() -> None:
    """Exporta as selecionadas; se nenhuma estiver marcada, todas. O texto descreve qual foi o caso."""
    records = [_rec("a"), _rec("b", selected=True), _rec("c")]
    assert _nomes(export.rows_to_export(records)) == ["b"]
    assert export.export_description(records) == "1 item(ns) selecionado(s)"
    records[1]["selected"] = False
    assert export.rows_to_export(records) is records
    assert export.export_description(records) == "todos os 3 itens da varredura"
    assert export.export_log_message(3, "C:\\x.csv") == "[VARREDURA] 3 linhas exportadas para CSV: C:\\x.csv."
    assert export.export_error_message(OSError("disco cheio")) == "[ERRO] Falha ao exportar CSV: disco cheio"


def test_diferenca_nome_padrao_do_csv_com_storio() -> None:
    """Diferença 2: o nome sugerido é "varredura_storio_AAAAMMDD_HHMMSS.csv" (o legado usava "bufalos")."""
    assert (
        export.default_csv_filename(datetime(2026, 11, 28, 9, 5, 7)) == "varredura_storio_20261128_090507.csv"
    )


def test_diferenca_exportacao_com_none_trata_como_vazio() -> None:
    """Diferença 3: tamanho None vira célula vazia (o legado lançava TypeError); outro tipo segue falhando."""
    records = [_rec("x", archive_size_bytes=None, size_bytes=None)]
    assert export.row_values(records[0])[4] == "" and export.row_values(records[0])[6] == ""
    assert b';"";"--";"";"0";' in export.build_csv_bytes(records)
    assert "\t\t--\t\t0\t" in export.build_tsv_text(records)
    with pytest.raises(TypeError):
        export.build_csv_bytes([_rec("x", size_bytes="12")])


def test_resumo_e_classe_da_linha() -> None:
    """Texto do resumo e classe de cor: indexed, error (se "Erro" no status do P5) ou not_indexed."""
    records = [
        _rec("a", is_p5_indexed=True, in_sheet=True, p5_status_str="Logado (Erro)"),
        _rec("b", p5_status_str="Erro P5: timeout"),
        _rec("c", in_sheet=True, p5_status_str="erro em minúsculas"),
    ]
    assert summary.summary_counts(records) == {"total": 3, "logged": 1, "pending": 2, "in_sheet": 2}
    assert summary.summary_text(records) == (
        "Varredura concluída: 3 pastas analisadas | 1 já arquivadas/logadas | 2 pendentes (2 na planilha)."
    )
    assert [summary.row_class(r) for r in records] == ["indexed", "error", "not_indexed"]
    assert summary.row_class({}) == "not_indexed"
    assert summary.row_cells(records[0])[:3] == ("[  ]", "a", "Logado (Erro)")
    assert summary.row_cells({"selected": 1}) == ("[✓]", "", "", "", "--", "--", "--", "--", "")
    assert summary.scan_error_text("x") == "Erro na varredura: x"


def test_seletores_substituem_a_selecao() -> None:
    """ "Não logadas no P5" e "não cadastradas" trocam a seleção inteira, não somam à anterior."""
    records = [_rec("a", is_p5_indexed=True, selected=True), _rec("b", in_sheet=True), _rec("c")]
    summary.select_unlogged_p5(records)
    assert [r["selected"] for r in records] == [False, True, True]
    summary.select_not_in_sheet(records)
    assert [r["selected"] for r in records] == [True, False, True]
    assert summary.selection_text(records) == "Selecionadas: 2 / 3"
    summary.toggle_all_selection(records)
    assert summary.selection_counts(records) == (3, 3)
    summary.toggle_all_selection(records)
    assert summary.selection_counts(records) == (0, 3)
    assert summary.toggle_selection(records, 1) is True and records[1]["selected"] is True
    assert summary.toggle_selection(records, 3) is False and summary.toggle_selection(records, -1) is False
    summary.set_all_selected(records, True)
    assert all(r["selected"] is True for r in records)


def test_atualizacao_otimista_depois_de_inserir() -> None:
    """Após inserir: as selecionadas ficam na planilha como AutoLogagem e desmarcadas; as outras não mudam."""
    records = [
        _rec("a", selected=True),
        _rec("b"),
        _rec("c", selected=True, in_sheet=True, sheet_status="Erro"),
    ]
    assert summary.mark_inserted(records) == 2
    assert [(r["in_sheet"], r["sheet_status"], r["selected"]) for r in records] == [
        (True, "AutoLogagem", False),
        (False, "Não Cadastrado", False),
        (True, "AutoLogagem", False),
    ]
    assert summary.mark_inserted(records) == 0
    assert summary.insert_done_text(2) == "2 linhas inseridas com status AutoLogagem com sucesso."
    assert summary.insert_failed_text("sem permissão") == "Falha na inserção: sem permissão"


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("152 GB", 152 * 1024**3),
        ("51,4 GB", int(51.4 * 1024**3)),
        ("1.5 tb", int(1.5 * 1024**4)),
        ("300MB", 300 * 1024**2),
        ("12 KB", 12 * 1024),
        ("1.024 B", 1024),
        ("1518.5", int(1518.5 * 1024**3)),
        ("49999", 49999 * 1024**3),
        ("50000", 50000),
        (60000.7, 60000),
        (None, None),
        ("", None),
        ("nan", None),
        ("--", None),
        ("abc", None),
        ("GB", None),
        ("B", None),
    ],
)
def test_tamanho_escrito_por_pessoas(texto: Any, esperado: int | None) -> None:
    """parse_size_to_bytes: unidade explícita, bytes, ou número puro (abaixo de 50000 é GB)."""
    assert parse_size_to_bytes(texto) == esperado

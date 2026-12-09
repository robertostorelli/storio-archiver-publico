"""Golden da tabela da varredura: ordenação, seleção, resumo e exportação x a tela Tkinter do legado.

O `gui.py` do legado é importado DE VERDADE no sandbox, com o `tkinter` trocado por um módulo falso (não há
display). A classe `BufalosLTOApp` é criada sem rodar o `__init__` (que montaria a janela) e recebe só os
widgets falsos que os métodos da aba de varredura usam; os métodos chamados são os originais:
`sort_by_column`, `toggle_row_selection`, os seletores, `export_scan_to_csv`, `format_eta` e
`process_event` (SCAN_COMPLETE, SCAN_ERROR, INSERT_COMPLETE). O arquivo CSV é gravado de verdade pelo
legado e lido de volta em bytes; o texto copiado é o que ele mandou para a área de transferência.

Do lado novo, `Tabela` é um modelo mínimo do que o serviço da tela fará com as funções de `scanner/`.
"""

from __future__ import annotations

import copy
import json
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from storio_archiver.core.formatting import format_eta
from storio_archiver.scanner import export, sorting, summary

from .harness import LegacySandbox, create_sandbox
from .scanner_support import GUI_PRELUDE, first_difference, timezone_env

FIXED_NOW = (2026, 3, 9, 14, 30, 5)
CSV_NAME = "exportado.csv"
CASES_FILE = "_tabela_casos.json"

# Driver do legado (depois do GUI_PRELUDE de scanner_support): aplica cada operação e monta o relato.
GUI_DRIVER = """
def _apply(app, dialogs, op, csv_path):
    name, args = op[0], op[1:]
    if name == "load":
        return app.process_event("SCAN_COMPLETE", {"results": _copy.deepcopy(args[0])})
    if name == "insert":
        return app.process_event("INSERT_COMPLETE", {"success": args[0], "count": args[1], "msg": args[2]})
    if name == "scan_error":
        return app.process_event("SCAN_ERROR", {"error": args[0]})
    if name == "export":
        dialogs.save_as = csv_path if args[0] else ""
        return app.export_scan_to_csv()
    methods = {"sort": app.sort_by_column, "toggle_row": app.toggle_row_selection,
               "set_all": app.set_all_selected, "toggle_all": app.toggle_all_selection,
               "select_unlogged": app.select_unlogged_p5, "select_not_in_sheet": app.select_not_in_sheet,
               "format_eta": app.format_eta}
    return methods[name](*args)


def _snapshot(app, dialogs, csv_path, out):
    out["results"] = _copy.deepcopy(app.scan_results)
    out["rows"] = [dict(row, iid=iid) for iid, row in app.tree_scan.rows.items()]
    out["headings"] = dict(app.tree_scan.headings)
    out["sort"] = [app.sort_column, app.sort_descending]
    out["selection_label"] = app.lbl_selection_summary.options.get("text")
    out["status_label"] = app.lbl_scan_status.options.get("text")
    out["add_button"] = app.btn_add_to_sheet.options.get("state")
    out["log"] = app.log_area.options.pop("inserted", [])
    out["dialogs"] = [call[0] for call in dialogs.calls]
    out["asked"] = dialogs.asked
    out["clipboard"] = app.root.clipboard
    out["csv_hex"] = None
    if _os_mod.path.exists(csv_path):
        with open(csv_path, "rb") as handle:
            out["csv_hex"] = handle.read().hex()
        _os_mod.remove(csv_path)
    dialogs.calls, dialogs.asked, app.root.clipboard = [], None, None
    return out


def _run_case(case, csv_path):
    dialogs = _Dialogs()
    app = _new_app(dialogs)
    outs = []
    for op in case:
        out = {"op": op[0]}
        try:
            out["returned"] = _apply(app, dialogs, op, csv_path)
        except Exception as exc:
            out["raised"] = type(exc).__name__ + ": " + str(exc)
        outs.append(_snapshot(app, dialogs, csv_path, out))
    return outs


with open(__CASES__, encoding="utf-8") as _handle:
    _cases = _json_file.load(_handle)
golden_emit({name: _run_case(case, __CSV__) for name, case in _cases.items()})
"""


def run_legacy_table(base: Path, cases: dict[str, list[list[Any]]]) -> tuple[dict[str, Any], str]:
    """Roda os casos na tela do legado (gui.py importado com tkinter falso) e devolve (relato, CSV)."""
    sandbox: LegacySandbox = create_sandbox(base, config_ini="[P5]\nip = 203.0.113.9\n")
    cases_file = sandbox.root / CASES_FILE
    cases_file.write_text(json.dumps(cases, ensure_ascii=True), encoding="utf-8")
    csv_path = str(sandbox.root / "_tmp" / CSV_NAME)
    driver = (GUI_PRELUDE + GUI_DRIVER).replace("__CASES__", json.dumps(str(cases_file)))
    driver = driver.replace("__CSV__", json.dumps(csv_path)).replace("__NOW__", repr(FIXED_NOW))
    return sandbox.run(driver, env=timezone_env(), timeout=300.0).value, csv_path


class Tabela:
    """Modelo mínimo do estado da tela, movido só pelas funções novas de scanner/ (sem regra própria)."""

    def __init__(self, csv_path: str) -> None:
        """Começa vazia, sem ordenação, com os títulos puros nas colunas."""
        self.records: list[dict[str, Any]] = []
        self.sort: list[Any] = [None, False]
        self.status: str | None = None
        self.add_button: str | None = None
        self.selection_label: str | None = None
        self.rows: list[dict[str, Any]] = []
        self.headings = dict(summary.TABLE_HEADINGS)
        self.csv_path = csv_path
        self.extra: dict[str, Any] = {}

    def _counters(self) -> None:
        """Atualiza o contador de seleção e o estado do botão de inserir (gui.py:670-677)."""
        self.selection_label = summary.selection_text(self.records)
        self.add_button = "normal" if summary.selection_counts(self.records)[0] > 0 else "disabled"

    def _render(self) -> None:
        """Refaz as linhas da tabela a partir dos registros."""
        self.rows = [
            {"iid": str(idx), "values": list(summary.row_cells(rec)), "tags": [summary.row_class(rec)]}
            for idx, rec in enumerate(self.records)
        ]
        self._counters()

    def load(self, records: list[dict[str, Any]]) -> None:
        """Recebe o resultado da varredura: resumo, ordenação zerada e tabela preenchida."""
        self.records = copy.deepcopy(records)
        self.status = summary.summary_text(self.records)
        self.sort = [None, False]
        self.headings = dict(summary.TABLE_HEADINGS)
        self._render()

    def sort_by(self, column: str) -> None:
        """Clique no cabeçalho: alterna o sentido, ordena e põe a seta no título (tabela vazia: nada)."""
        if not self.records:
            return
        self.sort = list(sorting.toggle_sort(self.sort[0], self.sort[1], column))
        sorting.sort_records(self.records, column, self.sort[1])
        arrow = sorting.sort_arrow(self.sort[1])
        self.headings = {
            key: f"{title}{arrow}" if key == column else title
            for key, title in summary.TABLE_HEADINGS.items()
        }
        self._render()

    def toggle_row(self, item_id: str) -> None:
        """Clique na linha: inverte a seleção (identificador que não é número é ignorado, como na tela)."""
        try:
            changed = summary.toggle_selection(self.records, int(item_id))
        except ValueError:
            return
        if changed:
            self._render()

    def select(self, name: str, *args: Any) -> None:
        """Aplica um dos seletores da tela."""
        getattr(summary, name)(self.records, *args)
        self._render()

    def insert(self, success: bool, count: int, msg: str) -> None:
        """Fim da inserção na planilha: atualização otimista ou mensagem de falha."""
        self.add_button = "normal"
        if not success:
            self.status = summary.insert_failed_text(msg)
            return
        self.status = summary.insert_done_text(count)
        summary.mark_inserted(self.records)
        self._render()

    def export(self, confirm: bool) -> None:
        """Exporta as selecionadas (ou todas): bytes do CSV, texto tabulado, nome sugerido e log."""
        if not self.records:
            return
        title = f"Exportar Varredura como CSV ({export.export_description(self.records)})"
        asked = {"title": title, "defaultextension": ".csv"}
        asked["initialfile"] = export.default_csv_filename(datetime(*FIXED_NOW))
        self.extra["asked"] = asked
        if not confirm:
            return
        rows = export.rows_to_export(self.records)
        self.extra["csv_hex"] = export.build_csv_bytes(rows).hex()
        self.extra["clipboard"] = export.build_tsv_text(rows)
        self.extra["log"] = [[export.export_log_message(len(rows), self.csv_path) + "\n", "success"]]

    def apply(self, op: list[Any]) -> Any:
        """Executa uma operação do caso e devolve o retorno (só format_eta devolve algo)."""
        name, args = op[0], op[1:]
        selectors = {"set_all": "set_all_selected", "toggle_all": "toggle_all_selection"}
        selectors.update(select_unlogged="select_unlogged_p5", select_not_in_sheet="select_not_in_sheet")
        if name in selectors:
            return self.select(selectors[name], *args)
        if name == "format_eta":
            return format_eta(*args)
        if name == "scan_error":
            self.status = summary.scan_error_text(args[0])
            return None
        methods = {"load": self.load, "sort": self.sort_by, "toggle_row": self.toggle_row}
        methods.update(insert=self.insert, export=self.export)
        return methods[name](*args)

    def snapshot(self, op: list[Any], out: dict[str, Any]) -> dict[str, Any]:
        """Monta o relato da operação com a mesma forma do relato do legado."""
        out.update(results=copy.deepcopy(self.records), rows=self.rows, headings=self.headings)
        out.update(sort=list(self.sort), selection_label=self.selection_label, status_label=self.status)
        out.update(add_button=self.add_button, log=self.extra.get("log", []))
        out.update(asked=self.extra.get("asked"), clipboard=self.extra.get("clipboard"))
        out["csv_hex"] = self.extra.get("csv_hex")
        self.extra = {}
        return out


def run_new_table(case: list[list[Any]], csv_path: str) -> list[dict[str, Any]]:
    """Roda um caso no modelo novo e devolve o relato já em JSON (como o do legado)."""
    table = Tabela(csv_path)
    outs = []
    for op in case:
        out: dict[str, Any] = {"op": op[0]}
        try:
            out["returned"] = table.apply(op)
        except Exception as exc:
            out["raised"] = type(exc).__name__ + ": " + str(exc)
        outs.append(table.snapshot(op, out))
    return json.loads(json.dumps(outs, ensure_ascii=True, sort_keys=True, default=str))


def normalize_legacy(outs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Tira do relato do legado o que é só da tela (diálogos) e aplica a diferença do nome do arquivo."""
    outs = copy.deepcopy(outs)
    for out in outs:
        out.pop("dialogs")
        if out["asked"]:
            # Diferença declarada 2: o nome sugerido passa de "varredura_bufalos_" para "varredura_storio_".
            out["asked"]["initialfile"] = out["asked"]["initialfile"].replace("_bufalos_", "_storio_")
    return outs


def rec(name: str, **fields: Any) -> dict[str, Any]:
    """Monta um registro de varredura sintético com os campos dados por cima de um padrão."""
    base: dict[str, Any] = {
        "selected": False,
        "local_path": f"Y:\\01_X\\{name}",
        "p5_path": f"/Volumes/acervo/01_X/{name}",
        "folder_name": name,
        "is_p5_indexed": False,
        "p5_real_indexed": False,
        "p5_status_str": "Não Logado",
        "p5_volumes": "",
        "in_sheet": False,
        "sheet_status": "Não Cadastrado",
        "archive_date": "--",
        "archive_size": "--",
        "archive_size_bytes": 0,
        "lto_tape": "--",
        "file_count": 0,
        "size": "--",
        "size_bytes": 0,
        "size_gb": 0.0,
    }
    base.update(fields)
    return base


REGISTROS = [
    rec("delta", selected=True, archive_date="22/09/2026 10:30", size_bytes=300, size="300 B", file_count=3),
    rec(
        "Alfa",
        is_p5_indexed=True,
        p5_status_str="Logado (A1, A2)",
        archive_date="04/08/2026",
        lto_tape="A1, A2",
    ),
    rec(
        "charlie", p5_status_str="Erro P5: timeout", archive_date="2026-01-15 08:00", archive_size_bytes=None
    ),
    rec(
        "Bravo",
        in_sheet=True,
        sheet_status="Processar",
        archive_date="2025-12-31",
        lto_tape=11651,
        size_bytes=5,
    ),
    rec(
        "eco",
        selected=True,
        in_sheet=True,
        sheet_status="concluido",
        archive_date="31/02/2026",
        size_bytes=None,
    ),
    rec("alfa", is_p5_indexed=True, p5_real_indexed=True, archive_size_bytes=140660178944, archive_date=""),
    rec('Com "aspas"; e\tTab\ne quebra', sheet_status="Ação", lto_tape='J"1', archive_date=" 01/01/2026 "),
    rec("zulu", archive_date="ontem", size_bytes=2**40, size="1.099.511.627.776 B", file_count=12345),
]
INCOMPLETO = [{"folder_name": "só o nome"}, {}, {"selected": True, "p5_status_str": "Erro"}]

ORDENACOES = [["load", REGISTROS]]
for _coluna in (*sorting.COLUMNS, "coluna_que_nao_existe"):
    ORDENACOES += [["sort", _coluna], ["sort", _coluna]]
ORDENACOES += [["sort", "folder"], ["sort", "size"], ["sort", "size"], ["sort", "size"]]

CASOS: dict[str, list[list[Any]]] = {
    "ordenacao_de_todas_as_colunas": ORDENACOES,
    "ordenacao_de_tabela_vazia": [["sort", "folder"], ["load", []], ["sort", "folder"]],
    "selecao": [
        ["load", REGISTROS],
        ["toggle_row", "0"],
        ["toggle_row", "7"],
        ["toggle_row", "8"],
        ["toggle_row", "-1"],
        ["toggle_row", "x"],
        ["select_unlogged"],
        ["select_not_in_sheet"],
        ["toggle_all"],
        ["toggle_all"],
        ["set_all", True],
        ["set_all", False],
        ["toggle_all"],
    ],
    "exportacao_das_selecionadas": [
        ["load", REGISTROS[:2] + REGISTROS[3:4] + REGISTROS[5:]],
        ["export", True],
    ],
    "exportacao_de_todas": [
        ["load", REGISTROS[5:]],
        ["set_all", False],
        ["export", True],
        ["sort", "folder"],
        ["export", True],
    ],
    "exportacao_cancelada_e_vazia": [["export", True], ["load", REGISTROS[5:]], ["export", False]],
    "exportacao_de_registros_incompletos": [["load", INCOMPLETO], ["export", True], ["sort", "path"]],
    "insercao_na_planilha": [
        ["load", REGISTROS],
        ["insert", False, 0, "sem permissão"],
        ["insert", True, 2, "ok"],
        ["insert", True, 0, "ok"],
        ["select_not_in_sheet"],
    ],
    "resumo_e_erro": [
        ["load", REGISTROS],
        ["scan_error", "falha de rede"],
        ["load", []],
        ["load", INCOMPLETO],
    ],
    "tempo_restante": [
        ["format_eta", value] for value in (0, -1, 0.4, 1, 59, 60, 3599, 3600, 86399.9, 360000)
    ],
}
SEM_NONE = [{key: (0 if value is None else value) for key, value in item.items()} for item in REGISTROS]
CASOS["exportacao_completa_sem_none"] = [["load", SEM_NONE], ["set_all", False], ["export", True]]
# Diferença declarada 3: com None no tamanho o legado lança TypeError; o app novo exporta a célula vazia.
CASOS_COM_NONE: dict[str, list[list[Any]]] = {
    "exportacao_com_none": [["load", REGISTROS], ["set_all", False], ["export", True]],
}


@pytest.fixture(scope="module")
def legado(tmp_path_factory: pytest.TempPathFactory) -> tuple[dict[str, Any], str]:
    """Roda todos os casos na tela do legado, em um subprocesso isolado."""
    return run_legacy_table(tmp_path_factory.mktemp("tabela_legado"), {**CASOS, **CASOS_COM_NONE})


@pytest.mark.parametrize("nome", sorted(CASOS))
def test_tabela_igual_a_tela_do_legado(nome: str, legado: tuple[dict[str, Any], str]) -> None:
    """Mesmas operações: mesma ordem das linhas, mesmas células, mesma seleção, mesmo CSV byte a byte."""
    relato, csv_path = legado
    difference = first_difference(normalize_legacy(relato[nome]), run_new_table(CASOS[nome], csv_path))
    assert not difference, f"caso {nome!r}: legado e novo divergem em {difference}"


def test_o_legado_exportou_e_ordenou_de_verdade(legado: tuple[dict[str, Any], str]) -> None:
    """Confere no LEGADO os pontos que dão sentido ao golden: CSV com BOM, texto tabulado e ordem mudando."""
    relato, _ = legado
    exportado = relato["exportacao_de_todas"][2]
    data = bytes.fromhex(exportado["csv_hex"])
    assert data.startswith(b"\xef\xbb\xbf" + b'"Pasta / Projeto";"Status P5";') and data.endswith(b'"\n')
    # Cabeçalho, 3 linhas e as 3 quebras de dentro do nome (pasta, caminho local e caminho P5).
    assert b"\r" not in data and data.count(b"\n") == 1 + 3 + 3
    assert b'"Com ""aspas""; e\tTab\ne quebra"' in data
    assert exportado["clipboard"].split("\n")[0].split("\t")[0] == "Pasta / Projeto"
    assert 'Com "aspas"; e Tab e quebra\t' in exportado["clipboard"] and not exportado["clipboard"].endswith(
        "\n"
    )
    assert exportado["asked"]["initialfile"] == "varredura_bufalos_20260309_143005.csv"
    assert exportado["asked"]["title"] == "Exportar Varredura como CSV (todos os 3 itens da varredura)"
    selecionadas = relato["exportacao_das_selecionadas"][1]
    assert selecionadas["asked"]["title"] == "Exportar Varredura como CSV (1 item(ns) selecionado(s))"
    assert bytes.fromhex(selecionadas["csv_hex"]).count(b"\n") == 2
    ordens = [[r["folder_name"] for r in out["results"]] for out in relato["ordenacao_de_todas_as_colunas"]]
    assert len({tuple(ordem) for ordem in ordens}) > 8
    assert relato["ordenacao_de_todas_as_colunas"][3]["headings"]["folder"] == "Pasta / Projeto ▲"
    assert relato["ordenacao_de_todas_as_colunas"][4]["headings"]["folder"] == "Pasta / Projeto ▼"
    assert relato["resumo_e_erro"][0]["status_label"] == (
        "Varredura concluída: 8 pastas analisadas | 2 já arquivadas/logadas | 6 pendentes (2 na planilha)."
    )
    assert [row["tags"] for row in relato["resumo_e_erro"][0]["rows"]][:3] == [
        ["not_indexed"],
        ["indexed"],
        ["error"],
    ]
    assert relato["tempo_restante"][0]["returned"] == "Finalizado"
    assert [out["returned"] for out in relato["tempo_restante"]][5:8] == ["01:00", "59:59", "01:00:00"]


def test_diferenca_nome_padrao_do_csv(legado: tuple[dict[str, Any], str]) -> None:
    """Diferença 2: o nome sugerido troca "bufalos" por "storio"; o resto (data e hora) é igual."""
    relato, _ = legado
    antigo = relato["exportacao_de_todas"][2]["asked"]["initialfile"]
    novo = export.default_csv_filename(datetime(*FIXED_NOW))
    assert antigo == "varredura_bufalos_20260309_143005.csv"
    assert novo == "varredura_storio_20260309_143005.csv" == antigo.replace("bufalos", "storio")


def test_diferenca_exportacao_com_none_nao_quebra(legado: tuple[dict[str, Any], str]) -> None:
    """Diferença 3: tamanho None derruba a exportação do legado (TypeError); o novo grava a célula vazia."""
    relato, csv_path = legado
    antigo = relato["exportacao_com_none"][2]
    assert antigo["raised"].startswith("TypeError") and antigo["csv_hex"] is None
    novo = run_new_table(CASOS_COM_NONE["exportacao_com_none"], csv_path)[2]
    assert "raised" not in novo
    linhas = bytes.fromhex(novo["csv_hex"]).decode("utf-8-sig").split("\n")
    assert linhas[3].split(";")[4] == '""' and linhas[5].split(";")[6] == '""'
    # Fora o None, o arquivo é o que o LEGADO grava para os mesmos registros com 0 no lugar do None.
    assert novo["csv_hex"] == relato["exportacao_completa_sem_none"][2]["csv_hex"]

"""Consulta ao catálogo, índice da planilha e regras do registro (scanner/catalog, sheet_index, records)."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from datetime import datetime
from typing import Any

import pandas as pd
import pytest

from storio_archiver.logs import codes
from storio_archiver.logs.levels import TRACE, register_levels
from storio_archiver.p5.tcl.scripts import CHECK_ENTRY_PROC
from storio_archiver.p5.tracker import IDLE_ACTION, P5Tracker
from storio_archiver.scanner import records
from storio_archiver.scanner.deps import ScanDeps
from storio_archiver.scanner.journal import ScanLog
from storio_archiver.scanner.service import FolderScanner
from storio_archiver.scanner.sheet_index import build_sheet_index, has_sheet_data

SENHA = "senha-sintetica-123"
AWSOCK = f"awsock://operador:{SENHA}@203.0.113.9:9001"


class Captura(logging.Handler):
    """Guarda todos os registros da árvore de log do app."""

    def __init__(self) -> None:
        """Começa vazia, aceitando do nível TRACE para cima."""
        super().__init__(level=TRACE)
        self.itens: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        """Guarda o registro."""
        self.itens.append(record)

    def textos(self) -> list[str]:
        """Devolve mensagem e detalhe de cada registro, juntos."""
        return [f"{item.getMessage()} | {getattr(item, 'dev', '')}" for item in self.itens]

    def codigos(self) -> set[str]:
        """Devolve os códigos estáveis vistos."""
        return {getattr(item, "code", "") for item in self.itens}

    def herdados(self) -> list[tuple[str, str, str]]:
        """Devolve (nível, mensagem, detalhe) das linhas que o legado já gravava."""
        return [
            (item.levelname, item.getMessage(), getattr(item, "dev", ""))
            for item in self.itens
            if getattr(item, "fields", {}).get("legacy")
        ]


@pytest.fixture
def captura() -> Iterator[Captura]:
    """Liga a captura na árvore "storio.archiver" em TRACE e desfaz no fim."""
    register_levels()
    root = logging.getLogger("storio.archiver")
    antes = root.level
    handler = Captura()
    root.setLevel(TRACE)
    root.addHandler(handler)
    yield handler
    root.removeHandler(handler)
    root.setLevel(antes)


class Writer:
    """Dublê mínimo do cliente P5: converte caminho e devolve a resposta roteirizada."""

    def __init__(self, success: bool = True, stdout: str = "") -> None:
        """Guarda a resposta e começa sem lotes recebidos."""
        self.config = {"user": "operador", "password": SENHA, "volume": "/Volumes/acervo"}
        self.response = (success, stdout)
        self.batches: list[list[str]] = []

    def convert_path(self, local_path: str) -> str:
        """Converte como o cliente de verdade, com o volume sintético."""
        return "/Volumes/acervo" + local_path[2:].replace("\\", "/")

    def run_commands(self, commands: list[str]) -> tuple[bool, str]:
        """Guarda o lote e devolve a resposta roteirizada."""
        self.batches.append(list(commands))
        return self.response


def test_simulacao_usa_as_regras_do_legado(captura: Captura) -> None:
    """Sem writer (ou em dry run) nada é enviado: "cliente_b"/"concluido" contam como indexados."""
    scan = FolderScanner(writer=None, dry_run=False)
    result = scan.query_p5_indexing(["/v/CLIENTE_B", "/v/x_concluido", "/v/outro"], {"/v/outro": "9"})
    indexado = {
        "indexed": True,
        "status": "indexed",
        "volumes": ["LTO_MOCK_001"],
        "btime": "1758500000",
        "size": "140660178944",
        "error": "",
    }
    vazio = {"indexed": False, "status": "unknown", "volumes": [], "btime": "", "size": "", "error": ""}
    assert result == {"/v/CLIENTE_B": indexado, "/v/x_concluido": indexado, "/v/outro": vazio}
    assert ("INFO", "Consulta P5 executada em modo Simulação/Mock.", "total_paths=3") in captura.herdados()
    com_writer = Writer()
    assert FolderScanner(writer=com_writer, dry_run=True).query_p5_indexing(["/v/a"]) == {"/v/a": vazio}
    assert com_writer.batches == []


def test_consulta_real_envia_um_lote_e_le_as_linhas(captura: Captura) -> None:
    """Modo real: a proc e um check_entry por caminho em UM lote; cada linha RESULT vira um registro."""
    stdout = "RESULT|/v/a|indexed|T1 T2|1758500000|99\n% RESULT|/v/b|unknown|||0\nlixo\nRESULT|x\n"
    writer = Writer(True, stdout)
    progresso: list[tuple[int, int, str]] = []
    scan = FolderScanner(writer=writer)
    result = scan.query_p5_indexing(
        ["/v/a", "/v/b"], {"/v/a": "(Manual) 12"}, lambda *args: progresso.append(args)
    )
    assert writer.batches == [[CHECK_ENTRY_PROC, "check_entry {/v/a} {12}", "check_entry {/v/b} {}"]]
    assert progresso == [(15, 100, "Consultando catálogo P5 para 2 item(ns)...")]
    assert result["/v/a"] == {
        "indexed": True,
        "status": "indexed",
        "volumes": ["T1", "T2"],
        "btime": "1758500000",
        "size": "99",
        "error": "",
    }
    assert result["/v/b"]["indexed"] is False and list(result) == ["/v/a", "/v/b"]
    herdados = captura.herdados()
    assert ("INFO", "P5 Consulta: 'a' -> INDEXED, Bytes=99, Fitas='T1 T2'", "path='/v/a'") in herdados
    assert ("DEBUG", "P5 saída nsdchat: lixo", "") in herdados
    assert herdados[-1] == (
        "SUCCESS",
        "Consulta de índices no P5 concluída com sucesso para 2 caminhos.",
        "indexed_count=1",
    )
    assert {
        "SCAN-CATALOG-CALL",
        "SCAN-CATALOG-LINE",
        "SCAN-CATALOG-SHORT",
        "SCAN-TRACKER-ACTION",
    } <= captura.codigos()


def test_falha_do_lote_marca_o_erro_em_todos(captura: Captura) -> None:
    """Quando run_commands falha, a saída vira o erro de todos os caminhos e nada é interpretado."""
    scan = FolderScanner(writer=Writer(False, "Erro SSH: timeout"))
    result = scan.query_p5_indexing(["/v/a", "/v/b"])
    assert [item["error"] for item in result.values()] == ["Erro SSH: timeout"] * 2
    assert all(item["indexed"] is False and item["status"] == "unknown" for item in result.values())
    falha = ("WARNING", "Falha ao executar consulta de índices no P5.", "output=Erro SSH: timeout")
    assert captura.herdados()[-1] == falha


def test_rastreador_vem_do_writer_ou_das_dependencias() -> None:
    """Com writer que tem deps.tracker, é ele que recebe a ação; senão, o rastreador de ScanDeps."""
    avulso = P5Tracker()
    scan = FolderScanner(writer=Writer(), deps=ScanDeps(tracker=avulso))
    scan.query_p5_indexing(["/v/a"])
    assert scan.tracker is avulso and avulso.current_action == "Consultando catálogo P5 para 1 item(ns)"

    class Deps:
        """Só o que o scanner procura no writer: o rastreador."""

        tracker = P5Tracker()

    writer = Writer()
    writer.deps = Deps()  # type: ignore[attr-defined]
    outro = FolderScanner(writer=writer, deps=ScanDeps(tracker=avulso))
    outro.query_p5_indexing(["/v/a", "/v/b", "/v/c"])
    assert outro.tracker is Deps.tracker and Deps.tracker.current_action.endswith("3 item(ns)")
    assert avulso.current_action.endswith("1 item(ns)")
    assert FolderScanner().tracker.current_action == IDLE_ACTION


def test_senha_do_awsock_nunca_vai_para_o_log(captura: Captura) -> None:
    """A senha é mascarada na mensagem e no detalhe, com ou sem a configuração do writer."""
    writer = Writer(True, f"conectando em {AWSOCK}\nRESULT|/v/a|error|falha em {AWSOCK}\n")
    FolderScanner(writer=writer).query_p5_indexing(["/v/a"])
    FolderScanner(writer=Writer(False, f"Command '{AWSOCK}' timed out")).query_p5_indexing(["/v/a"])
    sem_config = ScanLog()
    sem_config.inherited(
        "debug", f"P5 saída nsdchat: {AWSOCK}", f"output={AWSOCK}", code="SCAN-CATALOG-OUTPUT"
    )
    with sem_config.timed(f"etapa {AWSOCK}"):
        pass
    textos = "\n".join(captura.textos())
    assert SENHA not in textos and textos.count("awsock://operador:***@203.0.113.9:9001") >= 6
    assert sem_config.mask(f"x {AWSOCK} y") == "x awsock://operador:***@203.0.113.9:9001 y"


def test_conversao_sem_writer_usa_o_volume_das_dependencias() -> None:
    """Sem writer vale o volume de ScanDeps (o config.P5_VOLUME do legado); com writer, o dele."""
    scan = FolderScanner(deps=ScanDeps(volume="/Volumes/teste/"))
    assert scan.convert_path("Y:\\01_X\\a") == "/Volumes/teste/01_X/a"
    assert scan.convert_path("/ja/no/p5") == "/ja/no/p5" and scan.convert_path("rel\\a") == "rel/a"
    assert FolderScanner().convert_path("D:\\P\\V") == "/Volumes/volume_ocf/P/V"
    assert FolderScanner(writer=Writer()).convert_path("Y:\\a") == "/Volumes/acervo/a"


def _df(rows: list[list[Any]], columns: list[Any] | None = None) -> pd.DataFrame:
    """Monta a planilha de teste com as colunas A a E."""
    return pd.DataFrame(rows, columns=columns or ["Caminho", "Status", "Job ID", "Data", "Tamanho"])


def test_indice_da_planilha_por_caminho_e_por_nome() -> None:
    """Caminho completo: a última linha vence; nome da pasta: a primeira; chaves em minúsculas e NFC."""
    df = _df(
        [
            ['"Y:/01_X/250101_UM/"', "Processar", "1", "01/01/2026", "1 GB"],
            ["Y:\\01_X\\250101_UM", " Concluido ", " 2 ", "nan", None],
            ["Z:\\outra\\250101_um", "Logado", "3", "", ""],
            ["Y:\\01_X\\sem_status", "", "4", "", ""],
            ["", "Concluido", "5", "", ""],
            ["Y:\\01_X\\nulo", None, "6", "", ""],
        ]
    )
    index = build_sheet_index(df, ScanLog())
    assert list(index.by_path) == ["y:\\01_x\\250101_um", "z:\\outra\\250101_um"]
    assert index.by_path["y:\\01_x\\250101_um"] == {
        "status": "Concluido",
        "job_id": "2",
        "date": "",
        "size": "",
    }
    assert index.by_folder["250101_um"]["job_id"] == "1" and list(index.by_folder) == ["250101_um"]
    assert index.lookup("Y:\\01_X\\250101_UM")["job_id"] == "2"
    assert index.lookup("Q:\\qualquer\\250101_UM\\")["job_id"] == "1"
    assert index.lookup("Y:\\01_X\\sem_status") is None and index.lookup("Y:\\") is None
    assert [index.match_kind(p) for p in ("y:/01_x/250101_um", "Q:\\250101_UM", "Q:\\nada")] == [
        "caminho",
        "nome da pasta",
        "nenhum",
    ]


def test_planilha_ausente_vazia_ou_com_uma_coluna_nao_indexa() -> None:
    """Sem planilha, sem linhas ou com menos de 2 colunas o índice fica vazio."""
    for df in (None, pd.DataFrame(), _df([]), pd.DataFrame([["Y:\\a"]], columns=["A"])):
        assert has_sheet_data(df) is False
        index = build_sheet_index(df, ScanLog())
        assert index.by_path == {} and index.by_folder == {} and index.lookup("Y:\\a") is None
    duas = build_sheet_index(pd.DataFrame([["Y:\\a", "Erro"]], columns=["A", "B"]), ScanLog())
    assert duas.lookup("Y:\\a") == {"status": "Erro", "job_id": "", "date": "", "size": ""}


SHEET = {"status": "Concluido", "job_id": "(Manual) 11267", "date": "04/08/2026", "size": "580 GB"}
INDEXED = {
    "indexed": True,
    "status": "indexed",
    "volumes": ["A1", "A2"],
    "btime": "1758500000",
    "size": "123456",
}
CHAVES = [
    "selected",
    "local_path",
    "p5_path",
    "folder_name",
    "is_p5_indexed",
    "p5_real_indexed",
    "p5_status_str",
    "p5_volumes",
    "in_sheet",
    "sheet_status",
    "archive_date",
    "archive_size",
    "archive_size_bytes",
    "lto_tape",
    "file_count",
    "size",
    "size_bytes",
    "size_gb",
]


def _record(
    p5_info: dict[str, Any], sheet: dict[str, Any] | None, stats: Any = (0, 0, 0.0)
) -> dict[str, Any]:
    """Monta um registro com data fixa (sem depender do fuso da máquina)."""
    fixed = lambda ts: datetime(2025, 9, 22)  # noqa: E731
    return records.build_record("Y:\\01_X\\250101_UM\\", "/v/01_X/250101_UM/", p5_info, sheet, stats, fixed)[
        0
    ]


def test_registro_indexado_no_p5() -> None:
    """Indexado no P5: "Logado (fitas)", data do btime, bytes do P5, não selecionado."""
    record = _record(INDEXED, SHEET, (3, 1500, 0.01))
    assert list(record) == CHAVES
    assert record == {
        "selected": False,
        "local_path": "Y:\\01_X\\250101_UM\\",
        "p5_path": "/v/01_X/250101_UM/",
        "folder_name": "250101_UM",
        "is_p5_indexed": True,
        "p5_real_indexed": True,
        "p5_status_str": "Logado (A1, A2)",
        "p5_volumes": "A1, A2",
        "in_sheet": True,
        "sheet_status": "Concluido",
        "archive_date": "22/09/2025",
        "archive_size": "123.456 B",
        "archive_size_bytes": 123456,
        "lto_tape": "A1, A2",
        "file_count": 3,
        "size": "1.500 B",
        "size_bytes": 1500,
        "size_gb": 0.01,
    }


@pytest.mark.parametrize(
    ("p5_info", "sheet", "esperado"),
    [
        ({}, SHEET, ("Logado (Manual 11267)", True, "04/08/2026", "580 GB (Planilha)", "(Manual) 11267")),
        (
            {},
            {**SHEET, "status": " LOGADO ", "job_id": "", "size": ""},
            ("Logado", True, "04/08/2026", "-- (Tam. P5 N/D)", "--"),
        ),
        (
            {},
            {**SHEET, "status": "concluído", "job_id": "((7))", "date": ""},
            ("Logado (7)", True, "--", "580 GB (Planilha)", "((7))"),
        ),
        (
            {"error": "timeout"},
            {**SHEET, "size": ""},
            ("Logado (Manual 11267)", True, "04/08/2026", "-- (P5 Offline)", "(Manual) 11267"),
        ),
        (
            {"error": "x" * 40},
            {**SHEET, "status": "Processar"},
            ("Erro P5: " + "x" * 25, False, "04/08/2026", "--", "(Manual) 11267"),
        ),
        ({"error": "timeout"}, None, ("Erro P5: timeout", False, "--", "--", "--")),
        ({}, None, ("Não Logado", False, "--", "--", "--")),
        ({"indexed": True}, None, ("Logado", True, "--", "-- (Tam. P5 N/D)", "--")),
        (
            {"indexed": True, "size": "0", "btime": "0"},
            {**SHEET, "status": "Processar"},
            ("Logado", True, "04/08/2026", "580 GB (Planilha)", "(Manual) 11267"),
        ),
        (
            {"volumes": ["(V1)"]},
            {**SHEET, "size": ""},
            ("Logado (V1)", True, "04/08/2026", "-- (Tam. P5 N/D)", "(V1)"),
        ),
    ],
)
def test_regras_de_status_data_tamanho_e_fita(
    p5_info: dict[str, Any], sheet: dict[str, Any] | None, esperado: tuple[Any, ...]
) -> None:
    """A regra de status final e os textos de data, tamanho do archive e fita/job, caso a caso."""
    record = _record(p5_info, sheet)
    obtido = (record["p5_status_str"], record["is_p5_indexed"], record["archive_date"])
    assert (*obtido, record["archive_size"], record["lto_tape"]) == esperado
    assert (
        record["selected"] is (not esperado[1])
        and record["size"] == "--"
        and record["archive_size_bytes"] == 0
    )
    assert record["sheet_status"] == (sheet["status"] if sheet else "Não Cadastrado")


def test_data_e_tamanho_invalidos_do_p5() -> None:
    """btime ou tamanho que não são número (ou são <= 0) contam como ausentes."""
    hoje = datetime.fromtimestamp
    assert records.p5_date_text("1758500000 extra", hoje) == hoje(1758500000).strftime("%d/%m/%Y")
    for ruim in ("", "abc", "0", "-5", "   ", "9" * 30, None, 12):
        assert records.p5_date_text(ruim, hoje) == ""
    assert records.p5_size_bytes("123 456") == 123 and records.p5_size_bytes("-9") == -9
    for ruim in ("", "abc", "1.5", None, 12):
        assert records.p5_size_bytes(ruim) == 0
    assert _record({"indexed": True, "size": "-9"}, None)["archive_size_bytes"] == 0


def test_todos_os_codigos_usados_estao_no_catalogo(captura: Captura) -> None:
    """Uma varredura completa só usa códigos catalogados, e todo SCAN-* do catálogo tem nível válido."""
    df = _df([["Y:\\01_X\\250101_UM", "Concluido", "1", "", ""], ["Y:\\01_X\\250101_UM", "x", "", "", ""]])
    writer = Writer(True, "RESULT|/Volumes/acervo/01_X/250101_UM|indexed|T1|1|2\nRESULT|/outro|unknown|||0\n")
    FolderScanner(writer=writer).scan_and_compare("Y:\\01_X\\250101_UM\nY:\\01_X\\250101_UM\nY:\\02", df)
    FolderScanner().scan_and_compare("")
    usados = captura.codigos() - {""}
    assert usados and all(codes.is_known(code) for code in usados), sorted(usados - set(codes.CODES))
    esperados = {"SCAN-STEP", "SCAN-RECORD", "SCAN-PROGRESS", "SCAN-SHEET-INDEX", "SCAN-CATALOG-EXTRA"}
    assert (
        esperados | {"SCAN-INPUT-DUPLICATE", "SCAN-INPUT-EMPTY", "SCAN-DONE", "SCAN-STATS-MISSING"} <= usados
    )
    etapas = {item.fields.get("step") for item in captura.itens if getattr(item, "code", "") == "SCAN-STEP"}  # type: ignore[attr-defined]
    assert {"scan", "parse_input", "sheet_index", "convert", "catalog", "stats", "records"} <= etapas
    duracoes = [item.fields for item in captura.itens if "duration_ms" in getattr(item, "fields", {})]  # type: ignore[attr-defined]
    assert len(duracoes) >= 7

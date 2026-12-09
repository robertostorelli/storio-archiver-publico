"""Golden da tabela, reforço da revisão: ordenação e exportação com registros estranhos x a tela do legado.

Usa o mesmo driver de `test_scanner_golden_tabela.py` (o `gui.py` do legado importado de verdade, com
tkinter falso) e acrescenta o que faltava conferir contra `gui.py:552-582` e `gui.py:774-874`:

- ordenação por TODAS as colunas de registros com campos ausentes, vazios, None e de tipos inesperados;
- datas nos 4 formatos e nas bordas: sem zero à esquerda, 29/02, ano com 2 dígitos, só espaços, " -- ",
  antes de 1970 (no Windows `timestamp()` falha e a data vale zero; fora dele vale negativo: nos dois
  casos legado e novo rodam na mesma máquina e têm de dar a mesma ordem);
- chave que levanta erro (nome None, bytes "abc"): mesma exceção e tabela intacta nos dois lados;
- CSV byte a byte e texto tabulado com ";", aspas nas pontas, "\\r\\n", tabulação, None, números, emoji,
  acento decomposto, tamanho negativo, tamanho com casas decimais e contagem de arquivos ausente.
"""

from __future__ import annotations

from typing import Any

import pytest

from storio_archiver.scanner import sorting

from .scanner_support import first_difference
from .test_scanner_golden_tabela import normalize_legacy, rec, run_legacy_table, run_new_table

DATAS = [
    "1/2/2026",
    "01/02/2026 7:05",
    "2026-2-1",
    "2026-02-01 23:59",
    "29/02/2024",
    "29/02/2025",
    "01/02/26",
    "  ",
    " -- ",
    "--",
    "",
    "0",
    "01/01/1960",
    "31/12/1969 23:59",
    "2026-02-01T10:00",
    "32/01/2026",
    "01/13/2026",
    "\t03/02/2026\n",
]
COM_DATAS = [rec(f"d{index:02d}", archive_date=data, size_bytes=index) for index, data in enumerate(DATAS)]

INCOMPLETOS: list[dict[str, Any]] = [
    {"folder_name": "só o nome"},
    {},
    {"selected": True, "p5_status_str": "Erro"},
    {"folder_name": "", "local_path": "", "archive_date": None, "lto_tape": None, "size_bytes": ""},
    {"folder_name": "Zeta", "selected": "sim", "archive_size_bytes": "42", "size_bytes": 7.9},
    {"folder_name": "alfa", "selected": 0, "archive_size_bytes": 1.5, "lto_tape": 11651, "sheet_status": ""},
    {"folder_name": "Beta", "archive_date": 20260804, "lto_tape": ["A1", "A2"], "size_bytes": True},
    {"folder_name": "ÉCLAIR", "local_path": "Y:\\Z", "p5_status_str": "éclair", "sheet_status": "Ação"},
    {"folder_name": "e\u0301clair", "local_path": "y:\\a", "p5_status_str": "ZULU", "sheet_status": "ação"},
]

ESTRANHOS = [
    rec('"aspas nas pontas"', sheet_status=';;"', lto_tape='"', size_bytes=1, archive_size_bytes=2),
    rec("linha\r\ndo\rwindows", p5_status_str="a\tb\tc", lto_tape="x\ny", file_count=None),
    rec("emoji 🎬 e a\u0303", sheet_status=None, archive_date=None, lto_tape=11651, size_bytes=-5),
    rec("decimais", archive_size_bytes=1.5, size_bytes=2**70, file_count=3.0, p5_path=None),
    rec("verdadeiro", archive_size_bytes=True, size_bytes=False, local_path="Y:\\é;\"'"),
    {"folder_name": "sem contagem", "archive_size_bytes": 10, "size_bytes": 20},
]

CASOS: dict[str, list[list[Any]]] = {
    "ordenacao_de_datas_nas_bordas": [
        ["load", COM_DATAS],
        ["sort", "archive_date"],
        ["sort", "archive_date"],
        ["sort", "size"],
        ["sort", "archive_date"],
    ],
    "ordenacao_de_registros_incompletos": [["load", INCOMPLETOS]]
    + [["sort", coluna] for coluna in (*sorting.COLUMNS, "coluna_que_nao_existe") for _ in (1, 2)],
    "ordenacao_que_levanta_erro": [
        ["load", [rec("b"), rec("a", archive_size_bytes="abc"), {"folder_name": None}, rec("c", lto_tape=0)]],
        ["sort", "archive_size"],
        ["sort", "folder"],
        ["sort", "tape"],
        ["sort", "path"],
    ],
    "exportacao_de_valores_estranhos": [
        ["load", ESTRANHOS],
        ["export", True],
        ["set_all", True],
        ["export", True],
        ["toggle_row", "0"],
        ["sort", "folder"],
        ["export", True],
    ],
    "exportacao_de_uma_linha_e_de_nenhuma": [
        ["load", [rec("única", selected=True)]],
        ["export", True],
        ["load", []],
        ["export", True],
    ],
}


@pytest.fixture(scope="module")
def legado(tmp_path_factory: pytest.TempPathFactory) -> tuple[dict[str, Any], str]:
    """Roda os casos na tela do legado, em um subprocesso isolado (pasta com espaço e acento no nome)."""
    return run_legacy_table(tmp_path_factory.mktemp("tabela da revisão"), CASOS)


def _sem_estado_da_tela(outs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Tira do relato o estado do cabeçalho quando a ordenação levantou erro (é montagem da tela)."""
    limpos = []
    for out in outs:
        if "raised" in out:
            out = {key: value for key, value in out.items() if key not in ("sort", "headings")}
        limpos.append(out)
    return limpos


@pytest.mark.parametrize("nome", sorted(CASOS))
def test_tabela_da_revisao_igual_a_tela_do_legado(nome: str, legado: tuple[dict[str, Any], str]) -> None:
    """Mesma ordem das linhas, mesmas células, mesma exceção e o mesmo CSV byte a byte."""
    relato, csv_path = legado
    antigo = _sem_estado_da_tela(normalize_legacy(relato[nome]))
    novo = _sem_estado_da_tela(run_new_table(CASOS[nome], csv_path))
    difference = first_difference(antigo, novo)
    assert not difference, f"caso {nome!r}: legado e novo divergem em {difference}"


def test_o_legado_ordenou_e_exportou_os_casos_estranhos(legado: tuple[dict[str, Any], str]) -> None:
    """Confere no LEGADO os pontos que dão sentido aos casos (senão seria comparar vazio com vazio)."""
    relato, _ = legado
    datas = [r["folder_name"] for r in relato["ordenacao_de_datas_nas_bordas"][1]["results"]]
    # Datas inválidas, vazias e "--" valem zero e ficam antes das válidas de 2024 em diante.
    validas = ["d04", "d00", "d02", "d01", "d03", "d17"]
    assert [nome for nome in datas if nome in validas] == validas and set(datas[-6:]) == set(validas)
    invalidas = {"d05", "d06", "d07", "d08", "d09", "d10", "d11", "d14", "d15", "d16"}
    assert invalidas <= set(datas[:12])
    erro = relato["ordenacao_que_levanta_erro"]
    assert erro[1]["raised"].startswith("ValueError") and erro[2]["raised"].startswith("AttributeError")
    antes = [r.get("folder_name") for r in erro[0]["results"]]
    assert [r.get("folder_name") for r in erro[2]["results"]] == antes  # a tabela não muda quando falha
    assert "raised" not in erro[3] and "raised" not in erro[4]  # "tape" usa str(); "path" tem padrão ""
    exportado = relato["exportacao_de_valores_estranhos"][1]
    data = bytes.fromhex(exportado["csv_hex"])
    assert data.startswith(b"\xef\xbb\xbf") and data.endswith(b'"\n')
    linhas = data.decode("utf-8-sig").split('"\n"')
    assert linhas[1].startswith('""aspas nas pontas""";"N') and ';";;""";"--";"2";"""";"1";' in linhas[1]
    assert b'"linha\r\ndo\rwindows";"a\tb\tc"' in data and b';"None";' in data
    assert b'"1.5";"--";"' + str(2**70).encode() + b'";"3.0"' in data  # decimais; None no caminho P5
    assert b'"True";"--";""' in data and b'"10";"";"20";"0";"";""' in data
    colado = exportado["clipboard"].split("\n")
    # Só tabulação e "\n" viram espaço no texto tabulado; o "\r" continua lá (preservado do legado).
    assert "linha\r do\rwindows\ta b c\t" in exportado["clipboard"] and len(colado) == 1 + len(ESTRANHOS)
    assert relato["exportacao_de_uma_linha_e_de_nenhuma"][3]["csv_hex"] is None

"""Golden da varredura: scan_and_compare do legado x FolderScanner novo, com árvore de pastas real.

Cada cenário roda no scanner do legado (subprocesso isolado, rede bloqueada) e no app novo com os mesmos
dublês; o relato comparado é a lista ordenada de eventos (logs herdados, progresso, lotes enviados a
`writer.run_commands`, criação do pool) e o retorno de cada passo (registros com chaves, valores e tipos).
A explicação de como o legado é posto para se comportar como no Windows está em `scanner_support.py`.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from .scanner_support import (
    PROJECT,
    PROJECT_BYTES,
    PROJECT_FILES,
    build_tree,
    compare_scan,
    make_sandbox,
    p5,
    result_line,
    run_legacy_scan,
    scan_step,
    scenario,
    sheet,
    step,
)

WEB = "Y:\\01_CLIENTE_A"
CAMPANHA = WEB + "\\260922_CLIENTE_A_CAMPANHA"
CLIENTE_B = WEB + "\\260923_cliente_b_teste"
ACENTO = "Y:\\00_NOVOS_NEGOCIOS\\260101_Produção_Ação"
SEM_DATA = "Y:\\00_NOVOS_NEGOCIOS\\sem_data"
FORA = "Y:\\09_FORA_DO_DISCO\\260505_OFFLINE"
TODAS = "Y:\\"

PLANILHA = sheet(
    [
        [PROJECT, "Concluido", "(Manual) 11267", "04/08/2026", "580 GB"],
        [f'"{CAMPANHA}"', "Processar", "11651", "22/09/2026", "131 GB"],
        ["Z:\\OUTRA\\260923_cliente_b_teste", "Logado", "11700.0", "", ""],
        [SEM_DATA, "AutoLogagem", None, None, None],
        [FORA, "Erro", "nan", "None", "@nan"],
    ]
)

RESPOSTA_MISTA = (
    result_line(PROJECT, "indexed", "A00001L8 A00002L8", "1758500000", "140660178944")
    + "% "
    + result_line(PROJECT, "indexed", "A00001L8 A00002L8", "1758500000", "140660178944")
    + result_line(CAMPANHA, "unknown")
    + result_line(CLIENTE_B, "indexed", "", "", "19553796096")  # job com totalkbytes: sem fita nem data
    + result_line(ACENTO, "error", "handle not found")
    + 'can not find channel named "stdout"\n'
    + "RESULT|incompleta\n"
    + result_line("Y:\\NAO\\PEDIDO", "indexed", "B00009L8", "1", "2")
)


def _raiz(tree: Path) -> dict[str, dict[str, Any]]:
    """Cenários de raiz de unidade: todas as formas de escrever a raiz e a varredura completa."""
    resposta = {"success": True, "stdout": RESPOSTA_MISTA}
    return {
        "raiz_completa_com_planilha_e_p5": scenario(
            [scan_step(TODAS, PLANILHA)], tree, writer="scripted", responses=[resposta]
        ),
        "raiz_sem_progresso": scenario(
            [scan_step("Y:/", PLANILHA, callback=False)], tree, writer="scripted", responses=[resposta]
        ),
        "raiz_formas_de_escrever": scenario(
            [step("parse_input_paths", text) for text in ("Y:\\", "Y:/", "Y:", "y:\\", "Y:\\\\")],
            tree,
        ),
        "raiz_de_unidade_sem_mapa": scenario([scan_step("Q:\\\nQ:")], tree),
    }


def _categoria(tree: Path) -> dict[str, dict[str, Any]]:
    """Cenários de pasta de categoria, projeto direto, expansão desligada e entradas sujas."""
    textos = (
        WEB,
        "Y:/01_CLIENTE_A/",
        "Y:\\02_VAZIA",
        "Y:\\03_SO_ARQUIVOS",
        "Y:\\NAO_EXISTE",
        "Y:\\.oculta",
        "Y:\\raiz_solto.txt",
        "Y:\\za_minuscula\nY:\\Zb_MAIUSCULA",
        "Y:01_CLIENTE_A",
    )
    sujo = f'  "{WEB}"  \n\n\'{CAMPANHA}\'\n{CAMPANHA}\n   \n""\n{PROJECT}\\\n{PROJECT}\n'
    sujo += "250315_SOLTO\nY:\\250315_NA_RAIZ\n"
    return {
        "categoria_formas": scenario([step("parse_input_paths", text) for text in textos], tree),
        "categoria_varredura_simulada": scenario([scan_step(WEB, PLANILHA)], tree),
        "projeto_direto_medido": scenario([scan_step(PROJECT + "\n" + ACENTO, PLANILHA)], tree),
        "sem_expandir_subpastas": scenario(
            [scan_step(f"{TODAS}\n{WEB}\n{PROJECT}", PLANILHA, expand=False)], tree
        ),
        "entrada_suja_duplicada_e_com_aspas": scenario([scan_step(sujo, PLANILHA)], tree),
        "entrada_vazia": scenario(
            [scan_step(""), scan_step("   \n \t \n"), scan_step("\"\"\n''"), step("parse_input_paths", "")],
            tree,
        ),
        "resolve_single_path_direto": scenario(
            [
                step("resolve_single_path", f'  "{WEB}" '),
                step("resolve_single_path", WEB, False),
                step("resolve_single_path", "   "),
                step("resolve_single_path", TODAS, kwargs={"expand_subdirs": True}),
            ],
            tree,
        ),
    }


def _p5(tree: Path) -> dict[str, dict[str, Any]]:
    """Cenários da conversa com o P5: resposta roteirizada, falha, simulação e writer em dry run."""
    texto = f"{PROJECT}\n{CAMPANHA}\n{CLIENTE_B}\n{FORA}"
    datas = (
        result_line(PROJECT, "indexed", "A1", "0", "abc")
        + result_line(CAMPANHA, "indexed", "A1", "-5", "-9")
        + result_line(CLIENTE_B, "indexed", "A1", "99999999999999999999", "12 34")
        + result_line(FORA, "indexed", "(A1)", "1758500000 1", "0")
    )
    return {
        "p5_falha_de_transporte": scenario(
            [scan_step(texto, PLANILHA)],
            tree,
            writer="scripted",
            responses=[
                {"success": False, "stdout": "Erro SSH: Authentication timeout ao conectar em 203.0.113.20"}
            ],
        ),
        "p5_sucesso_sem_result": scenario(
            [scan_step(texto, PLANILHA)],
            tree,
            writer="scripted",
            responses=[{"success": True, "stdout": 'invalid command name "ArchiveEntry"\n%\n'}],
        ),
        "p5_resposta_vazia": scenario(
            [scan_step(texto, None)], tree, writer="scripted", responses=[{"success": True, "stdout": ""}]
        ),
        "p5_datas_e_tamanhos_estranhos": scenario(
            [scan_step(texto, PLANILHA)], tree, writer="scripted", responses=[{"stdout": datas}]
        ),
        "p5_simulacao_com_writer": scenario(
            [scan_step(texto, PLANILHA)], tree, writer="scripted", dry_run=True
        ),
        "p5_simulacao_sem_writer": scenario([scan_step(texto, PLANILHA)], tree, dry_run=True),
        "p5_sem_writer_e_sem_dry_run": scenario([scan_step(texto, PLANILHA)], tree, dry_run=False),
        "p5_writer_em_dry_run_como_a_cli": scenario([scan_step(texto, PLANILHA)], tree, writer="dry_writer"),
        "p5_consulta_direta": scenario(
            [
                step(
                    "query_p5_indexing",
                    [p5(PROJECT), p5(CAMPANHA)],
                    {p5(CAMPANHA): "(Manual) 11651.0"},
                    callback=True,
                ),
                step("query_p5_indexing", []),
                step("query_p5_indexing", [p5(PROJECT), p5(PROJECT)], None),
            ],
            tree,
            writer="scripted",
            responses=[
                {"stdout": result_line(CAMPANHA, "INDEXED", "T1  T2", "5", "7")},
                {"stdout": ""},
                {"stdout": "x"},
            ],
        ),
        "p5_consulta_direta_simulada": scenario(
            [
                step(
                    "query_p5_indexing",
                    ["/v/CLIENTE_B/x", "/v/Concluido", "/v/concluído", "/v/outro"],
                    callback=True,
                ),
                step("query_p5_indexing", ["/v/a"], {"/v/a": "1"}),
                step("query_p5_indexing", ["/v/a"], ["mapa", "invalido"]),
            ],
            tree,
        ),
        "converte_caminhos": scenario(
            [
                step("convert_path", text)
                for text in (PROJECT, "Y:/a/b", "D:", "/Volumes/x/y", "sem\\unidade", "")
            ],
            tree,
            writer="scripted",
        ),
        "converte_caminhos_sem_writer": scenario(
            [
                step("convert_path", text)
                for text in (PROJECT, "Y:/a/b", "D:", "/Volumes/x/y", "sem\\unidade", "")
            ],
            tree,
            volume="/Volumes/outro/",
        ),
    }


def _planilha(tree: Path) -> dict[str, dict[str, Any]]:
    """Cenários do índice da planilha: todas as formas de casar (ou não) uma linha com a pasta."""
    nfd = "Y:\\00_NOVOS_NEGOCIOS\\260101_Produc\u0327a\u0303o_Ac\u0327a\u0303o"
    texto = f"{PROJECT}\n{CAMPANHA}\n{CLIENTE_B}\n{ACENTO}\n{SEM_DATA}\n{FORA}"
    casos = {
        "aspas_barras_e_maiusculas": sheet(
            [
                [f"  '{PROJECT.upper()}\\'  ", " concluído ", " 123 ", " 01/02/2026 ", " 10 GB "],
                [CAMPANHA.replace("\\", "/") + "/", "LOGADO", "", "", ""],
                [nfd, "Concluido", "(manual)  55", "2026-03-04", ""],
            ]
        ),
        "nome_de_pasta_primeira_vence_caminho_ultima_vence": sheet(
            [
                ["X:\\A\\260923_cliente_b_teste", "Processar", "1", "01/01/2026", "1 GB"],
                ["W:\\B\\260923_CLIENTE_B_TESTE", "Concluido", "2", "02/02/2026", "2 GB"],
                [PROJECT, "Processar", "3", "", ""],
                [PROJECT, "Concluido", "4", "", ""],
                ["sem_data", "Logado", "((77))", "", ""],
            ]
        ),
        "caminho_normalizado_vence_o_nome_da_pasta": sheet(
            [
                ["X:\\OUTRA\\260922_cliente_a_campanha", "Processar", "1", "01/01/2026", "1 GB"],
                [CAMPANHA.upper().replace("\\", "/") + "/", "Concluido", "2", "02/02/2026", "2 GB"],
            ]
        ),
        "status_vazio_nan_e_nulo": sheet(
            [
                [PROJECT, "", "1", "", ""],
                [CAMPANHA, "nan", "2", "", ""],
                [CLIENTE_B, None, "3", "", ""],
                [ACENTO, "@nan", "4", "", ""],
                [SEM_DATA, "None", "5", "", ""],
                ["", "Concluido", "6", "", ""],
                [None, "Concluido", "7", "", ""],
                [FORA, "Estado não identificado", "nan", "NONE", "NaN"],
            ]
        ),
        "duas_colunas": sheet([[PROJECT, "Concluido"], [CAMPANHA, "Erro"]], ["A", "B"]),
        "tres_colunas": sheet(
            [[PROJECT, "Logado", "(Manual) 9"], [CAMPANHA, "Concluido", ""]], ["A", "B", "C"]
        ),
        "uma_coluna": sheet([[PROJECT]], ["A"]),
        "sem_linhas": sheet([]),
        "colunas_numeradas": sheet([[PROJECT, "Concluido", "8", "05/05/2026", "5 GB"]], [0, 1, 2, 3, 4]),
        "cabecalhos_vazios": sheet(
            [[PROJECT, "Concluido", "8", "05/05/2026", "5 GB"]], ["a", "b", "", "", ""]
        ),
        "cabecalhos_repetidos": sheet([[PROJECT, "Concluido", "8", "9", "5"]], ["a", "b", "X", "X", "t"]),
        "numeros_na_planilha": sheet([[PROJECT, "Concluido", 11267.0, 20260804, 580]]),
        "registros_como_o_teste_v2": {"records": [{"Caminho": f'"{CAMPANHA}"', "Status": "Concluido"}]},
    }
    cenarios = {
        f"planilha_{nome}": scenario([scan_step(texto, dados)], tree) for nome, dados in casos.items()
    }
    cenarios["planilha_nula_e_com_p5"] = scenario(
        [scan_step(texto, None), scan_step(texto, casos["aspas_barras_e_maiusculas"])],
        tree,
        writer="scripted",
        responses=[{"stdout": ""}, {"success": False, "stdout": "timeout"}],
    )
    return cenarios


def _disco(tree: Path) -> dict[str, dict[str, Any]]:
    """Cenários de disco: medição direta, falhas de listagem e de pool roteirizadas."""
    negado = "PermissionError: [Errno 13] acesso negado (roteiro)"
    medidas = [step("get_quick_folder_stats", PROJECT, depth) for depth in (0, 1, 2, 3, 4, 5, 6, 99)]
    medidas += [
        step("get_quick_folder_stats", text)
        for text in (PROJECT, TODAS, WEB + "\\", "Y:\\raiz_solto.txt", FORA)
    ]
    return {
        "medicao_direta": scenario(medidas, tree),
        "raiz_com_categoria_sem_acesso": scenario(
            [scan_step(TODAS)], tree, fs_fail={"iterdir": {WEB: negado}}
        ),
        "raiz_com_categoria_ilegivel": scenario(
            [scan_step(TODAS)], tree, fs_fail={"is_dir": {"Y:\\02_VAZIA": negado}}
        ),
        "raiz_sem_acesso_para_listar": scenario(
            [scan_step(TODAS)], tree, fs_fail={"iterdir": {TODAS: negado}}
        ),
        "raiz_com_projeto_ilegivel": scenario(
            [scan_step(TODAS)], tree, fs_fail={"is_dir": {CAMPANHA: negado}}
        ),
        "categoria_sem_acesso_para_listar": scenario(
            [scan_step(WEB)], tree, fs_fail={"iterdir": {WEB: negado}}
        ),
        "categoria_com_exists_que_falha": scenario([scan_step(WEB)], tree, fs_fail={"exists": {WEB: negado}}),
        "raiz_com_is_dir_que_falha": scenario([scan_step(TODAS)], tree, fs_fail={"is_dir": {TODAS: negado}}),
        "pool_falha_ao_criar": scenario([scan_step(WEB)], tree, pool="raise_on_create"),
        "pool_falha_no_meio": scenario([scan_step(WEB)], tree, pool="raise_on_map"),
        "medicao_com_erro_inesperado": scenario(
            [scan_step(PROJECT + "\n" + CAMPANHA)],
            tree,
            fs_fail={"scandir": {PROJECT: "RuntimeError: disco sumiu"}},
        ),
        "medicao_com_erro_de_sistema": scenario(
            [scan_step(PROJECT + "\n" + CAMPANHA)],
            tree,
            fs_fail={"scandir": {PROJECT + "\\n1": negado, CAMPANHA: "OSError: unidade desconectada"}},
        ),
    }


def build_scenarios(tree: Path) -> dict[str, dict[str, Any]]:
    """Monta todos os cenários para a árvore de pastas dada."""
    return {**_raiz(tree), **_categoria(tree), **_p5(tree), **_planilha(tree), **_disco(tree)}


NOMES = sorted(build_scenarios(Path("arvore")))


@pytest.fixture(scope="module")
def cenarios(tmp_path_factory: pytest.TempPathFactory) -> dict[str, dict[str, Any]]:
    """Cria a árvore de pastas real em diretório temporário e monta os cenários sobre ela."""
    tree = build_tree(tmp_path_factory.mktemp("varredura") / "arvore")
    return build_scenarios(tree)


@pytest.fixture(scope="module")
def legado(tmp_path_factory: pytest.TempPathFactory, cenarios: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Roda todos os cenários no scanner do legado, em um subprocesso isolado."""
    return run_legacy_scan(make_sandbox(tmp_path_factory.mktemp("varredura_legado")), cenarios)


@pytest.mark.parametrize("nome", NOMES)
def test_varredura_igual_ao_legado(nome: str, cenarios: dict[str, Any], legado: dict[str, Any]) -> None:
    """Mesmas entradas: mesmos registros, mesmo progresso, mesmos comandos ao P5 e mesmos logs herdados."""
    compare_scan(legado, nome, cenarios[nome])


def _result(legado: dict[str, Any], nome: str, passo: int = 0) -> Any:
    """Devolve o retorno de um passo do legado."""
    return legado[nome]["steps"][passo]["result"]


def _logs(legado: dict[str, Any], nome: str, nivel: str) -> list[str]:
    """Devolve as mensagens de log do legado em um nível."""
    eventos = legado[nome]["events"]
    return [event["msg"] for event in eventos if event["kind"] == "log" and event["level"] == nivel]


def test_o_legado_fez_o_que_os_cenarios_esperam(legado: dict[str, Any]) -> None:
    """Confere no LEGADO os pontos que dão sentido ao golden (senão a comparação seria de vazio com vazio)."""
    raiz = _result(legado, "raiz_formas_de_escrever", 0)
    assert len(raiz) == 10 and raiz[0] == PROJECT and raiz[1] == ACENTO and raiz[2] == SEM_DATA
    assert raiz[3:8] == [CAMPANHA, CLIENTE_B, WEB + "\\B_MAIUSCULO", WEB + "\\a_item", WEB + "\\b_minusculo"]
    assert raiz[8:] == ["Y:\\za_minuscula\\proj1", "Y:\\Zb_MAIUSCULA\\proj2"]
    assert _result(legado, "raiz_formas_de_escrever", 2)[0] == "Y:00_NOVOS_NEGOCIOS\\250315_PROGRAMA_Z_MARCO"
    medidas = [step["result"] for step in legado["medicao_direta"]["steps"]]
    assert medidas[0] == [2, 1000, 0.0] and medidas[4] == [PROJECT_FILES, PROJECT_BYTES, 0.0]
    assert medidas[5][1] == PROJECT_BYTES + 50000 and medidas[6][1] == medidas[7][1] == PROJECT_BYTES + 650000
    assert medidas[-2] == [0, 0, 0.0] and medidas[-1] == [0, 0, 0.0]
    registros = _result(legado, "raiz_completa_com_planilha_e_p5")
    assert [r["p5_status_str"] for r in registros[:5]] == [
        "Logado (A00001L8, A00002L8)",
        "Erro P5: handle not found",
        "Não Logado",
        "Não Logado",
        "Logado",
    ]
    assert [r["selected"] for r in registros[:5]] == [False, True, True, True, False]
    assert registros[0]["size"] == "7.600 B" and registros[0]["archive_size"] == "140.660.178.944 B"
    assert registros[0]["archive_date"] == datetime.fromtimestamp(1758500000).strftime("%d/%m/%Y")
    assert registros[4]["archive_size_bytes"] == 19553796096 and registros[4]["lto_tape"] == "11700.0"


def test_o_legado_passou_pelos_caminhos_de_erro(legado: dict[str, Any]) -> None:
    """Confere no LEGADO que as falhas roteirizadas caíram onde o cenário diz."""
    assert _logs(legado, "raiz_com_categoria_sem_acesso", "WARNING") == [
        "Não foi possível acessar a pasta de categoria '01_CLIENTE_A': [Errno 13] acesso negado (roteiro)"
    ]
    assert len(_result(legado, "raiz_com_categoria_sem_acesso")) == 5
    assert _logs(legado, "raiz_com_categoria_ilegivel", "ERROR") == [
        "Erro ao listar a raiz 'Y:\\': [Errno 13] acesso negado (roteiro)"
    ]
    assert _logs(legado, "categoria_sem_acesso_para_listar", "WARNING") == [
        "Erro ao listar subpastas de 'Y:\\01_CLIENTE_A': [Errno 13] acesso negado (roteiro)"
    ]
    assert legado["categoria_com_exists_que_falha"]["steps"][0]["raised"].startswith("PermissionError")
    assert legado["planilha_cabecalhos_repetidos"]["steps"][0]["raised"].startswith("ValueError")
    assert _logs(legado, "medicao_com_erro_inesperado", "DEBUG")[-1].startswith(
        "Erro ao calcular estatísticas"
    )
    assert _result(legado, "medicao_com_erro_de_sistema")[0]["size_bytes"] == 3500
    falha = _result(legado, "p5_falha_de_transporte")
    assert falha[1]["p5_status_str"] == "Erro P5: Erro SSH: Authentication "
    assert falha[2]["archive_size"] == "-- (P5 Offline)" and falha[0]["archive_size"] == "580 GB (Planilha)"
    cli = legado["p5_writer_em_dry_run_como_a_cli"]
    assert cli["snapshot"]["current_action"] == "[Simulação] Consultando catálogo P5 para 4 item(ns)"
    assert cli["snapshot"]["last_output"] == "Mock output for dry run"
    for nome in ("pool_falha_ao_criar", "pool_falha_no_meio"):
        assert [r["file_count"] for r in _result(legado, nome)] == [2, 1, 0, 0, 0]


def test_progresso_e_comandos_do_legado(legado: dict[str, Any]) -> None:
    """O legado avisou 10, 15, 40, 50..98 e 100 e mandou UM lote com a proc e um check_entry por pasta."""
    eventos = legado["raiz_completa_com_planilha_e_p5"]["events"]
    progresso = [event["args"] for event in eventos if event["kind"] == "progress"]
    assert [item[0] for item in progresso[:3]] == [10, 15, 40] and progresso[-1][0] == 100
    assert all(item[1] == 100 for item in progresso)
    assert progresso[3] == [54, 100, "Cruzando [1/10]: 250315_PROGRAMA_Z_MARCO"]
    lotes = [event["commands"] for event in eventos if event["kind"] == "run_commands"]
    assert len(lotes) == 1 and len(lotes[0]) == 11
    assert lotes[0][0].startswith("proc check_entry {orig_p job_id} {")
    assert lotes[0][1] == f"check_entry {{{p5(PROJECT)}}} {{11267}}"
    assert lotes[0][4] == f"check_entry {{{p5(CAMPANHA)}}} {{11651}}"
    assert lotes[0][5] == f"check_entry {{{p5(CLIENTE_B)}}} {{117000}}"
    pools = [event for event in eventos if event["kind"] == "pool"]
    assert pools == [{"kind": "pool", "max_workers": 8, "mode": "ok"}]

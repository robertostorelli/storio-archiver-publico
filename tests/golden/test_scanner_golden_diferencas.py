"""Golden da varredura: funções puras, legado nativo e as diferenças declaradas (uma por teste).

Diferenças declaradas da varredura (cada uma com um `test_diferenca_*`):

1. semântica de caminho do Windows em qualquer sistema, mais o mapa de unidades (`path_map`) fora dele;
2. nome padrão do CSV com "storio" (em `test_scanner_golden_tabela.py`);
3. exportação com tamanho None não quebra (em `test_scanner_golden_tabela.py`);
4. rastreador P5 por instância (o do writer), no lugar do estado global de classe do legado;
5. senha do awsock mascarada nas linhas de log (regra geral do projeto: nunca registrar senha em claro).
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

from storio_archiver.p5.client import P5Client, P5Deps
from storio_archiver.p5.tracker import IDLE_ACTION, P5Tracker
from storio_archiver.scanner.deps import ScanDeps
from storio_archiver.scanner.service import FolderScanner
from storio_archiver.scanner.sizes import parse_size_to_bytes

from .harness import LegacySandbox
from .scanner_support import (
    P5_CONFIG,
    P5_PASSWORD,
    PROJECT,
    build_tree,
    compare_scan,
    first_difference,
    make_sandbox,
    p5,
    result_line,
    run_legacy_scan,
    run_new_scan,
    scan_step,
    scenario,
    sheet,
    step,
)

NATIVA = "arvore_nativa"
AWSOCK = f"awsock://operador:{P5_PASSWORD}@203.0.113.9:9001"
CAMPANHA = "Y:\\01_CLIENTE_A\\260922_CLIENTE_A_CAMPANHA"

CAMINHOS_PUROS = [
    "Y:\\",
    "Y:/",
    "Y:",
    "y:",
    " Y:\\ ",
    "Y:\\\\//",
    "/",
    "\\",
    "//",
    "",
    "YY:\\",
    "1:\\",
    "Y:\\00_NOVOS_NEGOCIOS",
    "Y:\\00_NOVOS_NEGOCIOS\\",
    "Y:\\00_NOVOS_NEGOCIOS\\250315_PROGRAMA_Z_MARCO",
    "Y:/00_NOVOS_NEGOCIOS/PROJETO",
    "Y:\\250315_NA_RAIZ",
    "Y:250315_RELATIVO_A_UNIDADE",
    "250315_SOLTO",
    "2503150_SETE_DIGITOS",
    "25031_CINCO",
    "250315-SEM-SUBLINHADO",
    "pasta\\250315_X",
    "a\\b",
    "a\\b\\c",
    "a/b/c",
    "/Volumes/acervo",
    "/Volumes/acervo/01_X",
    "\\\\servidor\\compartilhamento",
    "\\\\servidor\\compartilhamento\\pasta",
    "\\\\servidor\\compartilhamento\\a\\b",
    "Y:\\a\\..\\b",
    "Y:\\pasta com espaço\\ação",
    ".",
    "..",
    "Y:\\.\\x",
]

TAMANHOS: list[Any] = [
    None,
    "",
    "  ",
    "nan",
    "None",
    "--",
    "152 GB",
    "51,4 GB",
    "1.5 TB",
    "1,5tb",
    "300 MB",
    "12 kb",
    "512 B",
    "1.024 B",
    "B",
    "GB",
    "1.2.3 GB",
    "abc",
    "1518.5",
    "1518,5",
    "49999",
    "50000",
    "50 000",
    "123456789",
    "-3",
    "1e3",
    "inf",
    "-inf",
    "NaN ",
    "0",
    "0 GB",
    "10 GBs e 5 MB",
    "5 MB de 10 GB",
    152,
    51.4,
    60000.7,
    True,
    "１２３",
]

SIZES_DRIVER = """
import json as _json_file
import scanner as _scanner


def _size(value):
    try:
        return {"value": _scanner.parse_size_to_bytes(value)}
    except Exception as exc:
        return {"raised": type(exc).__name__ + ": " + str(exc)}


with open(__VALUES__, encoding="utf-8") as _handle:
    golden_emit([_size(value) for value in _json_file.load(_handle)])
"""


@pytest.fixture(scope="module")
def sandbox(tmp_path_factory: pytest.TempPathFactory) -> LegacySandbox:
    """Cria o sandbox do legado com uma árvore de pastas DENTRO dele (para os cenários nativos)."""
    box = make_sandbox(tmp_path_factory.mktemp("varredura_diferencas"))
    build_tree(box.root / NATIVA)
    return box


def _nativos() -> dict[str, dict[str, Any]]:
    """Cenários sem nenhum dublê de caminho: o legado usa o pathlib e o os do sistema onde o teste roda."""
    planilha = sheet([[f"{NATIVA}\\01_CLIENTE_A\\260922_CLIENTE_A_CAMPANHA", "Concluido", "7", "", ""]])
    return {
        "nativo_categoria_relativa": scenario([scan_step(NATIVA, planilha)], native=True),
        "nativo_categoria_de_dois_niveis": scenario(
            [scan_step(f"{NATIVA}\\01_CLIENTE_A\n{NATIVA}/00_NOVOS_NEGOCIOS", planilha)], native=True
        ),
        "nativo_projeto_do_windows": scenario(
            [step("is_project_folder", PROJECT), scan_step(PROJECT, None)], native=True
        ),
    }


def _puros(tree: Path) -> dict[str, dict[str, Any]]:
    """Cenários das funções puras e das diferenças 4 e 5 (com a unidade "Y:" apontada para a árvore)."""
    com_senha = (
        f"nsdchat: conectando em {AWSOCK}\n"
        + result_line(PROJECT, "indexed", "A1", "1758500000", "10")
        + f"aviso: sessão {AWSOCK} reaproveitada\n"
    )
    return {
        "raiz_de_unidade_tabela": scenario([step("is_drive_root", text) for text in CAMINHOS_PUROS], tree),
        "projeto_tabela": scenario([step("is_project_folder", text) for text in CAMINHOS_PUROS], tree),
        "rastreador": scenario(
            [scan_step(PROJECT, None)], tree, writer="scripted", responses=[{"stdout": ""}]
        ),
        "senha_na_resposta": scenario(
            [scan_step(PROJECT, None), scan_step(PROJECT + "\n" + CAMPANHA, None)],
            tree,
            writer="scripted",
            responses=[
                {"success": True, "stdout": com_senha},
                {"success": False, "stdout": f"Command '['nsdchat', '-s', '{AWSOCK}']' timed out"},
            ],
        ),
    }


@pytest.fixture(scope="module")
def cenarios(sandbox: LegacySandbox) -> dict[str, dict[str, Any]]:
    """Monta os cenários deste arquivo sobre a árvore criada dentro do sandbox."""
    return {**_nativos(), **_puros(sandbox.root / NATIVA)}


@pytest.fixture(scope="module")
def legado(sandbox: LegacySandbox, cenarios: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Roda os cenários no scanner do legado, em um subprocesso isolado."""
    return run_legacy_scan(sandbox, cenarios)


@pytest.mark.parametrize("nome", ["raiz_de_unidade_tabela", "projeto_tabela"])
def test_funcoes_puras_iguais_ao_legado(nome: str, cenarios: dict[str, Any], legado: dict[str, Any]) -> None:
    """is_drive_root e is_project_folder dão o mesmo resultado do legado (no Windows) para a tabela toda."""
    compare_scan(legado, nome, cenarios[nome])
    resultados = [item["result"] for item in legado[nome]["steps"]]
    assert True in resultados and False in resultados


def test_parse_size_to_bytes_igual_ao_legado(sandbox: LegacySandbox) -> None:
    """parse_size_to_bytes (definida e não usada pelo legado) devolve o mesmo valor ou a mesma exceção."""
    values_file = sandbox.root / "_tamanhos.json"
    values_file.write_text(json.dumps(TAMANHOS, ensure_ascii=True), encoding="utf-8")
    legacy = sandbox.run(SIZES_DRIVER.replace("__VALUES__", json.dumps(str(values_file)))).value
    new = []
    for value in TAMANHOS:
        try:
            new.append({"value": parse_size_to_bytes(value)})
        except Exception as exc:
            new.append({"raised": type(exc).__name__ + ": " + str(exc)})
    assert not first_difference(legacy, new)
    assert legacy[6] == {"value": 152 * 1024**3} and legacy[18] == {"value": int(1518.5 * 1024**3)}
    assert legacy[21] == {"value": 50000} and legacy[0] == {"value": None}


@pytest.mark.skipif(os.name != "nt", reason="o legado nativo só é a referência quando o sistema é o Windows")
@pytest.mark.parametrize("nome", sorted(_nativos()))
def test_legado_nativo_no_windows(
    nome: str,
    sandbox: LegacySandbox,
    cenarios: dict[str, Any],
    legado: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No Windows o legado roda sem dublê de caminho (pathlib e os nativos) e o app novo dá o mesmo."""
    monkeypatch.chdir(sandbox.root)
    compare_scan(legado, nome, cenarios[nome])


@pytest.mark.skipif(os.name == "nt", reason="no Windows não há diferença: o legado nativo já é a referência")
def test_diferenca_semantica_do_windows_fora_do_windows(
    sandbox: LegacySandbox,
    cenarios: dict[str, Any],
    legado: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Diferença 1: fora do Windows o legado trata "\\" como letra do nome; o novo calcula como no Windows."""
    monkeypatch.chdir(sandbox.root)
    antigo = legado["nativo_categoria_relativa"]["steps"][0]["result"]
    novo = run_new_scan(cenarios["nativo_categoria_relativa"]).result["steps"][0]["result"]
    # Mesmas pastas achadas no disco; só a forma do caminho muda ("/" do sistema x "\\" do Windows).
    assert [r["local_path"] for r in antigo] != [r["local_path"] for r in novo]
    assert [r["local_path"].replace("/", "\\") for r in antigo] == [r["local_path"] for r in novo]
    assert all(r["local_path"].startswith(NATIVA + "\\") for r in novo)
    campos = ("folder_name", "p5_path", "file_count", "size_bytes", "p5_status_str", "sheet_status")
    assert [[r[c] for c in campos] for r in antigo] == [[r[c] for c in campos] for r in novo]
    # Caminho de Windows digitado fora do Windows: o legado não vê projeto nem nome de pasta; o novo vê.
    assert legado["nativo_projeto_do_windows"]["steps"][0]["result"] is False
    assert legado["nativo_projeto_do_windows"]["steps"][1]["result"][0]["folder_name"] == PROJECT
    projeto = run_new_scan(cenarios["nativo_projeto_do_windows"]).result["steps"]
    assert projeto[0]["result"] is True
    assert projeto[1]["result"][0]["folder_name"] == "250315_PROGRAMA_Z_MARCO"
    # Categoria escrita com "\\": o legado procura uma pasta com a barra no nome e não expande nada.
    dois = legado["nativo_categoria_de_dois_niveis"]["steps"][0]["result"]
    novos = run_new_scan(cenarios["nativo_categoria_de_dois_niveis"]).result["steps"][0]["result"]
    assert dois[0]["local_path"] == f"{NATIVA}\\01_CLIENTE_A" and len(dois) == 1 + 3
    assert (
        len(novos) == 5 + 3 and novos[0]["local_path"] == f"{NATIVA}\\01_CLIENTE_A\\260922_CLIENTE_A_CAMPANHA"
    )


def test_diferenca_mapa_de_unidades(sandbox: LegacySandbox) -> None:
    """Diferença 1: fora do Windows o disco é acessado pelo mapa de unidades; no Windows o mapa é ignorado."""
    tree = sandbox.root / NATIVA
    mapeado = FolderScanner(deps=ScanDeps(path_map={"y:": str(tree)}, os_name="posix"))
    paths = mapeado.parse_input_paths("Y:\\01_CLIENTE_A")
    assert (
        paths[0] == CAMPANHA
        and len(paths) == 5
        and all(path.startswith("Y:\\01_CLIENTE_A\\") for path in paths)
    )
    assert mapeado.get_quick_folder_stats(CAMPANHA) == (2, 3072, 0.0)
    record = mapeado.scan_and_compare(CAMPANHA)[0]
    assert (record["local_path"], record["folder_name"], record["size_bytes"]) == (
        CAMPANHA,
        "260922_CLIENTE_A_CAMPANHA",
        3072,
    )
    assert record["p5_path"] == "/Volumes/volume_ocf/01_CLIENTE_A/260922_CLIENTE_A_CAMPANHA"
    sem_mapa = FolderScanner(deps=ScanDeps(os_name="posix"))
    assert sem_mapa.parse_input_paths("Y:\\01_CLIENTE_A") == ["Y:\\01_CLIENTE_A"]
    assert sem_mapa.get_quick_folder_stats(CAMPANHA) == (0, 0, 0.0)
    if os.name != "nt":
        # No Windows o caminho é usado como está (não existe unidade "Y:" na máquina de teste).
        no_windows = FolderScanner(deps=ScanDeps(path_map={"Y:": str(tree)}, os_name="nt"))
        assert no_windows.parse_input_paths("Y:\\01_CLIENTE_A") == ["Y:\\01_CLIENTE_A"]
        assert no_windows.get_quick_folder_stats(CAMPANHA) == (0, 0, 0.0)


def test_diferenca_rastreador_por_instancia(cenarios: dict[str, Any], legado: dict[str, Any]) -> None:
    """Diferença 4: a ação vai para o rastreador do writer (o mesmo do fluxo), não para um estado global."""
    esperado = "Consultando catálogo P5 para 1 item(ns)"
    assert legado["rastreador"]["snapshot"]["current_action"] == esperado  # no legado: P5Tracker de classe
    run = compare_scan(legado, "rastreador", cenarios["rastreador"])
    assert run.writer is not None and run.scanner.tracker is run.writer.deps.tracker
    assert run.writer.deps.tracker.current_action == esperado
    assert run.deps.tracker.current_action == IDLE_ACTION  # o rastreador avulso das dependências não é usado
    compartilhado = P5Tracker()
    primeiro = P5Client(dict(P5_CONFIG), dry_run=True, deps=P5Deps(tracker=compartilhado, env={}))
    segundo = P5Client(dict(P5_CONFIG), dry_run=True, deps=P5Deps(env={}))
    FolderScanner(writer=primeiro).query_p5_indexing([p5(PROJECT)])
    assert compartilhado.current_action == "[Simulação] " + esperado
    assert segundo.deps.tracker.current_action == IDLE_ACTION
    sem_writer = FolderScanner(deps=ScanDeps(tracker=compartilhado))
    sem_writer.query_p5_indexing(["/a", "/b"])
    assert compartilhado.current_action == "Consultando catálogo P5 para 2 item(ns)"


def _mask(value: Any) -> Any:
    """Aplica ao relato do legado a diferença 5: a senha do awsock vira "***" nos textos de log."""
    return value.replace(f":{P5_PASSWORD}@", ":***@") if isinstance(value, str) else value


def test_diferenca_senha_awsock_mascarada_nos_logs(cenarios: dict[str, Any], legado: dict[str, Any]) -> None:
    """Diferença 5: o legado grava a senha do awsock no log; o app novo grava "***" e o resto é idêntico."""
    antigo = legado["senha_na_resposta"]
    logs_antigos = [event for event in antigo["events"] if event["kind"] == "log"]
    assert sum(P5_PASSWORD in event["msg"] + event["dev"] for event in logs_antigos) == 3
    run = run_new_scan(cenarios["senha_na_resposta"])
    for record in run.records:
        assert P5_PASSWORD not in record["msg"] + record["dev"] + json.dumps(record["fields"], default=str)
    assert sum("awsock://operador:***@" in record["msg"] + record["dev"] for record in run.records) >= 3
    mascarado = dict(antigo)
    mascarado["events"] = [
        {key: _mask(value) if event["kind"] == "log" else value for key, value in event.items()}
        for event in antigo["events"]
    ]
    assert not first_difference(mascarado, run.result)
    # Preservado: o retorno (registros) continua cru, como no legado; quem exibe é que mascara.
    assert run.result["steps"] == antigo["steps"]

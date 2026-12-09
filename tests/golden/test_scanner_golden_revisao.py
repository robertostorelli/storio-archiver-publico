"""Golden da varredura, reforço da revisão: regras que o golden original deixava passar sem prova.

A revisão trocou, uma a uma, as regras de `records.py`, `sheet_index.py` e `core/winpath.py` e rodou o
golden: várias trocas passavam (por exemplo tirar o `.lower()` da chave de caminho, porque todos os
caminhos dos cenários já eram maiúsculos e o casamento pelo nome da pasta "salvava" o resultado). Os
cenários daqui fecham esses buracos, sempre comparando com o scanner do LEGADO no sandbox:

- chaves da planilha: minúsculas e NFC nas duas chaves, barra dobrada, "\\." e "\\" no fim do caminho;
- regras de job e status: "(Manual)" sozinho, "( Manual )", parênteses nas pontas e no meio, status que
  só começa com "Concluido", job com a palavra "Erro", caminho "nan", aspas com espaço dentro;
- colunas pela posição com 4 e com 6 colunas;
- números quebrados do P5 (btime e tamanho com ponto/expoente) e tamanho devolvido para item não indexado;
- caminhos de Windows: "Y:\\A\\250101_B", "y:/a/b/", "Y:", compartilhamento "\\\\srv\\share" com mapa;
  a unidade sem barra ("Y:") gera um caminho P5 colado ao nome do volume (preservado; pendência do dono);
- entrada: aspas com espaço dentro e os separadores de linha de `str.splitlines()` (\\r\\n, \\x0b, \\u2028);
- disco: pasta oculta ilegível na raiz, categoria que falha com erro que não é de sistema, medição
  interrompida no meio e tamanho em GB com 2 casas (arquivo de 16 MiB; os outros cenários só davam 0.0);
- falha do P5 com espaços e quebras de linha na saída (o texto do erro é guardado cru).

A maioria das regras tem a mutação correspondente em `MUTACOES` (o cenário TEM de divergir do legado
quando a regra muda). Só entram mutações que divergem em qualquer sistema e fuso (nada que dependa da
hora local nem da ordem em que o sistema lista as pastas).
"""

from __future__ import annotations

import ntpath
import re
import unicodedata
from pathlib import Path, PureWindowsPath
from typing import Any

import pytest

from storio_archiver.scanner import catalog, records, resolver, service, sheet_index, stats

from .scanner_support import (
    PROJECT,
    VOLUME,
    build_tree,
    compare_scan,
    first_difference,
    make_sandbox,
    result_line,
    run_legacy_scan,
    run_new_scan,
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
EDICAO = "Y:\\09_FORA\\260202_Edição"
MISTO = "Y:\\09_FORA\\260303_MiXto"
UNC = "\\\\srv\\share"


def nfd(text: str) -> str:
    """Devolve o texto com os acentos decompostos (como o Mac e algumas planilhas gravam)."""
    return unicodedata.normalize("NFD", text)


def caso(number: int) -> str:
    """Devolve um projeto que não existe no disco (3 partes: é tratado como projeto direto)."""
    return f"Y:\\09_FORA\\2601{number:02d}_CASO"


PLANILHA_CHAVES = sheet(
    [
        # O nome da pasta (maiúsculo e decomposto) aparece primeiro em OUTRA unidade...
        ["X:\\OUTRA\\" + nfd("260101_Produção_Ação").upper(), "Processar", "1", "01/01/2026", "1 GB"],
        # ...mas o caminho completo (maiúsculo e decomposto) casa pela chave de caminho e vence.
        [nfd(ACENTO).upper(), "Concluido", "2", "02/02/2026", "2 GB"],
        ["Z:\\Q\\SEM_DATA", "Logado", "3", "", ""],
        ["W:\\K\\" + nfd("260202_Edição"), "Concluido", "4", "", ""],
        ["W:\\K\\260303_mixTO", "Concluido", "5", "", ""],
        ["X:\\OUTRA\\260922_cliente_a_campanha", "Processar", "6", "", ""],
        # Barra dobrada NÃO é normalizada na chave de caminho: esta linha não casa pelo caminho.
        ["Y:\\01_CLIENTE_A\\\\260922_CLIENTE_A_CAMPANHA", "Concluido", "7", "", ""],
        ["V:\\R\\b_minusculo\\.", "Logado", "8", "", ""],
        ["V:\\R\\a_item\\", "Logado", "9", "", ""],
    ]
)
TEXTO_CHAVES = "\n".join([ACENTO, SEM_DATA, EDICAO, MISTO, CAMPANHA, WEB + "\\b_minusculo", WEB + "\\a_item"])

PLANILHA_JOBS = sheet(
    [
        [caso(1), "Concluido", "(Manual)", "", ""],
        [caso(2), "Concluido", "( Manual ) 10", "", ""],
        [caso(3), "Logado", ")x(", "", ""],
        [caso(4), "Concluido", "11267 (Manual)", "", ""],
        [caso(5), "Concluido parcial", "5", "", ""],
        [caso(6), "Logado manualmente", "6", "", ""],
        [caso(7), "Concluido", "Erro 12", "", ""],
        [f'" {caso(8)} "', "Concluido", "8", "", ""],
        ["@nan", "Concluido", "9", "", ""],
        ["Z:\\", "Concluido", "11", "", ""],
    ]
)
TEXTO_JOBS = "\n".join([*(caso(number) for number in range(1, 9)), "nan"])

RESPOSTA_QUEBRADA = (
    result_line(PROJECT, "indexed", "A1", "1758500000.5", "1e3")
    + result_line(CAMPANHA, "unknown", "V9", "1758500000", "77")
    + result_line(CLIENTE_B, "indexed", "A2 A3", " 1758500000 9 ", " 2048 9 ")
)

PLANILHA_WINDOWS = sheet(
    [
        ["Y:/a/250101_b/", "Concluido", "21", "", ""],
        ["Y:\\A\\B", "Logado", "22", "", ""],
        ["//SRV/SHARE/X/", "Concluido", "23", "", ""],
        ["y:", "Logado", "24", "", ""],
    ]
)
CAMINHOS_WINDOWS = ["Y:\\A\\250101_B", "y:/a/b/", UNC + "\\x", "Y:"]
GRANDE = "Y:\\08_GRANDE\\260404_GRANDE"
BYTES_GRANDE = 16 * 1024 * 1024
SAIDA_COM_ESPACOS = "\n  Erro SSH: tempo esgotado ao conectar em 203.0.113.20  \n"
# str.splitlines() também parte em \r\n, \x0b, \x0c, \x1c, \x85 e \u2028 (preservado do legado).
LINHAS_ESTRANHAS = (
    f"{WEB}\r\nY:\\02_VAZIA\x0b{PROJECT}\u2028{CAMPANHA}\x1c{SEM_DATA}\x85{ACENTO}\x0cY:\\03_SO_ARQUIVOS"
)


def build_scenarios(tree: Path) -> dict[str, dict[str, Any]]:
    """Monta os cenários da revisão sobre a árvore de pastas dada."""
    com_unc = {"Y:": str(tree), UNC: str(tree)}
    return {
        "chaves_minusculas_nfc_e_barras": scenario([scan_step(TEXTO_CHAVES, PLANILHA_CHAVES)], tree),
        "regras_de_job_e_status": scenario(
            [
                scan_step(TEXTO_JOBS, PLANILHA_JOBS),
                scan_step("Y:\\", PLANILHA_JOBS, expand=False),
                scan_step(PROJECT.replace("\\", "/") + "/", None),
            ],
            tree,
        ),
        "planilha_quatro_colunas": scenario(
            [scan_step(PROJECT, sheet([[PROJECT, "Concluido", "8", "05/05/2026"]], ["a", "b", "c", "d"]))],
            tree,
        ),
        "planilha_seis_colunas": scenario(
            [
                scan_step(
                    PROJECT,
                    sheet([[PROJECT, "Concluido", "8", "05/05/2026", "5 GB", "sobra"]], list("abcdef")),
                )
            ],
            tree,
        ),
        "p5_numeros_quebrados": scenario(
            [scan_step(f"{PROJECT}\n{CAMPANHA}\n{CLIENTE_B}", None)],
            tree,
            writer="scripted",
            responses=[{"stdout": RESPOSTA_QUEBRADA}],
        ),
        "caminhos_do_windows": scenario(
            [step("parse_input_paths", text) for text in (*CAMINHOS_WINDOWS, UNC, UNC + "\\01_CLIENTE_A")]
            + [step("parse_input_paths", "/", False), step("parse_input_paths", "\\", False)]
            + [
                scan_step("\n".join(CAMINHOS_WINDOWS), PLANILHA_WINDOWS, expand=False),
                scan_step(UNC + "\\01_CLIENTE_A", PLANILHA_WINDOWS),
            ],
            tree,
            drive_map=com_unc,
        ),
        "raiz_categoria_e_projeto_repetidos": scenario(
            [scan_step(f"Y:\\\n{WEB}\n{PROJECT}\nY:/01_CLIENTE_A/\ny:\\01_CLIENTE_A", None)], tree
        ),
        "unidade_sem_barra_consulta_o_p5": scenario(
            [scan_step("Y:", None)], tree, writer="scripted", responses=[{"stdout": ""}]
        ),
        **_entrada_e_disco(tree),
    }


def _entrada_e_disco(tree: Path) -> dict[str, dict[str, Any]]:
    """Cenários de entrada (separadores de linha, aspas com espaço) e de disco (falhas e arredondamento)."""
    negado = "PermissionError: [Errno 13] acesso negado (roteiro)"
    return {
        "p5_falha_com_espacos_na_saida": scenario(
            [scan_step(f"{PROJECT}\n{CAMPANHA}", None)],
            tree,
            writer="scripted",
            responses=[{"success": False, "stdout": SAIDA_COM_ESPACOS}],
        ),
        "entrada_com_aspas_e_separadores_de_linha": scenario(
            [
                step("parse_input_paths", f"\" {WEB} \"\n' {PROJECT}\t'"),
                step("resolve_single_path", f'" {WEB} "'),
                step("parse_input_paths", LINHAS_ESTRANHAS),
            ],
            tree,
        ),
        "raiz_com_oculta_ilegivel": scenario(
            [scan_step("Y:\\")], tree, fs_fail={"is_dir": {"Y:\\.oculta": negado}}
        ),
        "raiz_com_categoria_que_falha_sem_ser_erro_de_sistema": scenario(
            [scan_step("Y:\\")], tree, fs_fail={"iterdir": {WEB: "RuntimeError: falha estranha"}}
        ),
        "medicao_interrompida_no_meio": scenario(
            [scan_step(f"{PROJECT}\n{CAMPANHA}")],
            tree,
            fs_fail={"scandir": {PROJECT + "\\n1": "RuntimeError: caiu no meio"}},
        ),
        "tamanho_em_gb_com_duas_casas": scenario([scan_step(GRANDE, None)], tree),
    }


NOMES = sorted(build_scenarios(Path("arvore")))


@pytest.fixture(scope="module")
def cenarios(tmp_path_factory: pytest.TempPathFactory) -> dict[str, dict[str, Any]]:
    """Cria a árvore real (em pasta com espaço e acento no nome) e monta os cenários sobre ela."""
    tree = build_tree(tmp_path_factory.mktemp("revisão da varredura") / "árvore de pastas")
    grande = tree / "08_GRANDE" / "260404_GRANDE" / "grande.bin"
    grande.parent.mkdir(parents=True)
    with open(grande, "wb") as handle:
        handle.truncate(BYTES_GRANDE)  # 16 MiB de zeros: 0,015625 GB, que arredonda para 0.02 (2 casas)
    return build_scenarios(tree)


@pytest.fixture(scope="module")
def legado(tmp_path_factory: pytest.TempPathFactory, cenarios: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Roda todos os cenários no scanner do legado, em um subprocesso isolado (também em pasta com acento)."""
    return run_legacy_scan(make_sandbox(tmp_path_factory.mktemp("legado da revisão")), cenarios)


@pytest.mark.parametrize("nome", NOMES)
def test_revisao_igual_ao_legado(nome: str, cenarios: dict[str, Any], legado: dict[str, Any]) -> None:
    """Mesmas entradas: mesmos registros, mesmo progresso, mesmos comandos ao P5 e mesmos logs herdados."""
    compare_scan(legado, nome, cenarios[nome])


def _registros(legado: dict[str, Any], nome: str, passo: int = 0) -> dict[str, dict[str, Any]]:
    """Devolve os registros de um passo do legado, por caminho local."""
    return {record["local_path"]: record for record in legado[nome]["steps"][passo]["result"]}


def test_o_legado_casa_as_chaves_como_a_revisao_descreve(legado: dict[str, Any]) -> None:
    """Confere no LEGADO: caminho sem diferenciar maiúsculas/acento vence; barra dobrada não casa."""
    registros = _registros(legado, "chaves_minusculas_nfc_e_barras")
    assert (registros[ACENTO]["sheet_status"], registros[ACENTO]["lto_tape"]) == ("Concluido", "2")
    assert registros[SEM_DATA]["lto_tape"] == "3" and registros[EDICAO]["lto_tape"] == "4"
    assert registros[MISTO]["lto_tape"] == "5"
    # A linha com "\\\\" não casa pelo caminho; quem responde é a primeira com o mesmo nome de pasta.
    assert (registros[CAMPANHA]["sheet_status"], registros[CAMPANHA]["lto_tape"]) == ("Processar", "6")
    assert registros[WEB + "\\b_minusculo"]["lto_tape"] == "8" and registros[WEB + "\\a_item"]["in_sheet"]


def test_o_legado_aplica_as_regras_de_job_e_status(legado: dict[str, Any]) -> None:
    """Confere no LEGADO os textos estranhos de job e status (preservados; pendências do dono)."""
    registros = _registros(legado, "regras_de_job_e_status")
    textos = [registros[caso(number)]["p5_status_str"] for number in range(1, 9)]
    assert textos[:4] == ["Logado (Manual)", "Logado (Manual 10)", "Logado (x)", "Logado (11267 (Manual)"]
    assert textos[4:6] == ["Não Logado", "Não Logado"] and textos[7] == "Logado (8)"
    assert textos[6] == "Logado (Erro 12)" and registros[caso(7)]["archive_size"] == "-- (P5 Offline)"
    assert registros[caso(1)]["archive_size"] == "-- (Tam. P5 N/D)"
    assert (registros["nan"]["in_sheet"], registros["nan"]["lto_tape"]) == (True, "9")
    raiz = _registros(legado, "regras_de_job_e_status", 1)["Y:\\"]
    assert (raiz["in_sheet"], raiz["folder_name"], raiz["sheet_status"]) == (False, "", "Não Cadastrado")
    com_barra = legado["regras_de_job_e_status"]["steps"][2]["result"][0]
    assert com_barra["local_path"].endswith("MARCO/") and com_barra["folder_name"].endswith("MARCO")
    assert com_barra["file_count"] == 5


def test_o_legado_le_colunas_e_numeros_como_a_revisao_descreve(legado: dict[str, Any]) -> None:
    """Confere no LEGADO: colunas pela posição (4 e 6) e números quebrados do P5 contando como ausentes."""
    quatro = legado["planilha_quatro_colunas"]["steps"][0]["result"][0]
    seis = legado["planilha_seis_colunas"]["steps"][0]["result"][0]
    assert (quatro["archive_date"], quatro["archive_size"]) == ("05/05/2026", "-- (Tam. P5 N/D)")
    assert (seis["archive_date"], seis["archive_size"]) == ("05/05/2026", "5 GB (Planilha)")
    numeros = _registros(legado, "p5_numeros_quebrados")
    assert (numeros[PROJECT]["archive_date"], numeros[PROJECT]["archive_size_bytes"]) == ("--", 0)
    assert numeros[PROJECT]["p5_status_str"] == "Logado (A1)"
    assert (numeros[CAMPANHA]["archive_size_bytes"], numeros[CAMPANHA]["archive_size"]) == (0, "--")
    assert numeros[CLIENTE_B]["archive_size_bytes"] == 2048 and numeros[CLIENTE_B]["archive_date"] != "--"


def test_o_legado_no_windows_trata_os_caminhos_assim(legado: dict[str, Any]) -> None:
    """Confere no LEGADO (com o pathlib do Windows) o resultado para cada forma de caminho da revisão."""
    passos = legado["caminhos_do_windows"]["steps"]
    assert passos[0]["result"] == ["Y:\\A\\250101_B"] and passos[1]["result"] == ["y:/a/b/"]
    assert passos[2]["result"] == [UNC + "\\x"]  # 2 partes: categoria; não existe no disco: fica como está
    assert passos[3]["result"][0] == "Y:00_NOVOS_NEGOCIOS\\250315_PROGRAMA_Z_MARCO"
    # O compartilhamento (1 parte, não é raiz de unidade) é tratado como CATEGORIA: lista o 1º nível.
    assert (
        UNC + "\\01_CLIENTE_A" in passos[4]["result"]
        and UNC + "\\System Volume Information" in (passos[4]["result"])
    )
    assert passos[5]["result"][0] == UNC + "\\01_CLIENTE_A\\260922_CLIENTE_A_CAMPANHA"
    assert passos[6]["result"] == ["/"] and passos[7]["result"] == ["\\"]
    registros = {record["local_path"]: record for record in passos[8]["result"]}
    resumo = {
        path: (record["folder_name"], record["p5_path"], record["lto_tape"])
        for path, record in registros.items()
    }
    assert resumo == {
        "Y:\\A\\250101_B": ("250101_B", VOLUME + "/A/250101_B", "21"),
        "y:/a/b/": ("b", VOLUME + "/a/b/", "22"),
        UNC + "\\x": ("x", "//srv/share/x", "23"),
        "Y:": ("", VOLUME, "24"),
    }
    assert registros["Y:"]["file_count"] > 0  # "Y:" mede a unidade inteira (até 4 níveis)
    eventos = legado["caminhos_do_windows"]["events"]
    cruzando = [event["args"][2] for event in eventos if event["kind"] == "progress"]
    assert "Cruzando [2/4]: " in cruzando and "Cruzando [4/4]: " in cruzando  # basename de "y:/a/b/" e "Y:"
    repetidos = legado["raiz_categoria_e_projeto_repetidos"]["steps"][0]["result"]
    caminhos = [record["local_path"] for record in repetidos]
    assert len(caminhos) == len(set(caminhos)) == 11 + 5  # "y:\\..." minúsculo não é tirado como repetido


def test_o_legado_cola_o_caminho_p5_ao_volume_quando_a_unidade_vem_sem_barra(legado: dict[str, Any]) -> None:
    """Confere no LEGADO (preservado; pendência do dono): "Y:" gera "Y:pasta\\proj" e um caminho P5 errado."""
    relato = legado["unidade_sem_barra_consulta_o_p5"]
    primeiro = relato["steps"][0]["result"][0]
    assert primeiro["local_path"] == "Y:00_NOVOS_NEGOCIOS\\250315_PROGRAMA_Z_MARCO"
    assert primeiro["p5_path"] == VOLUME + "00_NOVOS_NEGOCIOS/250315_PROGRAMA_Z_MARCO"  # sem "/" no meio
    assert primeiro["folder_name"] == "250315_PROGRAMA_Z_MARCO" and primeiro["file_count"] == 5
    lote = next(event["commands"] for event in relato["events"] if event["kind"] == "run_commands")
    assert lote[1] == "check_entry {" + VOLUME + "00_NOVOS_NEGOCIOS/250315_PROGRAMA_Z_MARCO} {}"


def _logs(legado: dict[str, Any], nome: str, nivel: str) -> list[str]:
    """Devolve as mensagens de log do legado em um nível."""
    eventos = legado[nome]["events"]
    return [event["msg"] for event in eventos if event["kind"] == "log" and event["level"] == nivel]


def test_o_legado_trata_entrada_e_disco_como_a_revisao_descreve(legado: dict[str, Any]) -> None:
    """Confere no LEGADO: saída crua no erro, aspas com espaço, separadores de linha, falhas e GB."""
    falha = legado["p5_falha_com_espacos_na_saida"]["steps"][0]["result"][0]
    assert falha["p5_status_str"] == "Erro P5: " + SAIDA_COM_ESPACOS[:25]  # sem tirar espaços nem "\\n"
    entrada = legado["entrada_com_aspas_e_separadores_de_linha"]["steps"]
    assert len(entrada[0]["result"]) == 5 + 1 and entrada[0]["result"][-1] == PROJECT
    assert entrada[1]["result"] == entrada[0]["result"][:5]
    # 5 da categoria + a categoria vazia + 3 projetos (o 4º já veio da categoria) + a que só tem arquivos.
    assert len(entrada[2]["result"]) == 5 + 1 + 3 + 1 and entrada[2]["result"][5] == "Y:\\02_VAZIA"
    oculta = legado["raiz_com_oculta_ilegivel"]
    assert [r["local_path"] for r in oculta["steps"][0]["result"]] == ["Y:\\"]
    assert _logs(legado, "raiz_com_oculta_ilegivel", "ERROR") == [
        "Erro ao listar a raiz 'Y:\\': [Errno 13] acesso negado (roteiro)"
    ]
    estranha = "raiz_com_categoria_que_falha_sem_ser_erro_de_sistema"
    assert _logs(legado, estranha, "WARNING") == [
        "Não foi possível acessar a pasta de categoria '01_CLIENTE_A': falha estranha"
    ]
    assert len(legado[estranha]["steps"][0]["result"]) == 11 - 5
    meio = legado["medicao_interrompida_no_meio"]
    assert _logs(legado, "medicao_interrompida_no_meio", "DEBUG")[-1].startswith("Erro ao calcular")
    medidos = [record["file_count"] for record in meio["steps"][0]["result"]]
    assert medidos[0] < 5 and medidos[1] == 2  # o projeto interrompido fica com a contagem parcial
    grande = legado["tamanho_em_gb_com_duas_casas"]["steps"][0]["result"][0]
    assert (grande["size_bytes"], grande["size_gb"], grande["size"]) == (BYTES_GRANDE, 0.02, "16.777.216 B")


# --- Mutações: cada regra trocada tem de fazer o cenário divergir do legado ------------------------------


def _chave_sem_minusculas(path: str) -> str:
    """Mutação: chave de caminho sem passar para minúsculas."""
    return unicodedata.normalize("NFC", path.replace("/", "\\").rstrip("\\"))


def _chave_sem_nfc(path: str) -> str:
    """Mutação: chave de caminho sem normalizar os acentos."""
    return path.replace("/", "\\").rstrip("\\").lower()


def _chave_com_pathlib(path: str) -> str:
    """Mutação: chave de caminho normalizada pelo pathlib (que junta barras dobradas)."""
    return unicodedata.normalize("NFC", str(PureWindowsPath(path)).lower())


def _pasta_sem_minusculas(path: str) -> str:
    """Mutação: chave de nome de pasta sem passar para minúsculas."""
    return unicodedata.normalize("NFC", PureWindowsPath(path.replace("/", "\\")).name.rstrip("\\"))


def _pasta_sem_nfc(path: str) -> str:
    """Mutação: chave de nome de pasta sem normalizar os acentos."""
    return PureWindowsPath(path.replace("/", "\\")).name.rstrip("\\").lower()


def _pasta_com_basename(path: str) -> str:
    """Mutação: nome de pasta por os.path.basename (o legado usa Path(...).name, que ignora "\\." e "\\")."""
    name = ntpath.basename(path.replace("/", "\\").rstrip("\\"))
    return unicodedata.normalize("NFC", name.lower())


def _tamanho_com_float(p5_size_raw: Any) -> int:
    """Mutação: aceitar tamanho com ponto ou expoente ("1e3")."""
    try:
        return int(float(p5_size_raw.split()[0])) if p5_size_raw else 0
    except Exception:
        return 0


def _data_com_float(p5_btime: Any, from_timestamp: Any) -> str:
    """Mutação: aceitar btime com casas decimais."""
    try:
        return from_timestamp(int(float(p5_btime.split()[0]))).strftime("%d/%m/%Y") if p5_btime else ""
    except Exception:
        return ""


def _tamanho_sem_olhar_o_status(
    final_archive_bytes: int, is_final_logged: bool, sheet_size: str, p5_err: Any, p5_status_str: str
) -> str:
    """Mutação: não tratar como "P5 Offline" o status que contém a palavra "erro"."""
    return ORIGINAL_ARCHIVE_SIZE_TEXT(final_archive_bytes, is_final_logged, sheet_size, p5_err, "")


def _tamanho_com_erro_so_em_minusculas(
    final_archive_bytes: int, is_final_logged: bool, sheet_size: str, p5_err: Any, p5_status_str: str
) -> str:
    """Mutação: procurar "erro" no status sem passar o texto para minúsculas."""
    text = p5_status_str if "erro" in p5_status_str else ""
    return ORIGINAL_ARCHIVE_SIZE_TEXT(final_archive_bytes, is_final_logged, sheet_size, p5_err, text)


def _logado_sem_tirar_espaco(vols_str: str, sheet_job: str) -> str:
    """Mutação: não tirar o espaço que sobra depois de trocar "(Manual)" por "Manual "."""
    if not sheet_job:
        return ORIGINAL_LOGGED_TEXT(vols_str, sheet_job)
    clean_job = records._MANUAL_PREFIX_RE.sub("Manual ", sheet_job.strip())
    return f"Logado ({records._EDGE_PARENS_RE.sub('', clean_job)})"


class _ComecaCom(tuple):  # type: ignore[type-arg]
    """Mutação: "status in (...)" passa a valer para qualquer status que COMEÇA com um dos textos."""

    def __contains__(self, item: object) -> bool:
        """Aceita "concluido parcial" como se fosse "concluido"."""
        return str(item).startswith(tuple(self))


def _valores_com_bytes_sem_arquivar(
    is_final_logged: bool, p5_date_str: str, size_bytes: int, vols_str: str, sheet_row: Any
) -> tuple[str, int, str]:
    """Mutação: usar o tamanho devolvido pelo P5 mesmo quando o item não está arquivado."""
    date, _, tape = ORIGINAL_FINAL_VALUES(is_final_logged, p5_date_str, size_bytes, vols_str, sheet_row)
    return date, max(size_bytes, 0), tape


def _registro_sem_tirar_a_barra_normal(*args: Any) -> tuple[dict[str, Any], str]:
    """Mutação: nome da pasta tirando só a barra invertida do fim (o legado tira "\\" e "/")."""
    record, rule = records.build_record(*args)
    record["folder_name"] = ntpath.basename(record["local_path"].rstrip("\\"))
    return record, rule


def _linha_sem_tirar_espaco_de_dentro_das_aspas(row: Any, columns: Any) -> tuple[str, dict[str, Any]]:
    """Mutação: não tirar os espaços que sobram depois de tirar as aspas da célula do caminho."""
    _, entry = ORIGINAL_ROW_ENTRY(row, columns)
    return str(row[columns.path]).strip().strip("'\""), entry


def _serve_sem_caminho_nan(clean_path: str, status: str) -> bool:
    """Mutação: deixar de fora do índice o caminho "nan"/"none" (o legado indexa)."""
    return clean_path.lower() not in ("nan", "none") and ORIGINAL_IS_USABLE(clean_path, status)


def _colunas_data_so_com_cinco(df_sheet: Any) -> Any:
    """Mutação: só ler a data (4ª coluna) quando a planilha tem 5 colunas ou mais."""
    columns = ORIGINAL_COLUMNS(df_sheet)
    columns.date = columns.date if len(df_sheet.columns) > 4 else None
    return columns


def _colunas_tamanho_na_ultima(df_sheet: Any) -> Any:
    """Mutação: ler o tamanho da ÚLTIMA coluna, e não da 5ª."""
    columns = ORIGINAL_COLUMNS(df_sheet)
    columns.size = list(df_sheet.columns)[-1] if len(df_sheet.columns) > 4 else None
    return columns


class _IndiceComNomeVazio(sheet_index.SheetIndex):
    """Mutação: procura pelo nome da pasta mesmo quando o nome é vazio (raiz de unidade)."""

    def lookup(self, local_path: str) -> Any:
        """Casa a raiz "Y:\\" com qualquer linha de raiz da planilha ("Z:\\")."""
        found = super().lookup(local_path)
        if found is None and not sheet_index.win_folder_key(local_path):
            return next((entry for key, entry in self.by_path.items() if key.endswith(":")), None)
        return found


def _falha_tirando_espacos(p5_paths: list[str], results: Any, stdout: str, log: Any) -> Any:
    """Mutação: guardar a saída do transporte sem os espaços das pontas."""
    return ORIGINAL_FAIL_ALL(p5_paths, results, stdout.strip(), log)


def _limpeza_sem_o_espaco_de_dentro(path_str: str) -> str:
    """Mutação: não tirar os espaços que sobram depois de tirar as aspas do caminho digitado."""
    return path_str.strip().strip("'\"")


def _arredonda_com_uma_casa(value: float, digits: int) -> float:
    """Mutação: tamanho em GB com 1 casa decimal no lugar de 2."""
    return round(value, 1)


ORIGINAL_FAIL_ALL = catalog._fail_all
ORIGINAL_FINAL_VALUES = records._final_values
ORIGINAL_ARCHIVE_SIZE_TEXT = records.archive_size_text
ORIGINAL_LOGGED_TEXT = records._sheet_logged_text
ORIGINAL_ROW_ENTRY = sheet_index._row_entry
ORIGINAL_IS_USABLE = sheet_index._is_usable
ORIGINAL_COLUMNS = sheet_index._columns
CHAVES = "chaves_minusculas_nfc_e_barras"
JOBS = "regras_de_job_e_status"

# (módulo, atributo, valor novo, cenário que tem de passar a divergir)
MUTACOES: dict[str, tuple[Any, str, Any, str]] = {
    "chave_de_caminho_sem_minusculas": (sheet_index, "win_normkey", _chave_sem_minusculas, CHAVES),
    "chave_de_caminho_sem_nfc": (sheet_index, "win_normkey", _chave_sem_nfc, CHAVES),
    "chave_de_caminho_com_pathlib": (sheet_index, "win_normkey", _chave_com_pathlib, CHAVES),
    "chave_de_pasta_sem_minusculas": (sheet_index, "win_folder_key", _pasta_sem_minusculas, CHAVES),
    "chave_de_pasta_sem_nfc": (sheet_index, "win_folder_key", _pasta_sem_nfc, CHAVES),
    "chave_de_pasta_com_basename": (sheet_index, "win_folder_key", _pasta_com_basename, CHAVES),
    "manual_sem_espacos_dentro": (
        records,
        "_MANUAL_PREFIX_RE",
        re.compile(r"^\s*\(manual\)\s*", re.IGNORECASE),
        JOBS,
    ),
    "manual_sem_tirar_o_espaco": (records, "_sheet_logged_text", _logado_sem_tirar_espaco, JOBS),
    "parenteses_so_do_lado_certo": (records, "_EDGE_PARENS_RE", re.compile(r"^[(]+|[)]+$"), JOBS),
    "parenteses_em_qualquer_lugar": (records, "_EDGE_PARENS_RE", re.compile(r"[()]+"), JOBS),
    "status_que_comeca_com_concluido": (
        records,
        "CONCLUDED_STATUSES",
        _ComecaCom(("concluido", "concluído")),
        JOBS,
    ),
    "status_que_comeca_com_logado": (records, "LOGGED_STATUS", "logado manualmente", JOBS),
    "offline_sem_olhar_o_status": (records, "archive_size_text", _tamanho_sem_olhar_o_status, JOBS),
    "offline_com_erro_so_em_minusculas": (
        records,
        "archive_size_text",
        _tamanho_com_erro_so_em_minusculas,
        JOBS,
    ),
    "nome_da_pasta_sem_tirar_a_barra": (service, "build_record", _registro_sem_tirar_a_barra_normal, JOBS),
    "aspas_com_espaco_dentro": (sheet_index, "_row_entry", _linha_sem_tirar_espaco_de_dentro_das_aspas, JOBS),
    "caminho_nan_fora_do_indice": (sheet_index, "_is_usable", _serve_sem_caminho_nan, JOBS),
    "nome_de_pasta_vazio_no_indice": (sheet_index, "SheetIndex", _IndiceComNomeVazio, JOBS),
    "data_so_com_cinco_colunas": (
        sheet_index,
        "_columns",
        _colunas_data_so_com_cinco,
        "planilha_quatro_colunas",
    ),
    "tamanho_na_ultima_coluna": (
        sheet_index,
        "_columns",
        _colunas_tamanho_na_ultima,
        "planilha_seis_colunas",
    ),
    "tamanho_do_p5_com_float": (records, "p5_size_bytes", _tamanho_com_float, "p5_numeros_quebrados"),
    "data_do_p5_com_float": (records, "p5_date_text", _data_com_float, "p5_numeros_quebrados"),
    "bytes_sem_estar_arquivado": (
        records,
        "_final_values",
        _valores_com_bytes_sem_arquivar,
        "p5_numeros_quebrados",
    ),
    "erro_do_p5_sem_espacos": (catalog, "_fail_all", _falha_tirando_espacos, "p5_falha_com_espacos_na_saida"),
    "aspas_digitadas_com_espaco_dentro": (
        resolver,
        "clean_input_path",
        _limpeza_sem_o_espaco_de_dentro,
        "entrada_com_aspas_e_separadores_de_linha",
    ),
    "gb_com_uma_casa": (stats, "round", _arredonda_com_uma_casa, "tamanho_em_gb_com_duas_casas"),
}


@pytest.mark.parametrize("nome", sorted(MUTACOES))
def test_mutacao_da_revisao_e_percebida(
    nome: str, cenarios: dict[str, Any], legado: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Trocar uma regra do app novo faz o cenário correspondente divergir do legado."""
    modulo, atributo, valor, cenario = MUTACOES[nome]
    assert not first_difference(legado[cenario], run_new_scan(cenarios[cenario]).result)
    monkeypatch.setattr(modulo, atributo, valor, raising=False)  # "round" não existe no módulo: é criado
    difference = first_difference(legado[cenario], run_new_scan(cenarios[cenario]).result)
    assert difference, f"a mutação {nome!r} não foi percebida pelo cenário {cenario!r}"

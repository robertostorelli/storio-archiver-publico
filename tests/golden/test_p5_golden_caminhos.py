"""Golden do P5, caminhos: convert_path e o lote da submissão, byte a byte, para caminhos difíceis."""

from __future__ import annotations

import unicodedata
from pathlib import Path
from typing import Any

import pytest

from .p5_support import (
    REMOVE,
    call,
    compare,
    events_of,
    local_config,
    ref,
    run_legacy,
    scenario,
    ssh_config,
    step_results,
)

PLAN = "10002"
CLIENT = "localhost"
ACENTOS = "Y:\\01_PRODUÇÃO\\Ação Média – Çedilha é ñ"

# Caminhos como chegam da planilha ou da varredura (Windows) e alguns já no formato do P5.
CAMINHOS: dict[str, str] = {
    "simples": "Y:\\01_CLIENTE\\260922_PROJETO",
    "com_espacos": "Y:\\01 CLIENTE\\260922  PROJETO  FINAL ",
    "acento_nfc": unicodedata.normalize("NFC", ACENTOS),
    "acento_nfd": unicodedata.normalize("NFD", ACENTOS),
    "acento_latin1": "Y:\\Produção\\Ação Média",
    "acento_latin1_nfd": unicodedata.normalize("NFD", "Y:\\Produção\\Ação Média"),
    "chave_abre_sem_fechar": "Y:\\pasta{aberta\\final{",
    "chave_fecha_sem_abrir": "Y:\\pasta}fechada\\final}",
    "chaves_balanceadas": "Y:\\{pasta}\\{a}{b}",
    "chaves_invertidas": "Y:\\}pasta{",
    "colchetes_e_cifrao": "Y:\\[2026] $projeto\\[exec pwd]",
    "ponto_e_virgula_e_barra_vertical": "Y:\\a;b|c\\d;e|f",
    "aspas": 'Y:\\pasta "citada"\\final "x"',
    "barra_invertida_dupla": "Y:\\\\a\\\\\\b",
    "todos_os_simbolos": 'Y:\\a{b}c[d]e$f;g|h\\i"j',
    "barra_final_invertida": "Y:\\pasta\\final\\",
    "barra_final_normal": "Y:/pasta/final/",
    "so_a_unidade": "Y:",
    "unidade_com_barra": "Y:\\",
    "unidade_minuscula": "y:\\x",
    "unidade_com_barra_normal": "Y:/x",
    "unidade_sem_barra": "Y:x\\y",
    "duas_letras_nao_e_unidade": "YY:\\x",
    "numero_nao_e_unidade": "1:\\x",
    "unc": "\\\\servidor\\compartilhamento\\pasta final",
    "unc_com_barra_normal": "//servidor/compartilhamento/pasta",
    "ja_no_formato_do_p5": "/Volumes/acervo/01_CLIENTE/260922_PROJETO",
    "outro_volume": "/Volumes/outro volume/pasta",
    "relativo": "pasta\\sub pasta",
    "relativo_com_ponto": ".\\pasta\\..\\outra",
    "so_o_nome": "pasta",
    "vazio": "",
    "espacos_nas_pontas": "  Y:\\pasta  ",
    "quebra_de_linha_corta_o_resto": "Y:\\antes\ndepois\\final",
    "tabulacao": "Y:\\com\ttab",
    "dois_pontos_no_meio": "Y:\\hora 10:30\\pasta",
}
ENCODINGS = ("cp1252", "utf-8")


def _encodable(text: str, encoding: str) -> bool:
    """Diz se o texto cabe no encoding (quando não cabe, o lote local nem chega a ser enviado)."""
    try:
        text.encode(encoding)
    except UnicodeEncodeError:
        return False
    return True


def _steps(local_path: str) -> list[dict[str, Any]]:
    """Converte o caminho e submete o resultado da conversão (resolvido em cada lado)."""
    return [call("convert_path", local_path), call("archive_folder", PLAN, CLIENT, ref(0))]


def _build_cases() -> dict[str, dict[str, Any]]:
    """Monta cada caminho em modo local (cp1252 e utf-8) e por SSH, mais as variações do volume."""
    cases: dict[str, dict[str, Any]] = {}
    for name, local_path in CAMINHOS.items():
        for encoding in ENCODINGS:
            responses = ["% 12345\n"] if _encodable(local_path, encoding) else []
            cases[f"{name}__local_{encoding}"] = scenario(
                _steps(local_path), responses, locale_encoding=encoding
            )
        cases[f"{name}__ssh"] = scenario(_steps(local_path), ["% 12345\n"], ssh_config())
    convert = [call("convert_path", path) for path in ("Y:\\a\\b", "y:", "/Volumes/x/a", "a\\b", "")]
    cases["volume_com_barra_final"] = scenario(convert, [], local_config(volume="/Volumes/acervo/"))
    cases["volume_com_varias_barras_finais"] = scenario(
        convert, [], local_config(volume="/Volumes/acervo///")
    )
    cases["volume_vazio"] = scenario(convert, [], local_config(volume=""))
    cases["volume_so_barra"] = scenario(convert, [], local_config(volume="/"))
    cases["volume_ausente_usa_o_padrao"] = scenario(convert, [], local_config(volume=REMOVE))
    cases["volume_com_espaco_e_acento"] = scenario(
        convert, [], local_config(volume="/Volumes/Acervo São Paulo")
    )
    cases["volume_nulo_so_quebra_com_unidade"] = scenario(convert, [], local_config(volume=None))
    cases["conversao_em_simulacao"] = scenario(convert, [], dry_run=True)
    return cases


CASOS = _build_cases()


@pytest.fixture(scope="module")
def legado(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """Roda todos os cenários deste arquivo no legado, uma vez, em um subprocesso isolado."""
    base: Path = tmp_path_factory.mktemp("p5_caminhos")
    return run_legacy(base, CASOS)


@pytest.mark.parametrize("nome", sorted(CASOS))
def test_caminho_igual_ao_legado(nome: str, legado: dict[str, Any]) -> None:
    """Conversão, lote da submissão (texto e bytes), retorno e logs iguais ao legado."""
    run = compare(legado, nome, CASOS[nome])
    assert run.result["responses_used"] == len(CASOS[nome]["responses"])


def _converted(legado: dict[str, Any], name: str) -> str:
    """Devolve o caminho convertido pelo LEGADO para o caminho de nome dado."""
    return step_results(legado["results"][f"{name}__ssh"])[0]


def _sent(legado: dict[str, Any], name: str) -> list[str]:
    """Devolve as linhas do stdin que o LEGADO enviou por SSH para o caminho de nome dado."""
    (write,) = events_of(legado["results"][f"{name}__ssh"], "ssh.write")
    return write["data"].split("\n")


def test_conversao_de_unidade_para_volume(legado: dict[str, Any]) -> None:
    """Letra de unidade (uma só, maiúscula ou minúscula) vira o volume; o resto só troca as barras."""
    assert _converted(legado, "simples") == "/Volumes/acervo/01_CLIENTE/260922_PROJETO"
    assert _converted(legado, "so_a_unidade") == "/Volumes/acervo"
    assert _converted(legado, "unidade_com_barra") == "/Volumes/acervo/"
    assert _converted(legado, "unidade_minuscula") == "/Volumes/acervo/x"
    assert _converted(legado, "unidade_com_barra_normal") == "/Volumes/acervo/x"
    assert _converted(legado, "unidade_sem_barra") == "/Volumes/acervox/y"
    assert _converted(legado, "barra_final_invertida") == "/Volumes/acervo/pasta/final/"
    assert _converted(legado, "duas_letras_nao_e_unidade") == "YY:/x"
    assert _converted(legado, "numero_nao_e_unidade") == "1:/x"
    assert _converted(legado, "unc") == "//servidor/compartilhamento/pasta final"
    assert _converted(legado, "relativo") == "pasta/sub pasta"
    assert _converted(legado, "vazio") == ""
    assert _converted(legado, "espacos_nas_pontas") == "  Y:/pasta  "
    assert _converted(legado, "acento_nfd") == CAMINHOS["acento_nfd"].replace(
        "Y:", "/Volumes/acervo"
    ).replace("\\", "/")


def test_quebra_de_linha_corta_o_caminho_convertido(legado: dict[str, Any]) -> None:
    """Preservado: a expressão do legado para na quebra de linha e o resto do caminho se perde."""
    assert _converted(legado, "quebra_de_linha_corta_o_resto") == "/Volumes/acervo/antes"


def test_caminho_entre_chaves_sem_escape(legado: dict[str, Any]) -> None:
    """Preservado: o caminho vai cru entre chaves ({...}); chave desbalanceada segue como está."""
    assert _sent(legado, "com_espacos")[2] == "set src {/Volumes/acervo/01 CLIENTE/260922  PROJETO  FINAL }"
    assert _sent(legado, "chave_abre_sem_fechar")[2] == "set src {/Volumes/acervo/pasta{aberta/final{}"
    assert _sent(legado, "chave_fecha_sem_abrir")[2] == "set src {/Volumes/acervo/pasta}fechada/final}}"
    assert _sent(legado, "colchetes_e_cifrao")[2] == "set src {/Volumes/acervo/[2026] $projeto/[exec pwd]}"
    assert _sent(legado, "todos_os_simbolos")[2] == 'set src {/Volumes/acervo/a{b}c[d]e$f;g|h/i"j}'
    assert _sent(legado, "todos_os_simbolos")[7] == 'catch {ArchiveSelection $sel describe {CLI - i"j}}'
    assert _sent(legado, "barra_final_normal")[7] == "catch {ArchiveSelection $sel describe {CLI - final}}"
    assert _sent(legado, "so_a_unidade")[7] == "catch {ArchiveSelection $sel describe {CLI - acervo}}"


def test_nfc_e_nfd_seguem_como_vieram(legado: dict[str, Any]) -> None:
    """NFC e NFD não são normalizados: os bytes enviados por SSH são os do texto recebido."""
    for name in ("acento_nfc", "acento_nfd"):
        (write,) = events_of(legado["results"][f"{name}__ssh"], "ssh.write")
        expected = CAMINHOS[name].replace("Y:", "/Volumes/acervo").replace("\\", "/")
        assert bytes.fromhex(write["hex"]).decode("utf-8").split("\n")[2] == "set src {" + expected + "}"
    assert CAMINHOS["acento_nfc"] != CAMINHOS["acento_nfd"]


def test_nfd_no_modo_local_cp1252_nao_chega_ao_nsdchat(legado: dict[str, Any]) -> None:
    """Preservado: em cp1252 o acento decomposto (NFD) derruba o lote local antes do envio."""
    result = legado["results"]["acento_latin1_nfd__local_cp1252"]
    ok, message = step_results(result)[1]
    assert ok is False and message.startswith("Falha na comunicação com o nsdchat: 'charmap' codec")
    assert step_results(legado["results"]["acento_latin1__local_cp1252"])[1] == [True, "12345"]
    assert step_results(legado["results"]["acento_latin1_nfd__local_utf-8"])[1] == [True, "12345"]

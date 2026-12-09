"""Golden do P5, transporte local: argv, bytes do stdin e respostas do nsdchat IGUAIS no legado e no novo."""

from __future__ import annotations

import unicodedata
from pathlib import Path
from typing import Any

import pytest

from .p5_support import (
    P5_IP,
    P5_PASSWORD,
    REMOVE,
    call,
    compare,
    events_of,
    local_config,
    run_legacy,
    scenario,
    step_results,
)

CONN = [call("check_connection")]
ADDR = ["% 203.0.113.9\n% \n"]
WIN_DEFAULT_2 = r"C:\Program Files\ARCHIWARE\P5\bin\nsdchat.exe"
CONFIGURED = r"D:\aw\nsdchat.exe"
FROM_ENV = "/opt/aw/bin/nsdchat"
ACENTO_NFC = unicodedata.normalize("NFC", "set src {/Volumes/acervo/Produção/Ação Média}")
ACENTO_NFD = unicodedata.normalize("NFD", ACENTO_NFC)
AWSOCK = f"awsock://operador:{P5_PASSWORD}@{P5_IP}"


def _raw(*commands: Any) -> list[dict[str, Any]]:
    """Monta o passo que envia um lote qualquer por run_commands."""
    return [call("run_commands", list(commands))]


CASOS: dict[str, dict[str, Any]] = {
    # "-s awsock://usuário:senha@ip" só quando há ip, usuário e senha e o ip não é local (comparação exata).
    "ip_localhost_sem_awsock": scenario(CONN, ADDR, local_config(ip="localhost")),
    "ip_127_sem_awsock": scenario(CONN, ADDR, local_config(ip="127.0.0.1")),
    "ip_outro_com_awsock": scenario(CONN, ADDR, local_config()),
    "ip_localhost_maiusculo_ganha_awsock": scenario(CONN, ADDR, local_config(ip="LOCALHOST")),
    "ip_vazio_sem_awsock": scenario(CONN, ADDR, local_config(ip="")),
    "ip_ausente_sem_awsock": scenario(CONN, ADDR, local_config(ip=REMOVE)),
    "usuario_vazio_sem_awsock": scenario(CONN, ADDR, local_config(user="")),
    "senha_vazia_sem_awsock": scenario(CONN, ADDR, local_config(password="")),
    "senha_ausente_sem_awsock": scenario(CONN, ADDR, local_config(password=REMOVE)),
    "config_vazio": scenario(CONN, ADDR, {}),
    "senha_com_simbolos_vai_crua_no_argv": scenario(CONN, ADDR, local_config(password="p@ss:w%rd /x")),
    "use_ssh_vazio_e_local": scenario(CONN, ADDR, local_config(use_ssh="")),
    # Descoberta do nsdchat: config -> ambiente -> caminhos padrão -> "nsdchat".
    "nsdchat_do_config": scenario(CONN, ADDR, local_config(nsdchat_path=CONFIGURED), existing=[CONFIGURED]),
    "nsdchat_do_config_inexistente_cai_no_ambiente": scenario(
        CONN, ADDR, local_config(nsdchat_path=CONFIGURED), env={"NSDCHAT_PATH": FROM_ENV}, existing=[FROM_ENV]
    ),
    "nsdchat_do_ambiente_inexistente_cai_no_padrao": scenario(
        CONN, ADDR, env={"NSDCHAT_PATH": FROM_ENV}, existing=[WIN_DEFAULT_2]
    ),
    "nsdchat_padrao_unix": scenario(CONN, ADDR, os_name="posix", existing=["/usr/local/bin/nsdchat"]),
    "nsdchat_unix_nao_encontrado": scenario(CONN, ADDR, os_name="posix", existing=[WIN_DEFAULT_2]),
    "nsdchat_ausente_no_config": scenario(CONN, ADDR, local_config(nsdchat_path=REMOVE)),
    # Falhas do processo: código de saída diferente de zero e exceções do subprocess.
    "saida_2_com_stderr": scenario(CONN, [{"stdout": "parcial", "stderr": "nsdchat: no route\n", "exit": 2}]),
    "saida_1_sem_stderr_usa_stdout": scenario(CONN, [{"stdout": "erro no stdout\n", "exit": 1}]),
    "saida_1_sem_nada": scenario(CONN, [{"exit": 1}]),
    "executavel_inexistente": scenario(CONN, [{"raise": "FileNotFoundError: [WinError 2] não encontrado"}]),
    "sem_permissao": scenario(CONN, [{"raise": "PermissionError: [WinError 5] acesso negado"}]),
    "falha_depois_funciona": scenario(CONN * 2, [{"raise": "OSError: caiu"}, *ADDR]),
    # Bytes do stdin: "\n".join(comandos) + "\nexit\n", no encoding do sistema.
    "lote_vazio": scenario(_raw(), [""]),
    "lote_com_um_comando": scenario(_raw("srvinfo address"), ["203.0.113.9\n"]),
    "lote_com_quebra_de_linha_e_crlf": scenario(_raw("a\nb", "c\r\nd", ""), ["% a\r\n% \r\n%\r\nfim\r\n"]),
    "lote_com_simbolos_tcl": scenario(_raw('set s {a[b]$c;d|e\\f"g}', "set t {x{y}", "set u }z{"), ["%"]),
    "lote_com_item_que_nao_e_texto": scenario(_raw("a", 7)),
    "acento_nfc_em_cp1252": scenario(_raw(ACENTO_NFC), ["ok\n"]),
    "acento_nfd_nao_cabe_em_cp1252": scenario(_raw(ACENTO_NFD)),
    "acento_nfd_em_utf8": scenario(_raw(ACENTO_NFD), ["ok\n"], locale_encoding="utf-8"),
    "acento_nfc_em_utf8": scenario(_raw(ACENTO_NFC), ["ok\n"], locale_encoding="utf-8"),
    "acento_nfc_em_cp850": scenario(_raw(ACENTO_NFC), ["ok\n"], locale_encoding="cp850"),
    # Limpeza da saída (_clean_tcl_output) e registro no rastreador.
    "saida_vazia": scenario(_raw("x"), [""]),
    "saida_so_prompt": scenario(_raw("x"), ["%"]),
    "saida_so_prompts_e_espacos": scenario(_raw("x"), ["  % \n%\n % \n"]),
    "saida_prompt_colado_e_duplo": scenario(_raw("x"), ["%valor\n%% dois\n% % tres\n  texto % meio  \n"]),
    "saida_com_linhas_vazias_no_meio": scenario(_raw("x"), ["a\n\n\nb\n\n"]),
    "dois_lotes_seguidos": scenario(_raw("a") + _raw("b"), ["um\n", "dois\n"]),
}


@pytest.fixture(scope="module")
def legado(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """Roda todos os cenários deste arquivo no legado, uma vez, em um subprocesso isolado."""
    base: Path = tmp_path_factory.mktemp("p5_local")
    return run_legacy(base, CASOS)


@pytest.mark.parametrize("nome", sorted(CASOS))
def test_local_igual_ao_legado(nome: str, legado: dict[str, Any]) -> None:
    """Chamadas ao subprocess, bytes do stdin, retornos, estados, rastreador, esperas e logs iguais."""
    run = compare(legado, nome, CASOS[nome])
    assert run.result["responses_used"] == len(CASOS[nome]["responses"])


def _argv(legado: dict[str, Any], nome: str) -> list[str]:
    """Devolve o argv da única chamada ao nsdchat que o LEGADO fez no cenário."""
    (event,) = events_of(legado["results"][nome], "local.run")
    return event["argv"]


def test_awsock_so_entra_fora_do_localhost(legado: dict[str, Any]) -> None:
    """O "-s awsock://..." aparece nas mesmas condições do legado (e a comparação do ip é exata)."""
    for nome in ("ip_localhost_sem_awsock", "ip_127_sem_awsock", "ip_vazio_sem_awsock", "config_vazio"):
        assert _argv(legado, nome) == ["nsdchat"], nome
    for nome in ("usuario_vazio_sem_awsock", "senha_vazia_sem_awsock", "senha_ausente_sem_awsock"):
        assert _argv(legado, nome) == ["nsdchat"], nome
    assert _argv(legado, "ip_outro_com_awsock") == ["nsdchat", "-s", AWSOCK]
    upper = f"awsock://operador:{P5_PASSWORD}@LOCALHOST"
    assert _argv(legado, "ip_localhost_maiusculo_ganha_awsock") == ["nsdchat", "-s", upper]
    symbols = f"awsock://operador:p@ss:w%rd /x@{P5_IP}"
    assert _argv(legado, "senha_com_simbolos_vai_crua_no_argv") == ["nsdchat", "-s", symbols]


def test_stdin_e_os_comandos_mais_exit(legado: dict[str, Any]) -> None:
    """O stdin é "\\n".join(comandos) + "\\nexit\\n", inclusive com lote vazio e com CRLF dentro."""
    (vazio,) = events_of(legado["results"]["lote_vazio"], "local.run")
    assert vazio["stdin"] == "\nexit\n" and vazio["stdin_hex"] == b"\nexit\n".hex()
    (quebras,) = events_of(legado["results"]["lote_com_quebra_de_linha_e_crlf"], "local.run")
    assert quebras["stdin"] == "a\nb\nc\r\nd\n\nexit\n"
    (nfc,) = events_of(legado["results"]["acento_nfc_em_cp1252"], "local.run")
    assert nfc["stdin_hex"] == (ACENTO_NFC + "\nexit\n").encode("cp1252").hex()
    (nfd,) = events_of(legado["results"]["acento_nfd_em_utf8"], "local.run")
    assert nfd["stdin_hex"] == (ACENTO_NFD + "\nexit\n").encode("utf-8").hex()


def test_nfd_em_cp1252_falha_como_no_legado(legado: dict[str, Any]) -> None:
    """Preservado: acento decomposto (NFD) não cabe na página ANSI e o lote local falha sem ser enviado."""
    result = legado["results"]["acento_nfd_nao_cabe_em_cp1252"]
    (success, message) = step_results(result)[0]
    assert success is False and "codec can't encode" in message
    assert result["responses_used"] == 0


def test_nsdchat_escolhido_como_no_legado(legado: dict[str, Any]) -> None:
    """O executável vem do config, depois do ambiente, depois dos caminhos padrão e por fim do PATH."""
    results = legado["results"]
    assert results["nsdchat_do_config"]["nsdchat_path"] == CONFIGURED
    assert results["nsdchat_do_config_inexistente_cai_no_ambiente"]["nsdchat_path"] == FROM_ENV
    assert results["nsdchat_do_ambiente_inexistente_cai_no_padrao"]["nsdchat_path"] == WIN_DEFAULT_2
    assert results["nsdchat_padrao_unix"]["nsdchat_path"] == "/usr/local/bin/nsdchat"
    assert results["nsdchat_unix_nao_encontrado"]["nsdchat_path"] == "nsdchat"

"""Golden do P5, transporte SSH: connect/exec/close, "id -u", chaves, timeouts e bytes IGUAIS ao legado."""

from __future__ import annotations

import unicodedata
from pathlib import Path
from typing import Any

import pytest

from .p5_support import (
    KEY_FILE,
    P5_PASSWORD,
    REMOVE,
    SSH_HOST,
    SSH_PASSWORD,
    call,
    compare,
    events_of,
    run_legacy,
    scenario,
    ssh_config,
    step_results,
)

CONN = [call("check_connection")]
ADDR = "% 203.0.113.9\n% \n"
NSDCHAT = "/usr/local/aw/bin/nsdchat"
AWSOCK = f" -s awsock://operador:{P5_PASSWORD}@127.0.0.1"
WITH_KEY = ssh_config(ssh_key_path=KEY_FILE)
ALL_FAIL = {"keys": {}}
NFD = unicodedata.normalize("NFD", "set src {/Volumes/acervo/Produção/Ação}")


def _key_case(keys: dict[str, str], steps: list[dict[str, Any]] = CONN) -> dict[str, Any]:
    """Monta um cenário com arquivo de chave existente e o resultado de cada tipo de chave."""
    used = [ADDR] * len(steps) if "ok" in keys.values() else []
    return scenario(steps, used, WITH_KEY, existing=[KEY_FILE], ssh={"keys": keys})


def _fail_at(stage: str) -> dict[str, Any]:
    """Monta um cenário em que a etapa dada do exec levanta e a chamada seguinte reconecta."""
    broken = {"stdout": ADDR, "raise": "OSError: conexão caiu", "raise_at": stage}
    return scenario(CONN * 2, [broken, ADDR], ssh_config())


CASOS: dict[str, dict[str, Any]] = {
    # Autenticação: senha, chave (ordem RSA -> Ed25519 -> ECDSA -> DSS) e padrões encadeados com "or".
    "senha": scenario(CONN, [ADDR], ssh_config()),
    "chave_rsa": _key_case({"RSAKey": "ok"}),
    "chave_ed25519_depois_de_rsa_falhar": _key_case({"Ed25519Key": "ok"}),
    "chave_ecdsa_e_a_terceira": _key_case({"ECDSAKey": "ok"}),
    "chave_dss_e_a_ultima": _key_case({"DSSKey": "ok"}),
    "nenhum_tipo_de_chave_serve": _key_case({}),
    "nenhum_tipo_de_chave_serve_duas_vezes": _key_case({}, CONN * 2),
    "arquivo_de_chave_inexistente_segue_sem_chave": scenario(CONN, [ADDR], WITH_KEY),
    "chave_ausente_no_config": scenario(CONN, [ADDR], ssh_config(ssh_key_path=REMOVE)),
    "padroes_vem_do_p5": scenario(
        CONN, [ADDR], ssh_config(ssh_host="", ssh_port="", ssh_user="", ssh_password="")
    ),
    "padroes_embutidos": scenario(CONN, [ADDR], {"use_ssh": True}),
    "porta_em_texto": scenario(CONN, [ADDR], ssh_config(ssh_port="2222")),
    "porta_invalida": scenario(CONN * 2, [], ssh_config(ssh_port="vinte e dois")),
    "porta_zero_vira_22": scenario(CONN, [ADDR], ssh_config(ssh_port=0)),
    # Root: pelo nome (sem "id -u") ou pelo UID devolvido pelo "id -u" de cada conexão nova.
    "usuario_root_nao_roda_id_u": scenario(CONN, [ADDR], ssh_config(ssh_user="root")),
    "usuario_root_com_espacos_e_maiusculas": scenario(CONN, [ADDR], ssh_config(ssh_user="  ROOT ")),
    "usuario_comum_com_uid_zero": scenario(CONN, [ADDR], ssh_config(), ssh={"id_u": ["0\n"]}),
    "usuario_comum_uid_501": scenario(CONN, [ADDR], ssh_config(), ssh={"id_u": ["501\n"]}),
    "id_u_falha": scenario(CONN, [ADDR], ssh_config(), ssh={"id_u": ["raise OSError: canal recusado"]}),
    "id_u_zero_zero_nao_e_root": scenario(CONN, [ADDR], ssh_config(), ssh={"id_u": ["00\n"]}),
    "id_u_zero_com_espacos_e_root": scenario(CONN, [ADDR], ssh_config(), ssh={"id_u": ["  0 \r\n"]}),
    "id_u_com_texto_nao_e_root": scenario(CONN, [ADDR], ssh_config(), ssh={"id_u": ["0 (root)\n"]}),
    "id_u_vazio": scenario(CONN, [ADDR], ssh_config(), ssh={"id_u": [""]}),
    "sudo_ligado_so_avisa": scenario(CONN, [ADDR], ssh_config(ssh_use_sudo=True)),
    "sudo_ligado_com_root": scenario(CONN, [ADDR], ssh_config(ssh_use_sudo=True, ssh_user="root")),
    # Comando remoto: caminho do nsdchat por .get(chave, padrão) e "-s awsock://...@127.0.0.1".
    "awsock_ligado": scenario(CONN, [ADDR], ssh_config(ssh_use_awsock=True)),
    "awsock_desligado": scenario(CONN, [ADDR], ssh_config(ssh_use_awsock=False)),
    "awsock_ausente_vale_ligado": scenario(CONN, [ADDR], ssh_config(ssh_use_awsock=REMOVE)),
    "awsock_vazio_vale_desligado": scenario(CONN, [ADDR], ssh_config(ssh_use_awsock="")),
    "awsock_sem_usuario_p5": scenario(CONN, [ADDR], ssh_config(user="")),
    "awsock_sem_senha_p5": scenario(CONN, [ADDR], ssh_config(password="")),
    "nsdchat_remoto_ausente_usa_padrao": scenario(CONN, [ADDR], ssh_config(ssh_nsdchat_path=REMOVE)),
    "nsdchat_remoto_vazio_fica_vazio": scenario(CONN, [ADDR], ssh_config(ssh_nsdchat_path="")),
    "nsdchat_remoto_vazio_sem_awsock": scenario(
        CONN, [ADDR], ssh_config(ssh_nsdchat_path="", ssh_use_awsock=False)
    ),
    "nsdchat_remoto_com_espaco": scenario(CONN, [ADDR], ssh_config(ssh_nsdchat_path="/opt/aw p5/nsdchat")),
    "nsdchat_remoto_nulo_quebra_no_awsock": scenario(CONN, [], ssh_config(ssh_nsdchat_path=None)),
    "senha_p5_com_simbolos": scenario(CONN, [ADDR], ssh_config(password="p@ss:w%rd $x")),
    # Reuso do cliente enquanto o transporte está ativo e reconexão quando ele cai.
    "reuso_em_tres_lotes": scenario(CONN * 3, [ADDR] * 3, ssh_config()),
    "transporte_inativo_reconecta": scenario(
        CONN * 3, [ADDR] * 3, ssh_config(), ssh={"transports": ["inactive", "active"]}
    ),
    "transporte_nulo_reconecta": scenario(CONN * 2, [ADDR] * 2, ssh_config(), ssh={"transports": ["none"]}),
    "get_transport_levanta_reconecta": scenario(
        CONN * 2, [ADDR] * 2, ssh_config(), ssh={"transports": ["RuntimeError: sessão perdida"]}
    ),
    "reconexao_com_close_falhando": scenario(
        CONN * 2, [ADDR] * 2, ssh_config(), ssh={"transports": ["inactive"], "close_raises": True}
    ),
    "connect_falha_e_depois_funciona": scenario(
        CONN * 2, [ADDR], ssh_config(), ssh={"connects": ["TimeoutError: timed out"]}
    ),
    "connect_falha_sempre": scenario(
        CONN * 2, [], ssh_config(), ssh={"connects": ["OSError: recusado", "OSError: recusado"]}
    ),
    # Exceção em cada etapa do exec: fecha o cliente, devolve "Erro SSH: ..." e a próxima chamada reconecta.
    "excecao_no_exec": _fail_at("exec"),
    "excecao_no_write": _fail_at("write"),
    "excecao_ao_ler_stdout": _fail_at("read_stdout"),
    "excecao_ao_ler_stderr": _fail_at("read_stderr"),
    "excecao_no_codigo_de_saida": _fail_at("exit"),
    "excecao_com_close_falhando": scenario(
        CONN * 2, [{"raise": "OSError: caiu"}, ADDR], ssh_config(), ssh={"close_raises": True}
    ),
    # Código de saída e decodificação (UTF-8 com errors="replace").
    "saida_3_com_stderr": scenario(
        CONN, [{"stdout": "parcial\n", "stderr": " nsdchat: falhou \n", "exit": 3}]
    ),
    "saida_1_sem_stderr_usa_stdout": scenario(CONN, [{"stdout": "  só stdout  \n", "exit": 1}]),
    "saida_1_sem_nada": scenario(CONN, [{"exit": 1}]),
    "saida_0_com_stderr_e_sucesso": scenario(CONN, [{"stdout": ADDR, "stderr": "aviso " * 60}]),
    "bytes_invalidos_viram_substituto": scenario(
        CONN, [{"stdout_hex": "ff3230332e302e3131332e390a", "stderr_hex": "fe"}]
    ),
    "stdout_latin1_vira_substituto": scenario(CONN, [{"stdout_hex": "5072e96469610a"}]),
    # Bytes do stdin por SSH (sempre UTF-8, como o paramiko envia um str).
    "stdin_nfd_em_utf8": scenario([call("run_commands", [NFD, 'set s {a[b]$c;d|e\\f"g}'])], ["ok\n"]),
    "stdin_lote_vazio": scenario([call("run_commands", [])], [""]),
    # use_ssh é testado pela verdade do valor: qualquer valor não vazio liga o SSH (até o texto "false").
    "use_ssh_numero_um": scenario(CONN, [ADDR], ssh_config()),
    "use_ssh_texto_false_liga_o_ssh": scenario(CONN, [ADDR], ssh_config()),
    # Encerramento.
    "close_sem_conexao": scenario([call("close")], [], ssh_config()),
    "close_depois_de_conectar": scenario([*CONN, call("close"), call("close")], [ADDR], ssh_config()),
    "close_que_falha_nao_registra": scenario(
        [*CONN, call("close")], [ADDR], ssh_config(), ssh={"close_raises": True}
    ),
    "close_e_nova_conexao": scenario([*CONN, call("close"), *CONN], [ADDR] * 2, ssh_config()),
}
# Os cenários montados sem configuração explícita rodam em SSH com a configuração base.
for _case in CASOS.values():
    _case["config"]["use_ssh"] = True
CASOS["use_ssh_numero_um"]["config"]["use_ssh"] = 1
CASOS["use_ssh_texto_false_liga_o_ssh"]["config"]["use_ssh"] = "false"


@pytest.fixture(scope="module")
def legado(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """Roda todos os cenários deste arquivo no legado, uma vez, em um subprocesso isolado."""
    base: Path = tmp_path_factory.mktemp("p5_ssh")
    return run_legacy(base, CASOS)


@pytest.mark.parametrize("nome", sorted(CASOS))
def test_ssh_igual_ao_legado(nome: str, legado: dict[str, Any]) -> None:
    """Sequência connect/exec/close, comandos, bytes, timeouts, estados, rastreador e logs iguais."""
    run = compare(legado, nome, CASOS[nome])
    assert run.result["responses_used"] == len(CASOS[nome]["responses"])
    assert not events_of(run.result, "local.run"), "cenário de SSH não pode chamar o nsdchat local"


def _kinds(legado: dict[str, Any], nome: str) -> list[str]:
    """Devolve, na ordem, os tipos dos eventos de SSH que o LEGADO gerou no cenário."""
    return [event["kind"] for event in events_of(legado["results"][nome], "ssh.")]


def _execs(legado: dict[str, Any], nome: str) -> list[tuple[int, str, dict[str, Any]]]:
    """Devolve (cliente, comando, kwargs) de cada exec_command que o LEGADO fez no cenário."""
    events = events_of(legado["results"][nome], "ssh.exec")
    return [(event["client"], event["command"], event["kwargs"]) for event in events]


def test_sequencia_de_uma_conexao_com_senha(legado: dict[str, Any]) -> None:
    """Conexão nova: política, connect com timeout 15, "id -u" e o nsdchat com timeout 30 (duas vezes)."""
    result = legado["results"]["senha"]
    (connect,) = events_of(result, "ssh.connect")
    assert connect["kwargs"] == {
        "hostname": SSH_HOST,
        "port": 22,
        "username": "suporte",
        "password": SSH_PASSWORD,
        "pkey": None,
        "timeout": 15,
    }
    assert _execs(legado, "senha") == [(1, "id -u", {}), (1, NSDCHAT + AWSOCK, {"timeout": 30})]
    timeouts = [(event["stream"], event["timeout"]) for event in events_of(result, "ssh.settimeout")]
    assert timeouts == [("stdout", 30), ("stderr", 30)]
    assert _kinds(legado, "senha") == [
        "ssh.new",
        "ssh.policy",
        "ssh.connect",
        "ssh.exec",
        "ssh.read",
        "ssh.exec",
        "ssh.write",
        "ssh.flush",
        "ssh.settimeout",
        "ssh.settimeout",
        "ssh.read",
        "ssh.read",
        "ssh.recv_exit_status",
    ]


def test_ordem_dos_tipos_de_chave(legado: dict[str, Any]) -> None:
    """As tentativas seguem RSA -> Ed25519 -> ECDSA -> DSS e param na primeira que lê o arquivo."""
    order = ["RSAKey", "Ed25519Key", "ECDSAKey", "DSSKey"]
    for nome, expected in (
        ("chave_rsa", order[:1]),
        ("chave_ed25519_depois_de_rsa_falhar", order[:2]),
        ("chave_ecdsa_e_a_terceira", order[:3]),
        ("chave_dss_e_a_ultima", order),
        ("nenhum_tipo_de_chave_serve", order),
    ):
        tried = [event["cls"] for event in events_of(legado["results"][nome], "ssh.key")]
        assert tried == expected, nome
    (key,) = events_of(legado["results"]["chave_rsa"], "ssh.key")
    assert key["path"] == KEY_FILE and key["password"] == SSH_PASSWORD
    failed = step_results(legado["results"]["nenhum_tipo_de_chave_serve"])
    assert failed == [False]
    assert not events_of(legado["results"]["nenhum_tipo_de_chave_serve"], "ssh.connect")


def test_id_u_a_cada_conexao_nova_e_reuso_do_cliente(legado: dict[str, Any]) -> None:
    """Um cliente serve vários lotes; depois de cair, o cliente novo roda "id -u" de novo."""
    reuse = _execs(legado, "reuso_em_tres_lotes")
    assert [client for client, _, _ in reuse] == [1, 1, 1, 1]
    assert [command for _, command, _ in reuse].count("id -u") == 1
    broken = _execs(legado, "excecao_ao_ler_stdout")
    assert [(client, command == "id -u") for client, command, _ in broken] == [
        (1, True),
        (1, False),
        (2, True),
        (2, False),
    ]
    assert _kinds(legado, "excecao_ao_ler_stdout").count("ssh.close") == 1
    assert not [c for _, c, _ in _execs(legado, "usuario_root_nao_roda_id_u") if c == "id -u"]


def test_comando_remoto_nas_mesmas_condicoes(legado: dict[str, Any]) -> None:
    """O comando do exec_command: caminho do nsdchat e awsock em 127.0.0.1 só com usuário, senha e flag."""
    commands = {nome: _execs(legado, nome)[-1][1] for nome in CASOS if _execs(legado, nome)}
    assert commands["awsock_ligado"] == NSDCHAT + AWSOCK
    assert commands["awsock_ausente_vale_ligado"] == NSDCHAT + AWSOCK
    assert commands["awsock_desligado"] == NSDCHAT
    assert commands["awsock_vazio_vale_desligado"] == NSDCHAT
    assert commands["awsock_sem_usuario_p5"] == NSDCHAT
    assert commands["awsock_sem_senha_p5"] == NSDCHAT
    assert commands["nsdchat_remoto_ausente_usa_padrao"] == NSDCHAT + AWSOCK
    assert commands["nsdchat_remoto_vazio_fica_vazio"] == AWSOCK
    assert commands["nsdchat_remoto_vazio_sem_awsock"] == ""
    assert commands["nsdchat_remoto_com_espaco"] == "/opt/aw p5/nsdchat" + AWSOCK
    assert commands["senha_p5_com_simbolos"] == NSDCHAT + " -s awsock://operador:p@ss:w%rd $x@127.0.0.1"


def test_stdin_por_ssh_em_utf8(legado: dict[str, Any]) -> None:
    """O stdin escrito no canal é o mesmo texto do modo local, em UTF-8 (NFD preservado byte a byte)."""
    (write,) = events_of(legado["results"]["stdin_nfd_em_utf8"], "ssh.write")
    expected = NFD + '\nset s {a[b]$c;d|e\\f"g}\nexit\n'
    assert write["data"] == expected and write["hex"] == expected.encode("utf-8").hex()
    (empty,) = events_of(legado["results"]["stdin_lote_vazio"], "ssh.write")
    assert empty["data"] == "\nexit\n"

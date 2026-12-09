"""Diferenças DECLARADAS entre o P5Client e o LTOWriter do legado: cada uma provada dos dois lados."""

from __future__ import annotations

import ast
import inspect
import json
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

import pytest

from storio_archiver.logs import codes
from storio_archiver.p5.client import P5Client, P5Deps
from storio_archiver.p5.tracker import P5Tracker
from storio_archiver.p5.transport.local import default_text_encoding
from storio_archiver.p5.transport.ssh import KEY_CLASSES

from .harness import LEGACY_SRC
from .p5_support import (
    KEY_FILE,
    P5_IP,
    P5_PASSWORD,
    SSH_PASSWORD,
    NewRun,
    call,
    compare,
    events_of,
    local_config,
    mon,
    normalize_legacy,
    run_legacy,
    run_new,
    scenario,
    ssh_config,
    step_results,
)

CONN = [call("check_connection")]
ADDR = "% 203.0.113.9\n"
GIB = 1024**3
TRANSCRIPT = "storio.archiver.p5.transcript"
NEW_ONLY_ABOVE_DEBUG = {"P5-SUBMIT-JOBID-FALLBACK"}
SAME = mon("running", 1024, 1, "gravando")
MONITOR = [call("monitor_job", "12345", GIB, 10, 120.0, 0.05, callback=True)]
ECHO = f"awsock://operador:{P5_PASSWORD}@{P5_IP}"
ECHO_SSH = f"awsock://operador:{P5_PASSWORD}@127.0.0.1"

CASOS: dict[str, dict[str, Any]] = {
    "local_windows": scenario(CONN, [ADDR], os_name="nt"),
    "local_unix": scenario(CONN, [ADDR], os_name="posix"),
    "ssh_com_senha": scenario(CONN, [ADDR], ssh_config()),
    "ssh_falha": scenario(
        CONN * 2, [{"stderr": "falhou\n", "exit": 1}, {"raise": "OSError: caiu"}], ssh_config()
    ),
    "local_falha": scenario(CONN, [{"stderr": "falhou\n", "exit": 1}]),
    "sem_dss_chave_rsa": scenario(
        CONN,
        [ADDR],
        ssh_config(ssh_key_path=KEY_FILE),
        existing=[KEY_FILE],
        ssh={"missing_keys": ["DSSKey"], "keys": {"RSAKey": "ok"}},
    ),
    "sem_dss_chave_ecdsa": scenario(
        CONN,
        [ADDR],
        ssh_config(ssh_key_path=KEY_FILE),
        existing=[KEY_FILE],
        ssh={"missing_keys": ["DSSKey"], "keys": {"ECDSAKey": "ok"}},
    ),
    "sem_dss_nenhuma_serve": scenario(
        CONN,
        [],
        ssh_config(ssh_key_path=KEY_FILE),
        existing=[KEY_FILE],
        ssh={"missing_keys": ["DSSKey"], "keys": {}},
    ),
    "sem_dss_sem_arquivo_de_chave": scenario(CONN, [ADDR], ssh_config(), ssh={"missing_keys": ["DSSKey"]}),
    "job_id_limpo": scenario(
        [call("archive_folder", "10002", "localhost", "/Volumes/acervo/a")], ["% 12345\n"]
    ),
    "job_id_por_regex": scenario(
        [
            call("archive_folder", "10002", "localhost", "/Volumes/acervo/2024-10 PROJETO"),
            call("archive_folder", "10002", "localhost", "/Volumes/acervo/a"),
            call("archive_folder", "10002", "localhost", "/Volumes/acervo/b"),
        ],
        ['couldn\'t open "/Volumes/acervo/2024-10 PROJETO"\n', "% 12345\n", "sem numero\n"],
    ),
    "monitor_repetido": scenario(
        MONITOR,
        [
            SAME,
            SAME,
            SAME,
            mon("running", 2048, 2, "gravando"),
            SAME,
            SAME,
            mon("completed", 4096, 3),
            "success\n",
        ],
    ),
    "monitor_por_ssh": scenario(MONITOR, [SAME, SAME, mon("completed", 4096, 3), "success\n"], ssh_config()),
    "fluxo_real": scenario(
        [
            call("check_connection"),
            call("convert_path", "Y:\\a"),
            call("convert_path", "/Volumes/acervo/a"),
            call("check_tape_space", "10002", GIB),
            call("archive_folder", "10002", "localhost", "/Volumes/acervo/a"),
            call("close"),
        ],
        [ADDR, "pool1 1 LTO Archive A001 0 0\n", "12345\n"],
        ssh_config(),
    ),
    "simulacao": scenario(CONN + [call("run_commands", ["x"])], [], dry_run=True),
    "nsdchat_ecoa_a_url": scenario(CONN, [{"stderr": f"nsdchat: cannot connect to {ECHO}\n", "exit": 1}]),
    "nsdchat_ecoa_a_url_por_ssh": scenario(
        CONN + [call("check_tape_space", "10002", GIB)],
        [f"% connected to {ECHO_SSH}\n", {"stderr": f"cannot connect to {ECHO_SSH}\n", "exit": 1}],
        ssh_config(),
    ),
}


@pytest.fixture(scope="module")
def legado(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """Roda todos os cenários deste arquivo no legado, uma vez, em um subprocesso isolado."""
    base: Path = tmp_path_factory.mktemp("p5_diferencas")
    return run_legacy(base, CASOS)


@pytest.fixture(scope="module")
def novo() -> dict[str, NewRun]:
    """Roda todos os cenários deste arquivo no P5Client, guardando todos os registros de log."""
    return {name: run_new(case) for name, case in CASOS.items()}


def _local_kwargs(result: dict[str, Any]) -> dict[str, Any]:
    """Devolve os kwargs (sem o input) da única chamada ao subprocess.run do relato."""
    (event,) = events_of(result, "local.run")
    return event["kwargs"]


def test_diferenca_create_no_window_so_no_windows(legado: dict[str, Any], novo: dict[str, NewRun]) -> None:
    """Diferença 1: no Windows o novo passa creationflags=CREATE_NO_WINDOW; argv e stdin não mudam."""
    flag = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    assert flag == 0x08000000
    assert _local_kwargs(novo["local_windows"].result)["creationflags"] == flag
    assert "creationflags" not in _local_kwargs(novo["local_unix"].result)
    for nome in ("local_windows", "local_unix"):
        assert "creationflags" not in _local_kwargs(legado["results"][nome]), nome
        (old,) = events_of(legado["results"][nome], "local.run")
        (new,) = events_of(novo[nome].result, "local.run")
        assert (new["argv"], new["stdin"], new["stdin_hex"]) == (old["argv"], old["stdin"], old["stdin_hex"])
        compare(legado, nome, CASOS[nome])


def test_diferenca_encoding_explicito(legado: dict[str, Any], novo: dict[str, NewRun]) -> None:
    """Diferença 2: o novo declara o encoding (deps.encoding ou o do sistema); o resto dos kwargs é igual."""
    old = _local_kwargs(legado["results"]["local_unix"])
    new = _local_kwargs(novo["local_unix"].result)
    assert old == {"capture_output": True, "check": True, "text": True}
    assert new == {**old, "encoding": "cp1252"}
    assert "errors" not in new
    for encoding in ("cp850", "utf-8"):
        run = run_new(scenario(CONN, [ADDR], locale_encoding=encoding))
        assert _local_kwargs(run.result)["encoding"] == encoding


def test_diferenca_encoding_padrao_e_o_do_sistema() -> None:
    """Diferença 2: sem deps.encoding, o encoding passado é o padrão do Python (o que o legado usava)."""
    seen: list[dict[str, Any]] = []
    runner = lambda args, **kwargs: seen.append(kwargs) or subprocess.CompletedProcess(args, 0, "ok\n", "")  # noqa: E731
    deps = P5Deps(runner=runner, exists=lambda path: False, env={}, encoding=None)
    client = P5Client(local_config(), deps=deps)
    assert client.run_commands(["x"]) == (True, "ok")
    assert seen[0]["encoding"] == default_text_encoding(bool(sys.flags.utf8_mode))
    assert seen[0]["input"] == "x\nexit\n" and seen[0]["text"] is True and "errors" not in seen[0]


IMPLICIT_ENCODING = """
import codecs, io, json, sys
from storio_archiver.p5.transport.local import default_text_encoding
implicit = io.TextIOWrapper(io.BytesIO()).encoding
declared = default_text_encoding(bool(sys.flags.utf8_mode))
print(json.dumps([codecs.lookup(implicit).name, codecs.lookup(declared).name]))
"""


@pytest.mark.parametrize(
    "flags", [[], ["-X", "utf8"], ["-X", "utf8=0"]], ids=["padrao", "utf8", "utf8_desligado"]
)
def test_encoding_padrao_acompanha_o_modo_utf8_do_python_como_o_legado(flags: list[str]) -> None:
    """O legado não declara encoding no subprocess.run: vale o implícito do Python, em cada modo."""
    out = subprocess.run(
        [sys.executable, *flags, "-c", IMPLICIT_ENCODING], capture_output=True, text=True, check=True
    )
    implicit, declared = json.loads(out.stdout)
    assert declared == implicit
    if flags == ["-X", "utf8"]:
        assert declared == "utf-8"


def test_diferenca_paramiko_sem_dsskey(legado: dict[str, Any], novo: dict[str, NewRun]) -> None:
    """Diferença 3: sem DSSKey o legado quebra antes de tentar qualquer chave; o novo pula só essa classe."""
    assert KEY_CLASSES == ("RSAKey", "Ed25519Key", "ECDSAKey", "DSSKey")
    for nome in ("sem_dss_chave_rsa", "sem_dss_chave_ecdsa", "sem_dss_nenhuma_serve"):
        old = legado["results"][nome]
        assert step_results(old) == [False], nome
        assert not events_of(old, "ssh.key") and not events_of(old, "ssh.connect"), nome
        errors = [event["dev"] for event in events_of(old, "log") if event["level"] == "ERROR"]
        assert "has no attribute 'DSSKey'" in errors[0], nome
    tried = {nome: [event["cls"] for event in events_of(novo[nome].result, "ssh.key")] for nome in novo}
    assert tried["sem_dss_chave_rsa"] == ["RSAKey"]
    assert tried["sem_dss_chave_ecdsa"] == ["RSAKey", "Ed25519Key", "ECDSAKey"]
    assert tried["sem_dss_nenhuma_serve"] == ["RSAKey", "Ed25519Key", "ECDSAKey"]
    assert step_results(novo["sem_dss_chave_rsa"].result) == [True]
    assert step_results(novo["sem_dss_chave_ecdsa"].result) == [True]
    assert step_results(novo["sem_dss_nenhuma_serve"].result) == [False]
    (connect,) = events_of(novo["sem_dss_chave_ecdsa"].result, "ssh.connect")
    assert connect["kwargs"]["pkey"] == "chave-ECDSAKey"
    message = "Erro SSH: Não foi possível carregar a chave privada de " + KEY_FILE
    assert novo["sem_dss_nenhuma_serve"].records and any(
        message in record["msg"] for record in novo["sem_dss_nenhuma_serve"].records
    )
    # A classe ausente só é registrada quando a tentativa chega até ela (aqui: nenhuma anterior serviu).
    assert not novo["sem_dss_chave_ecdsa"].by_code("SSH-KEY-SKIP")
    (skipped,) = novo["sem_dss_nenhuma_serve"].by_code("SSH-KEY-SKIP")
    assert skipped["dev"] == "classe=DSSKey" and skipped["level"] == "DEBUG"
    # Sem arquivo de chave o legado nem monta a lista de classes: aí os dois lados continuam iguais.
    compare(legado, "sem_dss_sem_arquivo_de_chave", CASOS["sem_dss_sem_arquivo_de_chave"])


def _texts(run: NewRun) -> str:
    """Junta tudo o que o app novo registrou em um cenário: mensagem, detalhe e campos de cada registro."""
    return "\n".join(f"{record['msg']}\n{record['dev']}\n{record['fields']!r}" for record in run.records)


def test_diferenca_senha_mascarada_nos_logs(legado: dict[str, Any], novo: dict[str, NewRun]) -> None:
    """Diferença 4: o legado grava a senha do awsock no log; o novo envia a mesma senha e registra "***"."""
    old_local = "\n".join(event["dev"] for event in events_of(legado["results"]["local_windows"], "log"))
    old_ssh = "\n".join(event["dev"] for event in events_of(legado["results"]["ssh_com_senha"], "log"))
    assert f"awsock://operador:{P5_PASSWORD}@{P5_IP}" in old_local
    assert old_ssh.count(f"awsock://operador:{P5_PASSWORD}@127.0.0.1") == 2
    (sent,) = events_of(novo["local_windows"].result, "local.run")
    assert sent["argv"][-1] == f"awsock://operador:{P5_PASSWORD}@{P5_IP}"
    sent_ssh = events_of(novo["ssh_com_senha"].result, "ssh.exec")[-1]
    assert sent_ssh["command"].endswith(f"awsock://operador:{P5_PASSWORD}@127.0.0.1")
    for nome, run in novo.items():
        texts = _texts(run)
        assert P5_PASSWORD not in texts and SSH_PASSWORD not in texts, nome
    assert f"awsock://operador:***@{P5_IP}" in _texts(novo["local_windows"])
    assert "awsock://operador:***@127.0.0.1" in _texts(novo["ssh_com_senha"])
    # Se o próprio nsdchat devolver a URL, ela também sai mascarada do log e da transcrição do novo. O
    # retorno do método e o snapshot do rastreador continuam crus, como no legado (quem exibe mascara).
    for nome in ("nsdchat_ecoa_a_url", "nsdchat_ecoa_a_url_por_ssh"):
        compare(legado, nome, CASOS[nome])
        echoed = "\n".join(event["msg"] for event in events_of(legado["results"][nome], "log"))
        assert P5_PASSWORD in echoed, nome
        assert any(
            "cannot connect to awsock://operador:***@" in record["dev"] for record in _transcript(novo[nome])
        )
        assert P5_PASSWORD in novo[nome].result["steps"][-1]["snapshot"]["last_output"], nome
    masked = normalize_legacy(legado["results"]["ssh_com_senha"], CASOS["ssh_com_senha"])
    assert P5_PASSWORD not in "\n".join(event["dev"] for event in events_of(masked, "log"))


def test_diferenca_rastreador_e_instancia_com_trava(legado: dict[str, Any]) -> None:
    """Diferença 5: no legado o estado mora na classe; no novo cada P5Tracker tem o seu, com trava."""
    assert legado["pristine"]["last_status"] == "OK"
    first, second = P5Tracker(), P5Tracker()
    first.set_action("só no primeiro")
    first.record_execution(["a"], True, "saída")
    assert second.get_snapshot()["current_action"] == "Ocioso (Aguardando tarefas)"
    assert second.get_snapshot()["history_count"] == 0 and first.get_snapshot()["history_count"] == 1
    assert not any(isinstance(value, classmethod) for value in vars(P5Tracker).values())
    shared = P5Tracker()
    workers = [
        threading.Thread(target=lambda: [shared.record_execution(["x"], True, "ok") for _ in range(200)])
        for _ in range(8)
    ]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join()
    snapshot = shared.get_snapshot()
    assert snapshot["history_count"] == 30 and len(snapshot["history"]) == 30
    one = P5Client(local_config(), dry_run=True, deps=P5Deps(exists=lambda path: False, env={}))
    other = P5Client(local_config(), dry_run=True, deps=P5Deps(exists=lambda path: False, env={}))
    one.check_connection()
    assert other.deps.tracker.get_snapshot()["current_action"] == "Ocioso (Aguardando tarefas)"
    both = P5Deps(exists=lambda path: False, env={})
    P5Client(local_config(), dry_run=True, deps=both).check_connection()
    assert both.tracker.get_snapshot()["current_action"] == "Validando conectividade com o servidor P5"


def _legacy_init_args() -> list[str]:
    """Lê (sem importar) os nomes dos parâmetros de LTOWriter.__init__ no código do legado."""
    tree = ast.parse((LEGACY_SRC / "lto_writer.py").read_text(encoding="utf-8"))
    (writer,) = [node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "LTOWriter"]
    (init,) = [node for node in writer.body if isinstance(node, ast.FunctionDef) and node.name == "__init__"]
    return [arg.arg for arg in init.args.args]


def test_diferenca_log_fn_nao_existe_mais() -> None:
    """Diferença 6: o parâmetro log_fn do LTOWriter (nunca usado com valor) saiu do P5Client."""
    assert _legacy_init_args() == ["self", "p5_config", "dry_run", "log_fn"]
    assert list(inspect.signature(P5Client.__init__).parameters) == ["self", "p5_config", "dry_run", "deps"]
    with pytest.raises(TypeError):
        P5Client(p5_config={}, dry_run=True, log_fn=None)  # type: ignore[call-arg]
    client = P5Client(p5_config={}, dry_run=True, deps=P5Deps(exists=lambda path: False, env={}))
    assert not hasattr(client, "log_fn")


def _transcript(run: NewRun) -> list[dict[str, Any]]:
    """Devolve só os registros do logger de transcrição do P5."""
    return [record for record in run.records if record["logger"] == TRANSCRIPT]


def test_diferenca_transcricao_de_cada_lote(novo: dict[str, NewRun]) -> None:
    """Diferença 7: cada lote e a resposta crua vão para a transcrição, com nº, transporte, bytes e saída."""
    records = _transcript(novo["fluxo_real"])
    assert [record["fields"]["batch"] for record in records] == [1, 2, 3]
    assert {record["code"] for record in records} == {"P5-TRANSCRIPT-BATCH"}
    first = records[0]
    assert first["level"] == "DEBUG" and first["fields"]["transport"] == "ssh"
    stdin = 'set addr ""; catch {set addr [srvinfo address]}\ncatch {puts $addr}\nset addr\nexit\n'
    assert first["fields"]["bytes_in"] == len(stdin.encode("utf-8"))
    assert first["fields"]["exit_code"] == 0 and first["fields"]["success"] is True
    assert isinstance(first["fields"]["duration_ms"], float)
    body = first["dev"].split("\n")
    assert body[0] == "destino: /usr/local/aw/bin/nsdchat -s awsock://operador:***@127.0.0.1"
    assert body[1:5] == [">>> " + line for line in stdin.splitlines()]
    assert body[5] == "<<< % 203.0.113.9"
    failed = _transcript(novo["ssh_falha"])
    assert failed[0]["fields"]["exit_code"] == 1 and "!!! stderr: falhou" in failed[0]["dev"]
    assert failed[1]["fields"]["success"] is False and "!!! exceção: OSError: caiu" in failed[1]["dev"]
    local = _transcript(novo["local_falha"])[0]
    assert local["fields"]["transport"] == "local" and local["fields"]["exit_code"] == 1
    assert "awsock://operador:***@" in local["dev"] and P5_PASSWORD not in local["dev"]
    simulated = _transcript(novo["simulacao"])
    assert [record["code"] for record in simulated] == ["P5-TRANSCRIPT-SIMULATED"]
    for run in novo.values():
        assert all(record["logger"] != TRANSCRIPT or record["code"] for record in run.records)


def test_diferenca_transcricao_resume_ciclos_iguais_do_monitor(novo: dict[str, NewRun]) -> None:
    """Diferença 7: no monitor, lote completo na 1ª vez e quando a resposta muda; o resto é um resumo."""
    records = _transcript(novo["monitor_repetido"])
    kinds = [record["code"].removeprefix("P5-TRANSCRIPT-") for record in records]
    assert kinds == ["BATCH", "SAME", "SAME", "BATCH", "BATCH", "SAME", "BATCH", "BATCH"]
    assert [record["fields"]["batch"] for record in records] == list(range(1, 9))
    for record in records:
        summary = record["code"] == "P5-TRANSCRIPT-SAME"
        assert bool(record["dev"]) is not summary
        assert {"batch", "transport", "bytes_in", "duration_ms", "exit_code"} <= set(record["fields"])
    assert "<<< P5_MON|running|2048|2|gravando" in records[3]["dev"]
    assert records[-1]["dev"].split("\n")[1:] == [">>> Job 12345 completion", ">>> exit", "<<< success"]
    ssh = [record["code"].removeprefix("P5-TRANSCRIPT-") for record in _transcript(novo["monitor_por_ssh"])]
    assert ssh == ["BATCH", "SAME", "BATCH", "BATCH"]


def test_diferenca_job_id_por_regex_avisa_e_fica_exposto(
    legado: dict[str, Any], novo: dict[str, NewRun]
) -> None:
    """Novo: o fallback por regex mantém o resultado do legado, mas avisa (WARNING) e marca o cliente."""
    assert step_results(legado["results"]["job_id_por_regex"]) == [
        [True, "2024"],
        [True, "12345"],
        [False, "O Job não pôde ser iniciado. Detalhes: sem numero"],
    ]
    compare(legado, "job_id_por_regex", CASOS["job_id_por_regex"])
    (warning,) = novo["job_id_por_regex"].by_code("P5-SUBMIT-JOBID-FALLBACK")
    assert warning["level"] == "WARNING" and warning["fields"]["job_id"] == "2024"
    assert not warning["fields"].get("legacy")
    assert not novo["job_id_limpo"].by_code("P5-SUBMIT-JOBID-FALLBACK")
    assert novo["job_id_limpo"].client.last_job_id_inferred is False
    deps_of = lambda responses: P5Deps(  # noqa: E731
        runner=lambda args, **kwargs: subprocess.CompletedProcess(args, 0, responses.pop(0), ""),
        exists=lambda path: False,
        env={},
    )
    client = P5Client(local_config(), deps=deps_of(["Job 11267 ok\n", "12345\n", "nada\n", "(x) 4321\n"]))
    assert client.last_job_id_inferred is False
    seen = []
    for _ in range(4):
        result = client.archive_folder("10002", "localhost", "/Volumes/acervo/a")
        seen.append((result, client.last_job_id_inferred))
    assert seen == [
        ((True, "11267"), True),
        ((True, "12345"), False),
        ((False, "O Job não pôde ser iniciado. Detalhes: nada"), False),
        ((True, "4321"), True),
    ]


def test_logs_novos_tem_codigo_catalogado_e_nivel_baixo(novo: dict[str, NewRun]) -> None:
    """Toda mensagem que o legado não tinha sai em DEBUG/TRACE com código; todo código está no catálogo."""
    used: set[str] = set()
    for nome, run in novo.items():
        for record in run.records:
            assert record["code"], (nome, record["msg"])
            used.add(record["code"])
            if not record["fields"].get("legacy") and record["code"] not in NEW_ONLY_ABOVE_DEBUG:
                assert record["level"] in ("DEBUG", "TRACE"), (nome, record["code"], record["level"])
    missing = sorted(code for code in used if not codes.is_known(code))
    assert not missing, f"códigos fora de logs/codes.py: {missing}"
    assert {"P5-STEP", "P5-BATCH", "P5-STATE-JOB", "SSH-STATE", "SSH-CONNECT-OK", "P5-MON-CYCLE"} <= used

"""Retrato do Monitor P5: textos do legado, tudo mascarado e redesenho pelo conteúdo (PEND-29)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from settings_service_support import ID_PLANILHA, SENHA_P5, SENHA_SSH, make_runtime

from storio_archiver.services.monitor_service import MonitorService

AWSOCK = f"awsock://operador:{SENHA_P5}@192.0.2.1"
COMANDOS = [f"srvinfo {AWSOCK} hostname", "ArchiveSelection create localhost 10002", "exit"]
CHAVES = {
    "action_text",
    "server_text",
    "activity_text",
    "job_text",
    "commands_text",
    "commands_plain",
    "output_text",
    "history_text",
    "history_count",
    "last_command_time",
    "last_status",
    "active_job_id",
    "fingerprint",
}


def test_retrato_antes_do_primeiro_comando(tmp_path: Path) -> None:
    runtime = make_runtime(tmp_path)
    snap = MonitorService(runtime).snapshot()
    assert set(snap) == CHAVES
    assert snap["action_text"] == "Ação: Ocioso (Aguardando tarefas)"
    assert snap["server_text"] == "Servidor: 192.0.2.1 | Volume: /Volumes/acervo"
    assert snap["activity_text"] == "Aguardando primeira execução de comando P5..."
    assert snap["job_text"] == "Nenhum Job de arquivamento gravando no momento."
    assert snap["commands_text"] == (
        "# Nenhum comando executado ainda nesta sessão.\n"
        "# Os comandos aparecerão aqui assim que a varredura ou gravação for iniciada.\n"
    )
    assert snap["commands_plain"] == snap["commands_text"].strip()
    assert snap["output_text"] == "# Nenhuma saída registrada ainda.\n"
    assert snap["history_text"] == "# Histórico vazio.\n"
    assert (snap["history_count"], snap["last_command_time"], snap["last_status"]) == (0, "", "OK")
    assert snap["active_job_id"] == "" and re.fullmatch(r"[0-9a-f]{12}", snap["fingerprint"])
    json.dumps(snap)


def test_retrato_mascarado_com_os_textos_do_legado(tmp_path: Path) -> None:
    runtime = make_runtime(tmp_path)
    tracker = runtime.tracker
    saida = f"conectado em {AWSOCK}\nplanilha {ID_PLANILHA}\nssh {SENHA_SSH}"
    tracker.record_execution(COMANDOS, True, saida, action=f"Verificando {AWSOCK}")
    tracker.record_execution([f"c{n} {AWSOCK}" for n in range(8)], False, "erro", action="Submetendo")
    tracker.update_job("7001", "running", 42.5, 118.25, "LTO001")
    snap = MonitorService(runtime).snapshot()
    when = "28-11-2026 21:00:05"
    assert snap["action_text"] == "Ação: Monitorando Job 7001 (running - 42.5%)"
    assert snap["activity_text"] == f"Última atividade: {when} | Status: Erro"
    assert snap["job_text"] == (
        "Job Ativo: #7001 | Status: running | Progresso: 42.5% | Velocidade: 118.25 MB/s"
    )
    masked = "awsock://operador:***@192.0.2.1"
    assert snap["commands_text"] == (
        f"# Comandos Tcl enviados via nsdchat ({when}):\n\n"
        + "\n".join(f"c{n} {masked}" for n in range(8))
        + "\n"
    )
    assert snap["commands_plain"] == snap["commands_text"].strip()
    assert snap["commands_plain"].startswith("# Comandos Tcl enviados via nsdchat")
    assert snap["output_text"] == f"# Resposta recebida do P5 ({when}):\n\nerro\n"
    regua = "-" * 70 + "\n"
    assert snap["history_text"] == (
        f"[{when}] Ação: Submetendo | Status: FALHA\n"
        + "".join(f"    > c{n} {masked}\n" for n in range(5))
        + "    ... (+3 comandos)\n"
        + regua
        + f"[{when}] Ação: Verificando {masked} | Status: OK\n"
        + f"    > srvinfo {masked} hostname\n    > ArchiveSelection create localhost 10002\n    > exit\n"
        + regua
    )
    assert (snap["history_count"], snap["last_status"], snap["active_job_id"]) == (2, "Erro", "7001")
    tudo = json.dumps(snap, ensure_ascii=False)
    assert SENHA_P5 not in tudo and SENHA_SSH not in tudo and ID_PLANILHA not in tudo
    assert tracker.get_snapshot()["last_commands"][0].endswith(AWSOCK)  # o rastreador continua cru


def test_senha_mascarada_na_resposta_e_na_acao(tmp_path: Path) -> None:
    runtime = make_runtime(tmp_path)
    saida = f"conectado em {AWSOCK}\nplanilha {ID_PLANILHA}\nssh {SENHA_SSH}\nrepr {AWSOCK!r}"
    runtime.tracker.record_execution(COMANDOS, True, saida, action=f"Verificando {AWSOCK}")
    service = MonitorService(runtime)
    snap = service.snapshot()
    for key in ("action_text", "commands_text", "commands_plain", "output_text", "history_text"):
        assert SENHA_P5 not in snap[key] and "awsock://operador:***@" in snap[key], key
    assert SENHA_SSH not in snap["output_text"] and ID_PLANILHA not in snap["output_text"]
    assert "ID-F***" in snap["output_text"]
    connection = service.connection()
    assert SENHA_P5 not in connection["action"] and "***" in connection["action"]


def test_senha_trocada_no_config_tambem_e_mascarada(tmp_path: Path) -> None:
    runtime = make_runtime(tmp_path)
    nova = "outra-senha-sintetica"
    runtime.store.set_values("P5", {"password": nova})  # o mascarador do runtime ainda não a conhece
    runtime.tracker.record_execution([f"srvinfo awsock://operador:{nova}@192.0.2.1"], True, "ok")
    snap = MonitorService(runtime).snapshot()
    assert nova not in json.dumps(snap) and "awsock://operador:***@192.0.2.1" in snap["commands_text"]


def test_redesenho_pelo_conteudo(tmp_path: Path) -> None:
    runtime = make_runtime(tmp_path)
    service = MonitorService(runtime)
    vazio = service.snapshot()["fingerprint"]
    assert service.snapshot()["fingerprint"] == vazio
    runtime.tracker.record_execution(["primeiro lote"], True, "ok 1")
    first = service.snapshot()
    runtime.tracker.record_execution(["segundo lote"], True, "ok 2")  # o relógio falso não andou
    second = service.snapshot()
    assert first["last_command_time"] == second["last_command_time"]  # mesmo segundo (gui.py:1270)
    assert len({vazio, first["fingerprint"], second["fingerprint"]}) == 3
    assert "segundo lote" in second["commands_text"] and second["history_count"] == 2
    runtime.tracker.update_job("7001", "running", 10.0)  # job e ação não entram na impressão
    assert service.snapshot()["fingerprint"] == second["fingerprint"]


def test_job_usa_os_padroes_do_legado(tmp_path: Path) -> None:
    runtime = make_runtime(tmp_path)
    cru: dict[str, Any] = {"current_action": "x", "active_job_id": "9", "active_job_info": {}}
    runtime.tracker = SimpleNamespace(get_snapshot=lambda: cru)
    snap = MonitorService(runtime).snapshot()
    assert snap["job_text"] == "Job Ativo: #9 | Status: None | Progresso: 0% | Velocidade: 0 MB/s"
    assert snap["history_text"] == "# Histórico vazio.\n" and snap["history_count"] == 0
    runtime.tracker.clear_job = None
    cru["active_job_id"] = None
    assert MonitorService(runtime).snapshot()["active_job_id"] == ""


def test_conexao_local_e_ssh(tmp_path: Path) -> None:
    local = MonitorService(make_runtime(tmp_path)).connection()
    assert local == {
        "mode": "local",
        "text": "Inativa (Local / AWSock)",
        "last_status": "OK",
        "last_command_time": "",
        "action": "Ocioso (Aguardando tarefas)",
    }
    other = tmp_path / "ssh"
    other.mkdir()
    runtime = make_runtime(other, ssh=True)
    runtime.tracker.record_execution(["x"], False, "")
    remote = MonitorService(runtime).connection()
    assert remote["mode"] == "ssh" and remote["text"] == "Ativa (fita@192.0.2.9)"
    assert remote["last_status"] == "Erro" and remote["last_command_time"] == "28-11-2026 21:00:05"


def test_servidor_le_a_configuracao_na_hora(tmp_path: Path) -> None:
    runtime = make_runtime(tmp_path)
    service = MonitorService(runtime)
    runtime.store.set_values("P5", {"volume": "/Volumes/outro"})
    assert service.snapshot()["server_text"] == "Servidor: 192.0.2.1 | Volume: /Volumes/outro"

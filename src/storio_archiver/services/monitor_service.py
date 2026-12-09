"""Retrato mascarado do rastreador P5 para a página Monitor P5 (porta de gui.py:1137-1306)."""

from __future__ import annotations

import hashlib
from typing import Any, Protocol

from storio_archiver.config.model import Settings
from storio_archiver.p5.journal import mask_awsock
from storio_archiver.services.settings_texts import ssh_text

NO_JOB_TEXT = "Nenhum Job de arquivamento gravando no momento."
NO_ACTIVITY_TEXT = "Aguardando primeira execução de comando P5..."
NO_COMMANDS_TEXT = (
    "# Nenhum comando executado ainda nesta sessão.\n"
    "# Os comandos aparecerão aqui assim que a varredura ou gravação for iniciada.\n"
)
NO_OUTPUT_TEXT = "# Nenhuma saída registrada ainda.\n"
NO_HISTORY_TEXT = "# Histórico vazio.\n"
HISTORY_COMMANDS = 5
HISTORY_RULE = "-" * 70
FINGERPRINT_CHARS = 12
MODE_SSH = "ssh"
MODE_LOCAL = "local"


class StoreLike(Protocol):
    """A configuração viva como o monitor a enxerga (config.store.ConfigStore atende)."""

    def current(self) -> Settings:
        """Devolve o instantâneo atual da configuração."""
        ...


class TrackerLike(Protocol):
    """O rastreador do P5 como o monitor o enxerga (p5.tracker.P5Tracker atende)."""

    def get_snapshot(self) -> dict[str, Any]:
        """Devolve a cópia do estado do rastreador, com as chaves do legado."""
        ...


class RedactorLike(Protocol):
    """O mascarador de segredos (config.redaction.Redactor atende)."""

    def redact(self, text: str) -> str:
        """Devolve o texto com os segredos mascarados."""
        ...


class ServiceRuntime(Protocol):
    """O runtime do app como o monitor o enxerga (app.bootstrap.Runtime atende)."""

    store: StoreLike
    tracker: TrackerLike
    redactor: RedactorLike


class Masker:
    """Mascara um texto do rastreador: a senha do awsock e os segredos conhecidos (PEND-52)."""

    def __init__(self, settings: Settings, redactor: RedactorLike) -> None:
        """Guarda o usuário e a senha do P5 lidos na hora do retrato e o mascarador do app."""
        self._user = settings.p5_user
        self._password = settings.p5_password
        self._redactor = redactor

    def __call__(self, text: object) -> str:
        """Devolve o texto pronto para exibir (None vira texto vazio)."""
        raw = "" if text is None else str(text)
        return self._redactor.redact(mask_awsock(raw, self._user, self._password))


def commands_text(commands: list[str], when: str) -> str:
    """Monta a área "últimos comandos" (gui.py:1274-1278); os comandos já chegam mascarados."""
    if not commands:
        return NO_COMMANDS_TEXT
    return f"# Comandos Tcl enviados via nsdchat ({when}):\n\n" + "\n".join(commands) + "\n"


def output_text(output: str, when: str) -> str:
    """Monta a área "última resposta" (gui.py:1281-1285); a resposta já chega mascarada."""
    if not output:
        return NO_OUTPUT_TEXT
    return f"# Resposta recebida do P5 ({when}):\n\n{output}\n"


def history_entry_text(entry: dict[str, Any], mask: Masker) -> str:
    """Monta um registro do histórico (gui.py:1290-1299): cabeçalho, até 5 comandos e a régua."""
    status = "OK" if entry.get("success") else "FALHA"
    lines = [f"[{mask(entry.get('time'))}] Ação: {mask(entry.get('action'))} | Status: {status}\n"]
    commands = list(entry.get("commands") or [])
    lines.extend(f"    > {mask(command)}\n" for command in commands[:HISTORY_COMMANDS])
    if len(commands) > HISTORY_COMMANDS:
        lines.append(f"    ... (+{len(commands) - HISTORY_COMMANDS} comandos)\n")
    lines.append(HISTORY_RULE + "\n")
    return "".join(lines)


def history_text(history: list[dict[str, Any]], mask: Masker) -> str:
    """Monta a área "histórico recente" (gui.py:1288-1301), do registro mais novo para o mais antigo."""
    if not history:
        return NO_HISTORY_TEXT
    return "".join(history_entry_text(entry, mask) for entry in history)


def job_text(job_id: object, info: dict[str, Any]) -> str:
    """Monta a linha do job (gui.py:1259, sem o emoji do começo), com os padrões do legado."""
    if not job_id:
        return NO_JOB_TEXT
    return (
        f"Job Ativo: #{job_id} | Status: {info.get('status')} | "
        f"Progresso: {info.get('progress_pct', 0)}% | Velocidade: {info.get('throughput_mb', 0)} MB/s"
    )


def activity_text(when: str, status: str) -> str:
    """Monta a linha da última atividade (gui.py:1265-1268)."""
    return f"Última atividade: {when} | Status: {status}" if when else NO_ACTIVITY_TEXT


def fingerprint_of(*texts: str) -> str:
    """Resume o conteúdo das três áreas em 12 caracteres hexadecimais (a página redesenha quando muda)."""
    digest = hashlib.sha1("".join(texts).encode("utf-8", "replace"), usedforsecurity=False)
    return digest.hexdigest()[:FINGERPRINT_CHARS]


class MonitorService:
    """Entrega o que a página Monitor P5 mostra, sempre mascarado."""

    def __init__(self, runtime: ServiceRuntime) -> None:
        """Guarda o runtime; não lê nada nem assina nada."""
        self._runtime = runtime

    def snapshot(self) -> dict[str, Any]:
        """Devolve o retrato do Monitor P5 com os textos do legado e a impressão do conteúdo."""
        settings = self._runtime.store.current()
        snap = self._runtime.tracker.get_snapshot()
        mask = Masker(settings, self._runtime.redactor)
        when = mask(snap.get("last_command_time"))
        status = mask(snap.get("last_status"))
        job_id = mask(snap.get("active_job_id"))
        commands = commands_text([mask(c) for c in snap.get("last_commands") or []], when)
        output = output_text(mask(snap.get("last_output")), when)
        history = history_text(list(snap.get("history") or []), mask)
        return {
            "action_text": f"Ação: {mask(snap.get('current_action'))}",
            "server_text": mask(f"Servidor: {settings.p5_ip} | Volume: {settings.p5_volume}"),
            "activity_text": activity_text(when, status),
            "job_text": mask(job_text(job_id, dict(snap.get("active_job_info") or {}))),
            "commands_text": commands,
            "commands_plain": commands.strip(),
            "output_text": output,
            "history_text": history,
            "history_count": int(snap.get("history_count") or 0),
            "last_command_time": when,
            "last_status": status,
            "active_job_id": job_id,
            "fingerprint": fingerprint_of(commands, output, history),
        }

    def connection(self) -> dict[str, Any]:
        """Devolve o resumo da conexão com o P5 que o retrato único do app leva."""
        settings = self._runtime.store.current()
        snap = self._runtime.tracker.get_snapshot()
        mask = Masker(settings, self._runtime.redactor)
        return {
            "mode": MODE_SSH if settings.use_ssh else MODE_LOCAL,
            "text": ssh_text(settings),
            "last_status": mask(snap.get("last_status")),
            "last_command_time": mask(snap.get("last_command_time")),
            "action": mask(snap.get("current_action")),
        }

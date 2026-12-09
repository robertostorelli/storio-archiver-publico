"""Rastreador do P5: última ação, últimos comandos, resposta, job ativo e histórico (30)."""

from __future__ import annotations

import threading
from typing import Any

from storio_archiver.core.clock import Clock, SystemClock

IDLE_ACTION = "Ocioso (Aguardando tarefas)"
INITIAL_STATUS = "OK"
HISTORY_LIMIT = 30
COMMAND_TIME_FORMAT = "%d-%m-%Y %H:%M:%S"
JOB_TIME_FORMAT = "%H:%M:%S"


class P5Tracker:
    """Guarda em memória o que foi enviado ao P5 e o que voltou; instância com trava (lto_writer.py:28)."""

    def __init__(self, clock: Clock | None = None) -> None:
        """Começa com os mesmos valores iniciais do legado (ação "Ocioso...", status "OK")."""
        self._clock: Clock = clock if clock is not None else SystemClock()
        self._lock = threading.RLock()
        self._current_action = IDLE_ACTION
        self._active_job_id: str | None = None
        self._active_job_info: dict[str, Any] = {}
        self._last_commands: list[str] = []
        self._last_command_time = ""
        self._last_output = ""
        self._last_status = INITIAL_STATUS
        self._history: list[dict[str, Any]] = []

    @property
    def current_action(self) -> str:
        """Devolve a ação atual (o legado lê este valor para montar o prefixo "[Simulação]")."""
        with self._lock:
            return self._current_action

    def set_action(self, action: str) -> None:
        """Define a ação atual mostrada no Monitor P5."""
        with self._lock:
            self._current_action = action

    def record_execution(
        self, commands: list[str], success: bool, output: str, action: str | None = None
    ) -> None:
        """Guarda o último lote e a resposta e põe o registro no topo do histórico (máximo 30)."""
        with self._lock:
            if action:
                self._current_action = action
            self._last_commands = list(commands)
            now_str = self._clock.now().strftime(COMMAND_TIME_FORMAT)
            self._last_command_time = now_str
            self._last_output = output
            self._last_status = "Sucesso" if success else "Erro"
            entry = {
                "time": now_str,
                "action": self._current_action,
                "commands": list(commands),
                "success": success,
                "output": output,
            }
            self._history.insert(0, entry)
            if len(self._history) > HISTORY_LIMIT:
                self._history = self._history[:HISTORY_LIMIT]

    def update_job(
        self, job_id: str, status: str, pct: float, throughput_mb: float = 0.0, volume: str = ""
    ) -> None:
        """Atualiza o job ativo e troca a ação atual por "Monitorando Job ..."."""
        with self._lock:
            self._active_job_id = job_id
            self._active_job_info = {
                "job_id": job_id,
                "status": status,
                "progress_pct": pct,
                "throughput_mb": throughput_mb,
                "volume": volume,
                "updated_at": self._clock.now().strftime(JOB_TIME_FORMAT),
            }
            self._current_action = f"Monitorando Job {job_id} ({status} - {pct:.1f}%)"

    def clear_job(self) -> None:
        """Esquece o job ativo e volta a ação para "Ocioso"."""
        with self._lock:
            self._active_job_id = None
            self._active_job_info = {}
            self._current_action = IDLE_ACTION

    def get_snapshot(self) -> dict[str, Any]:
        """Devolve uma cópia do estado, com as mesmas chaves do legado (lto_writer.py:87)."""
        with self._lock:
            return {
                "current_action": self._current_action,
                "active_job_id": self._active_job_id,
                "active_job_info": dict(self._active_job_info),
                "last_commands": list(self._last_commands),
                "last_command_time": self._last_command_time,
                "last_output": self._last_output,
                "last_status": self._last_status,
                "history_count": len(self._history),
                "history": [dict(entry) for entry in self._history],
            }

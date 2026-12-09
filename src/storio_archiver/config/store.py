"""Configuração viva: instantâneo imutável em memória e gravação segura no config.ini."""

from __future__ import annotations

import logging
import re
import threading
from collections import deque
from collections.abc import Callable, Mapping

from storio_archiver.config.loader import parse_ini_flat, settings_from_flat
from storio_archiver.config.model import Settings
from storio_archiver.config.writer import set_ini_values
from storio_archiver.core.paths import AppPaths

LOG = logging.getLogger("storio.archiver.config")

# Mesmas seções, chaves e mensagens de log que o legado usa ao gravar (config.py:83-88, 136-141 e 169-176).
CODE_CHANGED = "CONFIG-CHANGED"
SECTION_SHEETS = "GoogleSheets"
KEY_PROCESSAR_LOGADO = "processar_Logado"
SECTION_SCHEDULER = "Scheduler"
SECTION_GENERAL = "General"
_TIME_RE = re.compile(r"^(?P<hour>\d{1,2}):(?P<minute>\d{2})$")

Subscriber = Callable[[Settings, Settings], None]


def bool_text(enabled: bool) -> str:
    """Devolve "true" ou "false", como o legado grava (str(enabled).lower())."""
    return str(bool(enabled)).lower()


def valid_time(value: str) -> str:
    """Confere um horário HH:MM (00:00 a 23:59) e o devolve sem espaços; inválido levanta ValueError."""
    text = value.strip()
    match = _TIME_RE.match(text)
    if match is None or int(match["hour"]) > 23 or int(match["minute"]) > 59:
        raise ValueError(f"Horário inválido: {value!r}. Use o formato HH:MM, de 00:00 a 23:59.")
    return text


class ConfigStore:
    """Guarda a configuração atual, grava mudanças no config.ini e avisa os assinantes."""

    def __init__(self, paths: AppPaths, env: Mapping[str, str]) -> None:
        """Lê o config.ini uma vez (sem gravar nada) e guarda o instantâneo."""
        self._paths = paths
        self._env = env
        self._lock = threading.RLock()
        self._subscribers: list[Subscriber] = []
        self._pending: deque[tuple[Settings, Settings]] = deque()
        self._delivering = threading.Lock()
        self.last_write_error: str | None = None
        self._flat: dict[str, str] = parse_ini_flat(paths.config_file)
        self._settings = self._build()

    def current(self) -> Settings:
        """Devolve o instantâneo imutável atual (barato; não toca no disco)."""
        return self._settings

    def reload(self) -> Settings:
        """Lê o config.ini de novo por inteiro e avisa os assinantes se algo mudou."""
        with self._lock:
            before = self._settings
            self._flat = parse_ini_flat(self._paths.config_file)
            after = self._settings = self._build()
            self._queue(before, after)
        self._deliver()
        return after

    def set_processar_logado(self, enabled: bool) -> Settings:
        """Liga ou desliga "Processar Logado" na hora e grava em [GoogleSheets] processar_Logado."""
        saved = f"Configuração 'processar_Logado' atualizada no config.ini para {enabled}."
        failed = "Falha ao salvar 'processar_Logado' no config.ini."
        return self._change(SECTION_SHEETS, {KEY_PROCESSAR_LOGADO: bool_text(enabled)}, saved, failed)

    def set_scheduler(self, enabled: bool, start: str | None = None, end: str | None = None) -> Settings:
        """Muda o agendador na hora e grava as três chaves em [Scheduler]; horário inválido dá ValueError."""
        with self._lock:
            values = {
                "scheduler_enabled": bool_text(enabled),
                "scheduler_start": valid_time(start) if start else self._settings.scheduler_start,
                "scheduler_end": valid_time(end) if end else self._settings.scheduler_end,
            }
            window = f"{values['scheduler_start']} às {values['scheduler_end']}"
            saved = f"Configuração do Agendador salva no config.ini (Ativo: {enabled}, Janela: {window})."
            failed = "Falha ao salvar configurações do Agendador no config.ini."
            after = self._apply(SECTION_SCHEDULER, values, saved, failed)
        self._deliver()
        return after

    def set_debug(self, enabled: bool) -> Settings:
        """Liga ou desliga o modo debug na hora e grava em [General] debug."""
        saved = f"Configuração 'debug' atualizada no config.ini para {enabled}."
        failed = "Falha ao salvar 'debug' no config.ini."
        return self._change(SECTION_GENERAL, {"debug": bool_text(enabled)}, saved, failed)

    def set_values(self, section: str, values: Mapping[str, str]) -> Settings:
        """Grava as chaves no config.ini e atualiza só elas no instantâneo (o resto fica como na abertura)."""
        saved = f"Configuração salva no config.ini: {', '.join(sorted(values))}."
        return self._change(section, values, saved, "Falha ao salvar a configuração no config.ini.")

    def _change(self, section: str, values: Mapping[str, str], saved: str, failed: str) -> Settings:
        """Grava, troca o instantâneo e avisa os assinantes; `saved` e `failed` são os textos de log."""
        after = self._apply(section, values, saved, failed)
        self._deliver()
        return after

    def _apply(self, section: str, values: Mapping[str, str], saved: str, failed: str) -> Settings:
        """Grava, troca o instantâneo e enfileira o aviso dentro da trava; devolve o instantâneo novo."""
        with self._lock:
            before = self._settings
            self._persist(section, values, saved, failed)
            flat = dict(self._flat)
            flat.update({key.lower(): value.strip() for key, value in values.items()})
            self._flat = flat
            after = self._settings = self._build()
            self._queue(before, after)
            return after

    def subscribe(self, callback: Subscriber) -> Callable[[], None]:
        """Registra um assinante (antes, depois) e devolve a função que cancela a assinatura."""
        with self._lock:
            self._subscribers.append(callback)
        return lambda: self._unsubscribe(callback)

    def _unsubscribe(self, callback: Subscriber) -> None:
        """Remove um assinante, se ainda estiver registrado."""
        with self._lock:
            if callback in self._subscribers:
                self._subscribers.remove(callback)

    def _build(self) -> Settings:
        """Monta o instantâneo a partir do dicionário plano em memória e do ambiente."""
        config_file = self._paths.config_file
        return settings_from_flat(self._flat, self._env, config_file.parent, config_file.exists())

    def _persist(self, section: str, values: Mapping[str, str], saved: str, failed: str) -> None:
        """Grava no arquivo; como no legado, falha de disco vira erro em log e o valor segue valendo."""
        try:
            set_ini_values(self._paths.config_file, section, values)
        except OSError as exc:
            self.last_write_error = f"{type(exc).__name__}: {exc}"
            LOG.error(failed, extra={"dev": f"exception={self.last_write_error}"})
        else:
            self.last_write_error = None
            LOG.info(saved, extra={"dev": f"path={self._paths.config_file}"})

    def _queue(self, before: Settings, after: Settings) -> None:
        """Enfileira o aviso de uma mudança na ordem em que ela aconteceu (chamar com a trava)."""
        if before != after:
            self._pending.append((before, after))

    def _deliver(self) -> None:
        """Entrega os avisos pendentes em ordem; se outra thread já entrega, ela leva também os novos."""
        # Sem esperar: quem grava nunca fica preso atrás do assinante de outra thread (nem de si mesmo).
        while self._pending and self._delivering.acquire(blocking=False):
            try:
                self._drain()
            finally:
                self._delivering.release()

    def _drain(self) -> None:
        """Esvazia a fila de avisos, uma mudança por vez, chamando os assinantes fora da trava."""
        while True:
            with self._lock:
                if not self._pending:
                    return
                before, after = self._pending.popleft()
                subscribers = list(self._subscribers)
            self._notify(before, after, subscribers)

    def _notify(self, before: Settings, after: Settings, subscribers: list[Subscriber]) -> None:
        """Registra o que mudou (mascarado) e chama os assinantes."""
        old, new = before.masked(), after.masked()
        changes = [
            f"{name}: {old[name]!r} -> {new[name]!r}"
            for name in new
            if getattr(before, name) != getattr(after, name)
        ]
        LOG.info("Configuração alterada.", extra={"dev": "; ".join(changes), "code": CODE_CHANGED})
        for callback in subscribers:
            try:
                callback(before, after)
            except Exception:
                LOG.exception("Um assinante da configuração falhou ao receber a mudança.")

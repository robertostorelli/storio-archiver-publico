"""Configurações pela tela: chaves vivas, rede, senha (só o hash), HTTPS, níveis de log e importação."""

from __future__ import annotations

import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from storio_archiver.config.model import Settings
from storio_archiver.config.store import bool_text
from storio_archiver.logs.api import get_logger
from storio_archiver.services import settings_support as support
from storio_archiver.services import settings_texts as texts
from storio_archiver.services import tls
from storio_archiver.services.importer import CODE_FAILED, CODE_NOT_FOUND, CONFIG_NAME, import_bufalos
from storio_archiver.services.settings_log_revert import LogReverter
from storio_archiver.services.settings_network import NetworkView
from storio_archiver.services.settings_support import (
    INVALID,
    NO_CONFIG,
    SAVED,
    SECTION_LOG,
    SECTION_WEB,
    UNCHANGED,
    WRITE_FAILED,
    ServiceRuntime,
)
from storio_archiver.services.tls import TlsFiles

LOG_AREA = "services"
UI_LOG_AREA = "ui"
EVENT_TYPE = "SETTINGS"


class SettingsService:
    """Muda a configuração pela tela e entrega o retrato dela; quem confere o papel é a rota."""

    def __init__(
        self,
        runtime: ServiceRuntime,
        *,
        opener: Callable[[Path], None] | None = None,
        addresses: Callable[[], list[str]] | None = None,
    ) -> None:
        """Guarda o runtime e os pontos de troca dos testes; não assina nem lê nada."""
        self._runtime = runtime
        self._opener = opener if opener is not None else support.open_folder
        self._addresses = addresses if addresses is not None else tls.local_addresses
        self._write_lock = threading.RLock()
        self._network = NetworkView(runtime.paths, runtime.clock, self._addresses)
        self._unsubscribe: Callable[[], None] | None = None
        self._reverter = LogReverter(runtime, self.publish)

    def snapshot(self) -> dict[str, Any]:
        """Devolve o retrato das configurações (sem caminho de arquivo, hash nem texto de exceção)."""
        runtime = self._runtime
        data = support.base_snapshot(runtime.store.current(), runtime.paths.portable)
        certificate = self._network.certificate
        data["https_ready"] = certificate is not None
        data["https_fingerprint"] = certificate.fingerprint if certificate is not None else ""
        data["lan_addresses"] = list(self._network.lan_addresses)
        data["log_levels"] = dict(runtime.logging.levels())
        data["log_revert"] = self._reverter.revert.snapshot()
        data["write_failed"] = runtime.store.last_write_error is not None
        return data

    def attach(self) -> None:
        """Assina o ConfigStore e o barramento (uma vez) e calcula os endereços e o certificado."""
        self._network.refresh()
        self._reverter.attach()
        with self._write_lock:
            if self._unsubscribe is None:
                self._unsubscribe = self._runtime.store.subscribe(self._on_change)

    def detach(self) -> None:
        """Cancela as assinaturas do ConfigStore e do barramento; pode ser chamado mais de uma vez."""
        self._reverter.detach()
        with self._write_lock:
            unsubscribe, self._unsubscribe = self._unsubscribe, None
        if unsubscribe is not None:
            unsubscribe()

    def publish(self) -> None:
        """Publica "SETTINGS" agora, com o retrato inteiro; nunca levanta."""
        try:
            self._runtime.bus.publish(EVENT_TYPE, {"settings": self.snapshot()})
        except Exception as exc:
            dev = f"erro={type(exc).__name__}: {exc}"
            get_logger(LOG_AREA).warning(
                "Não foi possível publicar as configurações.", dev, code="SVC-CONFIG-PUBLISH-FAIL"
            )

    def _on_change(self, before: Settings, after: Settings) -> None:
        """Assinante do ConfigStore: toda mudança publica o retrato novo."""
        self.publish()

    def _current(self) -> Settings:
        """Devolve o instantâneo atual da configuração."""
        return self._runtime.store.current()

    def _written(self) -> str:
        """Diz como terminou a última gravação: "saved" ou "write_failed" (valeu só na memória)."""
        return SAVED if self._runtime.store.last_write_error is None else WRITE_FAILED

    def _put(self, section: str, values: dict[str, str], origin: str) -> str:
        """Grava chaves novas (o nome da chave é o do campo de Settings) só se algum valor mudou."""
        with self._write_lock:
            now = self._current()
            if not now.config_exists:
                return NO_CONFIG
            if all(support.stored_text(now, key) == value for key, value in values.items()):
                return UNCHANGED
            self._runtime.store.set_values(section, values)
            code = self._written()
        dev = f"chaves={', '.join(sorted(values))} origem='{origin}' resultado={code}"
        get_logger(LOG_AREA).info("Configuração alterada pela tela.", dev, code="SVC-CONFIG-SET")
        return code

    def _flip(self, field: str, enabled: bool, apply: Callable[[bool], Settings]) -> tuple[str, Settings]:
        """Troca um sim/não vivo se ele mudou; devolve o código e a configuração como ficou."""
        with self._write_lock:
            now = self._current()
            if not now.config_exists:
                return NO_CONFIG, now
            if getattr(now, field) == enabled:
                return UNCHANGED, now
            after = apply(enabled)
            return self._written(), after

    def set_processar_logado(self, enabled: bool, origin: str = "") -> str:
        """Liga ou desliga "Processar Logado" na hora, com a linha [CONFIG] do legado (gui.py:884-888)."""
        store = self._runtime.store
        code, _after = self._flip("processar_logado", bool(enabled), store.set_processar_logado)
        if code in (SAVED, WRITE_FAILED):
            note = texts.processar_logado_note(bool(enabled))
            get_logger(UI_LOG_AREA).info(note, f"origem='{origin}'", code="SVC-CONFIG-NOTE")
        return code

    def set_scheduler_enabled(self, enabled: bool, origin: str = "") -> str:
        """Liga ou desliga o agendador na hora, com a linha [CONFIG] do legado (gui.py:890-894)."""
        code, after = self._flip("scheduler_enabled", bool(enabled), self._runtime.store.set_scheduler)
        if code in (SAVED, WRITE_FAILED):
            note = texts.scheduler_toggle_note(bool(enabled), after.scheduler_start, after.scheduler_end)
            get_logger(UI_LOG_AREA).info(note, f"origem='{origin}'", code="SVC-CONFIG-NOTE")
        return code

    def save_scheduler(self, enabled: bool, start: str, end: str, origin: str = "") -> str:
        """Salva a janela do agendador (gui.py:899-907); horário vazio ou fora de HH:MM não grava nada."""
        code, times = self._save_times(bool(enabled), start, end)
        if code == INVALID:
            get_logger(UI_LOG_AREA).warning(
                texts.INVALID_TIME_NOTE, f"origem='{origin}'", code="SVC-CONFIG-INVALID"
            )
        elif code in (SAVED, WRITE_FAILED):
            note = texts.scheduler_saved_note(bool(enabled), times[0], times[1])
            get_logger(UI_LOG_AREA).info(note, f"origem='{origin}'", code="SVC-CONFIG-NOTE")
        return code

    def save_times_on_start(self, enabled: bool, start: str, end: str) -> str:
        """Salva os campos de horário ao iniciar (gui.py:925-928), sem as linhas [CONFIG]; vazio é pulado."""
        if not (start or "").strip() or not (end or "").strip():
            return UNCHANGED
        return self._save_times(bool(enabled), start, end)[0]

    def _save_times(self, enabled: bool, start: str, end: str) -> tuple[str, tuple[str, str]]:
        """Confere e grava agendador e janela de uma vez; devolve o código e os horários limpos."""
        times = support.clean_times(start, end)
        if times is None:
            return INVALID, ("", "")
        with self._write_lock:
            now = self._current()
            if not now.config_exists:
                return NO_CONFIG, times
            if (now.scheduler_enabled, now.scheduler_start, now.scheduler_end) == (enabled, *times):
                return UNCHANGED, times
            try:
                self._runtime.store.set_scheduler(enabled, times[0], times[1])
            except ValueError:
                return INVALID, times
            return self._written(), times

    def set_debug(self, enabled: bool, origin: str = "") -> str:
        """Liga ou desliga o modo debug na hora (grava em [General] debug)."""
        code, _after = self._flip("debug", bool(enabled), self._runtime.store.set_debug)
        if code in (SAVED, WRITE_FAILED):
            dev = f"chaves=debug origem='{origin}' resultado={code}"
            get_logger(LOG_AREA).info("Configuração alterada pela tela.", dev, code="SVC-CONFIG-SET")
        return code

    def set_language(self, language: str, origin: str = "") -> str:
        """Troca o idioma padrão da interface ("pt-BR" ou "en-US")."""
        if not support.valid_language(language):
            return INVALID
        return self._put(SECTION_WEB, {"web_language": language}, origin)

    def set_ui_scale(self, scale: int, origin: str = "") -> str:
        """Troca o tamanho da interface (90, 100, 115, 130 ou 150)."""
        if not support.valid_scale(scale):
            return INVALID
        return self._put(SECTION_WEB, {"web_ui_scale": str(scale)}, origin)

    def set_lan(self, access: bool, allow_control: bool, origin: str = "") -> str:
        """Liga ou desliga o acesso e o controle pela rede; ligar o acesso sem senha criada é recusado."""
        values = {
            "web_lan_access": bool_text(access),
            "web_lan_allow_control": bool_text(allow_control),
        }
        self._network.refresh()
        with self._write_lock:  # confere a senha e grava sem outra gravação no meio
            now = self._current()
            if now.config_exists and access and not now.web_password_hash:
                return INVALID
            return self._put(SECTION_WEB, values, origin)

    def set_password_hash(self, hashed: str, origin: str = "") -> str:
        """Guarda o hash da senha de rede (a senha em claro nunca chega aqui); formato estranho é recusado."""
        if not support.valid_hash(hashed):
            return INVALID
        had = bool(self._current().web_password_hash)
        code = self._put(SECTION_WEB, {"web_password_hash": hashed}, origin)
        if code in (SAVED, WRITE_FAILED):
            msg = "Senha de acesso pela rede trocada." if had else "Senha de acesso pela rede criada."
            get_logger(LOG_AREA).info(msg, f"origem='{origin}'", code="SVC-CONFIG-PASSWORD")
        return code

    def clear_password(self, origin: str = "") -> str:
        """Apaga a senha de rede (ninguém mais entra pela rede); não mexe em mais nada."""
        code = self._put(SECTION_WEB, {"web_password_hash": ""}, origin)
        if code in (SAVED, WRITE_FAILED):
            msg = "Senha de acesso pela rede removida."
            get_logger(LOG_AREA).info(msg, f"origem='{origin}'", code="SVC-CONFIG-PASSWORD")
        return code

    def set_https(self, enabled: bool, origin: str = "") -> str:
        """Liga ou desliga o HTTPS da rede (vale na próxima abertura)."""
        self._network.refresh()
        return self._put(SECTION_WEB, {"web_https": bool_text(enabled)}, origin)

    def set_log_level(
        self, destination: str, level: str, persist: bool = False, origin: str = "", revert_minutes: int = 0
    ) -> str:
        """Troca o nível de um destino do log; guarda no config.ini ou volta ao padrão no prazo, se pedido."""
        code = self._apply_level(destination, level, persist, origin)
        minutes = 0 if persist else revert_minutes
        return self._reverter.follow(destination, code, minutes, self._current())

    def reset_log_level(self, destination: str, origin: str = "") -> str:
        """Volta agora o destino ao nível padrão (o do config.ini); devolve saved, unchanged ou invalid."""
        return self._reverter.reset(destination, self._current(), origin)

    def _apply_level(self, destination: str, level: str, persist: bool, origin: str) -> str:
        """Troca na hora o nível de um destino do log e, se pedido, guarda no config.ini."""
        settings = self._current()
        wanted = support.clean_level(level, settings.debug)
        live = self._runtime.logging.levels()
        if not wanted or destination not in support.LOG_DESTINATIONS or destination not in live:
            return INVALID
        key = support.level_key(destination) if persist else ""
        if key and not settings.config_exists:
            return NO_CONFIG
        stored = bool(key) and getattr(settings, key) != wanted
        if live[destination] == wanted and not stored:
            return UNCHANGED
        try:
            if live[destination] != wanted:
                self._runtime.logging.set_level(destination, wanted)
        except ValueError:
            return INVALID
        code = SAVED
        if stored and self._put(SECTION_LOG, {key: wanted}, origin) == WRITE_FAILED:
            code = WRITE_FAILED
        self.publish()
        return code

    def open_data_folder(self, origin: str = "") -> str:
        """Abre a pasta de dados no gerenciador de arquivos; devolve "ok" ou "invalid" (não abriu)."""
        try:
            self._opener(self._runtime.paths.data_dir)
        except Exception as exc:
            dev = f"origem='{origin}' erro={type(exc).__name__}: {exc}"
            get_logger(LOG_AREA).warning(
                "Não foi possível abrir a pasta de dados.", dev, code="SVC-CONFIG-OPEN-FAIL"
            )
            return INVALID
        return support.OPENED

    def import_from_bufalos(self, source: str, origin: str = "") -> dict[str, Any]:
        """Importa a configuração do Bufalos (nunca sobrescreve) e relê o config.ini se ele entrou."""
        cleaned = support.clean_source(source)
        if not cleaned:
            return {"code": CODE_NOT_FOUND, "copied": [], "detail": ""}
        try:
            result = import_bufalos(Path(cleaned).expanduser(), self._runtime.paths)
        except Exception as exc:
            dev = f"origem='{origin}' erro={type(exc).__name__}: {exc}"
            get_logger(LOG_AREA).exception("A importação do Bufalos quebrou.", dev, code="SVC-IMPORT-FAIL")
            return {"code": CODE_FAILED, "copied": [], "detail": type(exc).__name__}
        if CONFIG_NAME in result["copied"]:
            self._runtime.store.reload()  # a única releitura do M2: só acontece sem config.ini antes
            self._network.refresh()
            self.publish()
        return result

    def tls_files(self) -> TlsFiles | None:
        """Devolve o certificado do HTTPS (gera se preciso); None com HTTPS ou rede desligados ou em falha."""
        settings = self._current()
        if not (settings.web_https and settings.web_lan_access):
            return None
        try:
            changed = self._network.ensure()
        except Exception as exc:
            dev = f"erro={type(exc).__name__}: {exc}"
            msg = "Não foi possível preparar o certificado do HTTPS; a escuta na rede não sobe."
            get_logger(LOG_AREA).error(msg, dev, code="SVC-TLS-FAIL")
            return None
        if changed:
            self.publish()
        return self._network.certificate

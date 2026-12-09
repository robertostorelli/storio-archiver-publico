"""Modelo imutável da configuração: os valores herdados do legado e as chaves novas."""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from typing import Any

MASK = "***"
SECRET_FIELDS = ("p5_password", "ssh_password", "web_password_hash")
ID_VISIBLE_CHARS = 4


def mask_id(value: str) -> str:
    """Mascara um identificador mantendo só os 4 primeiros caracteres."""
    if not value:
        return ""
    if len(value) <= ID_VISIBLE_CHARS * 2:
        return MASK
    return value[:ID_VISIBLE_CHARS] + MASK


@dataclass(frozen=True)
class Settings:
    """Instantâneo imutável da configuração; os padrões são os do legado."""

    # --- herdado do legado (mesmos padrões) ---
    debug: bool = False
    p5_ip: str = "192.168.1.11"
    p5_user: str = "administrador"
    p5_password: str = ""
    p5_volume: str = "/Volumes/volume_ocf"
    nsdchat_path: str = ""
    use_ssh: bool = False
    ssh_host: str = "192.168.1.11"
    ssh_port: int = 22
    ssh_user: str = "administrador"
    ssh_password: str = ""
    ssh_key_path: str = ""
    ssh_use_sudo: bool = False
    ssh_use_awsock: bool = True
    ssh_nsdchat_path: str = "/usr/local/aw/bin/nsdchat"
    spreadsheet_id: str = ""
    spreadsheet_page: str = "CLIENTE EXEMPLO"
    processar_logado: bool = False
    scheduler_enabled: bool = True
    scheduler_start: str = "21:00"
    scheduler_end: str = "06:00"
    google_creds_path: str | None = None
    lto_write_speed_mb: float = 120.0
    lto_file_overhead: float = 0.05
    env_nsdchat_path: str = ""
    # --- novo (nomes únicos; ausentes = padrão) ---
    p5_plan_id: str = "10002"
    p5_client: str = "localhost"
    web_port: int = 8765
    web_lan_access: bool = False
    web_lan_allow_control: bool = False
    web_password_hash: str = ""
    web_https: bool = False
    web_language: str = "pt-BR"
    web_ui_scale: int = 100
    log_level_ingest: str = "DEBUG"
    log_level_jsonl: str = "DEBUG"
    log_level_transcript: str = "DEBUG"
    log_max_mb: int = 10
    log_backups: int = 10
    path_map: dict[str, str] = field(default_factory=dict, hash=False)  # dict não tem hash
    # --- situação ---
    config_exists: bool = False

    def p5_config(self) -> dict[str, Any]:
        """Devolve as 14 chaves que o legado monta em main.py:163-178, na mesma ordem."""
        return {
            "ip": self.p5_ip,
            "user": self.p5_user,
            "password": self.p5_password,
            "volume": self.p5_volume,
            "nsdchat_path": self.nsdchat_path,
            "use_ssh": self.use_ssh,
            "ssh_host": self.ssh_host,
            "ssh_port": self.ssh_port,
            "ssh_user": self.ssh_user,
            "ssh_password": self.ssh_password,
            "ssh_key_path": self.ssh_key_path,
            "ssh_use_sudo": self.ssh_use_sudo,
            "ssh_use_awsock": self.ssh_use_awsock,
            "ssh_nsdchat_path": self.ssh_nsdchat_path,
        }

    def masked(self) -> dict[str, Any]:
        """Devolve todos os campos para log e tela, com os segredos trocados por "***"."""
        data: dict[str, Any] = {item.name: getattr(self, item.name) for item in fields(self)}
        for name in SECRET_FIELDS:
            data[name] = MASK if data[name] else ""
        data["spreadsheet_id"] = mask_id(self.spreadsheet_id)
        data["path_map"] = dict(self.path_map)
        return data

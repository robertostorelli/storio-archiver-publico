"""Carregador do config.ini com as mesmas regras de leitura de legado/Bufalos/src/config.py.

Paridade com o legado (arquivo:linha) -- o MESMO config.ini produz os MESMOS valores:

| Regra                         | Legado            | Aqui                                              |
|-------------------------------|-------------------|---------------------------------------------------|
| .env sem sobrescrever o       | config.py:6       | load_dotenv_into (interpolação ${VAR} igual; o    |
|   ambiente                    |                   |   ambiente vence; PYTHON_DOTENV_DISABLED vale)    |
| leitura plana, última vence   | config.py:30-41   | parse_ini_flat (mesmo ConfigParser: "=" e ":",    |
|                               |                   |   [DEFAULT], valor em várias linhas, %% e %(x)s)  |
| chaves em minúsculas          | config.py:34-41   | ID->id, Page->page, processar_Logado->minúsculas  |
| arquivo ilegível ou inválido  | config.py:43-44   | dicionário vazio (tudo no padrão) + erro em log   |
| mensagens de log da leitura   | config.py:26,42,44| mesmos textos; o detalhe vai em extra["dev"] (o   |
|                               |                   |   erro cita tipo e linha, nunca o conteúdo dela)  |
| debug                         | config.py:68      | bool; padrão false                                |
| ip, user, password, volume,   | config.py:100-104 | ausente = padrão; presente e vazio = ""           |
|   nsdchat_path                |                   |                                                   |
| use_ssh, ssh_use_sudo         | config.py:107,113 | bool; padrão false                                |
| ssh_host <- ip                | config.py:108     | ausente = valor de ip; vazio = ""                 |
| ssh_port                      | config.py:109     | int(); padrão 22                                  |
| ssh_user <- user              | config.py:110     | ausente = valor de user; vazio = ""               |
| ssh_password <- password      | config.py:111     | ausente = valor de password; vazio = ""           |
| ssh_key_path                  | config.py:112     | padrão ""                                         |
| ssh_use_awsock                | config.py:114     | bool; padrão true (vazio = false)                 |
| ssh_nsdchat_path              | config.py:115     | padrão /usr/local/aw/bin/nsdchat                  |
| ID, Page, processar_Logado    | config.py:118-120 | Page padrão "CLIENTE EXEMPLO"                     |
| scheduler_enabled             | config.py:144     | bool que aceita também "on"; padrão true          |
| scheduler_start/end           | config.py:145-146 | .strip(); padrões 21:00 e 06:00                   |
| credencial Google             | config.py:179-185 | credentials_path or credentials or json_path or   |
|                               |                   |   json or env GOOGLE_APPLICATION_CREDENTIALS      |
|                               |                   |   ("or": apelido vazio passa para o próximo)      |
| credencial relativa           | config.py:187-190 | resolvida contra a pasta do config.ini; absoluta  |
|                               |                   |   fica como foi escrita; sem expandir "~"         |
| LTO_WRITE_SPEED_MB,           | config.py:193-194 | float(); padrões 120.0 e 0.05                     |
|   LTO_FILE_OVERHEAD           |                   |                                                   |
| NSDCHAT_PATH                  | lto_writer.py:137 | env_nsdchat_path; ausente = ""                    |
| bool                          | config.py:68      | .lower() in ("true", "1", "yes")                  |

DIFERENÇAS DECLARADAS (provadas em tests/golden/test_config_golden.py):

1. ID da planilha: o legado embute um ID real como padrão (config.py:118); aqui o padrão é "".
2. Nada é gravado ao carregar: o legado cria "debug = false" no config.ini (config.py:53-66,
   reescrevendo o arquivo sem comentários) e a pasta output/ (config.py:96).
3. "%" solto: no legado a interpolação falha e a leitura para no meio (config.py:33, 43-44); aqui o
   valor é lido literal, com aviso. "%%" e "%(chave)s" válidos dão o mesmo resultado do legado.
4. ssh_port e os dois float inválidos (ou vazios): o legado cai ao abrir (config.py:109, 193-194);
   aqui valem os padrões 22, 120.0 e 0.05, com aviso.
5. Arquivo com BOM (Bloco de Notas): o legado não lê (tudo no padrão); aqui o BOM é aceito.
6. .env: o legado procura subindo a partir da pasta do config.py (ou do diretório atual, no
   executável); aqui vale só o .env da pasta de dados. Um .env ilegível é ignorado com aviso.
7. Código morto do legado que não vem para cá: name (config.py:99) e as variáveis LTO_DRIVE_PATH,
   SPREADSHEET_PATH e OUTPUT_DIR (config.py:92-94).
"""

from __future__ import annotations

import configparser
import logging
import os
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from dotenv.main import DotEnv
from dotenv.variables import parse_variables

from storio_archiver.config.coerce import to_float, to_int, warn_invalid
from storio_archiver.config.model import Settings
from storio_archiver.config.newkeys import new_fields
from storio_archiver.core.paths import AppPaths

LOG = logging.getLogger("storio.archiver.config")

CODE_LOADED = "CONFIG-LOADED"
CODE_MISSING = "CONFIG-MISSING"
TRUE_VALUES = ("true", "1", "yes")
SCHEDULER_EXTRA_TRUE = ("on",)
CREDENTIAL_ALIASES = ("credentials_path", "credentials", "json_path", "json")
ENV_GOOGLE_CREDS = "GOOGLE_APPLICATION_CREDENTIALS"
ENV_WRITE_SPEED = "LTO_WRITE_SPEED_MB"
ENV_FILE_OVERHEAD = "LTO_FILE_OVERHEAD"
ENV_NSDCHAT = "NSDCHAT_PATH"
ENV_DOTENV_DISABLED = "PYTHON_DOTENV_DISABLED"
DOTENV_DISABLED_VALUES = ("1", "true", "t", "yes", "y")
DOTENV_NAME = ".env"


def parse_bool(value: str, extra_true: tuple[str, ...] = ()) -> bool:
    """Converte texto em bool como o legado: "true", "1" ou "yes" (mais os extras), em qualquer caixa."""
    return value.lower() in TRUE_VALUES + tuple(extra_true)


def parse_ini_flat(path: Path) -> dict[str, str]:
    """Lê o config.ini como um dicionário plano com chaves em minúsculas (a última ocorrência vence)."""
    if not path.exists():
        missing = {"dev": f"base_dir={path.parent}", "code": CODE_MISSING}
        LOG.warning(f"Arquivo de configuração '{path}' não foi encontrado.", extra=missing)
        return {}
    parser = configparser.ConfigParser()
    try:
        if not parser.read(path, encoding="utf-8-sig"):
            raise OSError("não foi possível abrir o arquivo")
        flat = _flatten(parser)
    except (configparser.Error, UnicodeDecodeError, OSError) as exc:
        detail = f"path={path}, exception={_describe(exc)}"
        LOG.error("Falha ao processar arquivo config.ini.", extra={"dev": detail})
        return {}
    detail = f"path={path}, sections={parser.sections()}, total_keys={len(flat)}"
    LOG.info("Arquivo config.ini lido com sucesso.", extra={"dev": detail, "code": CODE_LOADED})
    return flat


def _describe(exc: Exception) -> str:
    """Resume o erro de leitura sem copiar o conteúdo da linha (ela pode ter uma senha)."""
    numbers = [number for number, _ in getattr(exc, "errors", [])] or [getattr(exc, "lineno", None)]
    where = ", ".join(str(number) for number in numbers if number)
    return type(exc).__name__ + (f" (linha {where})" if where else "")


def _flatten(parser: configparser.ConfigParser) -> dict[str, str]:
    """Junta todas as seções em um dicionário só, na ordem do arquivo."""
    flat: dict[str, str] = {}
    for section in parser.sections():
        for key, raw in parser.items(section, raw=True):
            flat[key.lower()] = _interpolated(parser, section, key, raw)
    return flat


def _interpolated(parser: configparser.ConfigParser, section: str, key: str, raw: str) -> str:
    """Devolve o valor com a interpolação do legado; se ela falhar ("%" solto), o valor literal."""
    try:
        return parser.get(section, key)
    except configparser.InterpolationError:
        warn_invalid(
            f"Chave '{key}' em [{section}] tem '%' fora do padrão do legado: lida como texto literal."
        )
        return raw


def load_dotenv_into(env: dict[str, str], paths: AppPaths) -> None:
    """Carrega o .env da pasta de dados em `env`, sem sobrescrever o que já está no ambiente."""
    if env.get(ENV_DOTENV_DISABLED, "").casefold() in DOTENV_DISABLED_VALUES:
        return
    dotenv_path = paths.data_dir / DOTENV_NAME
    if not dotenv_path.is_file():
        return
    try:
        pairs = list(DotEnv(dotenv_path=dotenv_path, interpolate=False, encoding="utf-8").parse())
    except (OSError, UnicodeDecodeError) as exc:
        warn_invalid(f"Arquivo .env ignorado: não foi possível ler ({type(exc).__name__}).")
        return
    for name, value in _resolve_dotenv(pairs, env).items():
        key = name.upper() if os.name == "nt" else name
        if key not in env and value is not None:
            env[key] = value


def _resolve_dotenv(pairs: Iterable[tuple[str, str | None]], env: Mapping[str, str]) -> dict[str, str | None]:
    """Expande ${VAR} como o python-dotenv faz sem sobrescrever: o ambiente vence o próprio .env."""
    resolved: dict[str, str | None] = {}
    for name, value in pairs:
        if value is None:
            resolved[name] = None
            continue
        lookup: dict[str, str | None] = {**resolved, **env}
        resolved[name] = "".join(atom.resolve(lookup) for atom in parse_variables(value))
    return resolved


def load_settings(paths: AppPaths, env: Mapping[str, str]) -> Settings:
    """Lê o config.ini e o ambiente e devolve a configuração; não grava nada."""
    flat = parse_ini_flat(paths.config_file)
    return settings_from_flat(flat, env, paths.config_file.parent, paths.config_file.exists())


def settings_from_flat(
    flat: Mapping[str, str], env: Mapping[str, str], config_dir: Path, config_exists: bool
) -> Settings:
    """Monta Settings a partir do dicionário plano e do ambiente (função pura)."""
    values: dict[str, Any] = {}
    values.update(_p5_fields(flat))
    values.update(_ssh_fields(flat, values))
    values.update(_sheet_fields(flat))
    values.update(_env_fields(env))
    values.update(new_fields(flat))
    values["google_creds_path"] = _google_creds(flat, env, config_dir)
    return Settings(**values, config_exists=config_exists)


def _p5_fields(flat: Mapping[str, str]) -> dict[str, Any]:
    """Lê debug e os dados do P5 local (config.py:68, 100-104)."""
    return {
        "debug": parse_bool(flat.get("debug", "false")),
        "p5_ip": flat.get("ip", Settings.p5_ip),
        "p5_user": flat.get("user", Settings.p5_user),
        "p5_password": flat.get("password", Settings.p5_password),
        "p5_volume": flat.get("volume", Settings.p5_volume),
        "nsdchat_path": flat.get("nsdchat_path", Settings.nsdchat_path),
    }


def _ssh_fields(flat: Mapping[str, str], p5: Mapping[str, Any]) -> dict[str, Any]:
    """Lê o SSH com os padrões encadeados nos dados do P5 (config.py:107-115)."""
    return {
        "use_ssh": parse_bool(flat.get("use_ssh", "false")),
        "ssh_host": flat.get("ssh_host", p5["p5_ip"]),
        "ssh_port": to_int(flat.get("ssh_port", "22"), Settings.ssh_port, "ssh_port"),
        "ssh_user": flat.get("ssh_user", p5["p5_user"]),
        "ssh_password": flat.get("ssh_password", p5["p5_password"]),
        "ssh_key_path": flat.get("ssh_key_path", Settings.ssh_key_path),
        "ssh_use_sudo": parse_bool(flat.get("ssh_use_sudo", "false")),
        "ssh_use_awsock": parse_bool(flat.get("ssh_use_awsock", "true")),
        "ssh_nsdchat_path": flat.get("ssh_nsdchat_path", Settings.ssh_nsdchat_path),
    }


def _sheet_fields(flat: Mapping[str, str]) -> dict[str, Any]:
    """Lê a planilha e o agendador (config.py:118-120, 144-146); o ID não tem padrão embutido."""
    return {
        "spreadsheet_id": flat.get("id", Settings.spreadsheet_id),
        "spreadsheet_page": flat.get("page", Settings.spreadsheet_page),
        "processar_logado": parse_bool(flat.get("processar_logado", "false")),
        "scheduler_enabled": parse_bool(flat.get("scheduler_enabled", "true"), SCHEDULER_EXTRA_TRUE),
        "scheduler_start": flat.get("scheduler_start", Settings.scheduler_start).strip(),
        "scheduler_end": flat.get("scheduler_end", Settings.scheduler_end).strip(),
    }


def _env_fields(env: Mapping[str, str]) -> dict[str, Any]:
    """Lê as variáveis de ambiente do legado (config.py:193-194 e lto_writer.py:137)."""
    return {
        "lto_write_speed_mb": to_float(
            env.get(ENV_WRITE_SPEED, "120.0"), Settings.lto_write_speed_mb, ENV_WRITE_SPEED
        ),
        "lto_file_overhead": to_float(
            env.get(ENV_FILE_OVERHEAD, "0.05"), Settings.lto_file_overhead, ENV_FILE_OVERHEAD
        ),
        "env_nsdchat_path": env.get(ENV_NSDCHAT) or "",
    }


def _google_creds(flat: Mapping[str, str], env: Mapping[str, str], config_dir: Path) -> str | None:
    """Escolhe a credencial Google pelos 4 apelidos e pelo ambiente (config.py:179-190)."""
    chosen: str | None = None
    for alias in CREDENTIAL_ALIASES:
        chosen = chosen or flat.get(alias)
    chosen = chosen or env.get(ENV_GOOGLE_CREDS)
    if not chosen:
        return chosen
    # Igual ao legado: sem expandir "~" (por isso não usa core.paths.resolve_relative).
    candidate = Path(chosen)
    return chosen if candidate.is_absolute() else str(config_dir / candidate)

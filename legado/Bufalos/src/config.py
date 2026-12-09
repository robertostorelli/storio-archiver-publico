import os
import configparser
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

import sys
from logger import logger

# Diretório base do projeto
if getattr(sys, 'frozen', False):
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent.parent

CONFIG_INI_PATH = BASE_DIR / "config.ini"

def parse_config_ini(filepath: Path) -> dict:
    """
    Lê o arquivo config.ini no formato padrão INI usando configparser.
    Retorna um dicionário plano para compatibilidade com as configurações existentes.
    """
    config = {}
    if not filepath.exists():
        logger.warning(f"Arquivo de configuração '{filepath}' não foi encontrado.", f"base_dir={BASE_DIR}")
        return config
        
    try:
        parser = configparser.ConfigParser()
        parser.read(filepath, encoding='utf-8')
        for section in parser.sections():
            for key, value in parser.items(section):
                if key.lower() == 'id':
                    config['ID'] = value
                elif key.lower() == 'page':
                    config['Page'] = value
                elif key.lower() == 'processar_logado':
                    config['processar_logado'] = value
                else:
                    config[key] = value
        logger.info(f"Arquivo config.ini lido com sucesso.", f"path={filepath}, sections={parser.sections()}, total_keys={len(config)}")
    except Exception as e:
        logger.error(f"Falha ao processar arquivo config.ini.", f"path={filepath}, exception={str(e)}")
        
    return config

# Carrega as configurações do arquivo config.ini
APP_CONFIG = parse_config_ini(CONFIG_INI_PATH)

# Configuração de Depuração (Debug Mode)
# Por padrão vem setado como false caso não exista no config.ini
if "debug" not in APP_CONFIG:
    try:
        parser = configparser.ConfigParser()
        if CONFIG_INI_PATH.exists():
            parser.read(CONFIG_INI_PATH, encoding='utf-8')
        if not parser.has_section("General"):
            parser.add_section("General")
        parser.set("General", "debug", "false")
        with open(CONFIG_INI_PATH, "w", encoding="utf-8") as f:
            parser.write(f)
        APP_CONFIG["debug"] = "false"
        logger.info("Chave 'debug' criada no config.ini com valor padrão 'false'.", f"path={CONFIG_INI_PATH}")
    except Exception as e_cfg:
        logger.warning(f"Não foi possível salvar 'debug=false' no config.ini: {e_cfg}", "")

DEBUG = APP_CONFIG.get("debug", "false").lower() in ("true", "1", "yes")

def set_debug(enabled: bool):
    """
    Atualiza a variável global DEBUG e persiste o valor na seção [General] do config.ini.
    """
    global DEBUG
    DEBUG = enabled
    APP_CONFIG["debug"] = str(enabled).lower()
    try:
        parser = configparser.ConfigParser()
        if CONFIG_INI_PATH.exists():
            parser.read(CONFIG_INI_PATH, encoding='utf-8')
        if not parser.has_section("General"):
            parser.add_section("General")
        parser.set("General", "debug", str(enabled).lower())
        with open(CONFIG_INI_PATH, "w", encoding="utf-8") as f:
            parser.write(f)
        logger.info(f"Configuração 'debug' atualizada no config.ini para {enabled}.", f"path={CONFIG_INI_PATH}")
    except Exception as e:
        logger.error(f"Falha ao salvar 'debug' no config.ini: {e}", "")


# Configurações de Caminhos locais
LTO_DRIVE_PATH = os.getenv("LTO_DRIVE_PATH", "T:\\")
SPREADSHEET_PATH = os.getenv("SPREADSHEET_PATH", str(BASE_DIR / "dados.xlsx"))
OUTPUT_DIR = os.getenv("OUTPUT_DIR", str(BASE_DIR / "output"))

os.makedirs(OUTPUT_DIR, exist_ok=True)

# Configurações do Archiware P5
P5_NAME = APP_CONFIG.get("name", "P5")
P5_IP = APP_CONFIG.get("ip", "192.168.1.11")
P5_USER = APP_CONFIG.get("user", "administrador")
P5_PASSWORD = APP_CONFIG.get("password", "")
P5_VOLUME = APP_CONFIG.get("volume", "/Volumes/volume_ocf")
NSDCHAT_PATH = APP_CONFIG.get("nsdchat_path", "")

# Configurações de SSH para nsdchat remoto
USE_SSH = APP_CONFIG.get("use_ssh", "false").lower() in ("true", "1", "yes")
SSH_HOST = APP_CONFIG.get("ssh_host", P5_IP)
SSH_PORT = int(APP_CONFIG.get("ssh_port", "22"))
SSH_USER = APP_CONFIG.get("ssh_user", P5_USER)
SSH_PASSWORD = APP_CONFIG.get("ssh_password", P5_PASSWORD)
SSH_KEY_PATH = APP_CONFIG.get("ssh_key_path", "")
SSH_USE_SUDO = APP_CONFIG.get("ssh_use_sudo", "false").lower() in ("true", "1", "yes")
SSH_USE_AWSOCK = APP_CONFIG.get("ssh_use_awsock", "true").lower() in ("true", "1", "yes")
SSH_NSDCHAT_PATH = APP_CONFIG.get("ssh_nsdchat_path", "/usr/local/aw/bin/nsdchat")

# Configurações do Google Sheets
SPREADSHEET_ID = APP_CONFIG.get("ID", "1Rv2s54-HBYkw8XgSbFAc2WmvDGzBfUtQ")
SPREADSHEET_PAGE = APP_CONFIG.get("Page", "CLIENTE EXEMPLO")
PROCESSAR_LOGADO = APP_CONFIG.get("processar_logado", "false").lower() in ("true", "1", "yes")

def set_processar_logado(enabled: bool):
    """
    Atualiza a variável global PROCESSAR_LOGADO e persiste o valor no config.ini.
    """
    global PROCESSAR_LOGADO
    PROCESSAR_LOGADO = enabled
    APP_CONFIG["processar_logado"] = str(enabled).lower()
    
    try:
        parser = configparser.ConfigParser()
        if CONFIG_INI_PATH.exists():
            parser.read(CONFIG_INI_PATH, encoding='utf-8')
        if not parser.has_section("GoogleSheets"):
            parser.add_section("GoogleSheets")
        parser.set("GoogleSheets", "processar_Logado", str(enabled).lower())
        with open(CONFIG_INI_PATH, "w", encoding="utf-8") as f:
            parser.write(f)
        logger.info(f"Configuração 'processar_Logado' atualizada no config.ini para {enabled}.", f"path={CONFIG_INI_PATH}, enabled={enabled}")
    except Exception as e:
        logger.error(f"Falha ao salvar 'processar_Logado' no config.ini.", f"exception={str(e)}")

# Configurações do Agendador (Scheduler)
SCHEDULER_ENABLED = APP_CONFIG.get("scheduler_enabled", "true").lower() in ("true", "1", "yes", "on")
SCHEDULER_START = APP_CONFIG.get("scheduler_start", "21:00").strip()
SCHEDULER_END = APP_CONFIG.get("scheduler_end", "06:00").strip()

def set_scheduler_config(enabled: bool, start: str = None, end: str = None):
    """
    Atualiza as configurações do Agendador e persiste os valores na seção [Scheduler] do config.ini.
    """
    global SCHEDULER_ENABLED, SCHEDULER_START, SCHEDULER_END
    SCHEDULER_ENABLED = enabled
    if start:
        SCHEDULER_START = start.strip()
    if end:
        SCHEDULER_END = end.strip()
        
    APP_CONFIG["scheduler_enabled"] = str(enabled).lower()
    APP_CONFIG["scheduler_start"] = SCHEDULER_START
    APP_CONFIG["scheduler_end"] = SCHEDULER_END
    
    try:
        parser = configparser.ConfigParser()
        if CONFIG_INI_PATH.exists():
            parser.read(CONFIG_INI_PATH, encoding='utf-8')
        if not parser.has_section("Scheduler"):
            parser.add_section("Scheduler")
        parser.set("Scheduler", "scheduler_enabled", str(enabled).lower())
        parser.set("Scheduler", "scheduler_start", SCHEDULER_START)
        parser.set("Scheduler", "scheduler_end", SCHEDULER_END)
        with open(CONFIG_INI_PATH, "w", encoding="utf-8") as f:
            parser.write(f)
        logger.info(f"Configuração do Agendador salva no config.ini (Ativo: {enabled}, Janela: {SCHEDULER_START} às {SCHEDULER_END}).", f"path={CONFIG_INI_PATH}")
    except Exception as e:
        logger.error(f"Falha ao salvar configurações do Agendador no config.ini.", f"exception={str(e)}")

# Caminho opcional para credenciais JSON do Google Sheets
GOOGLE_CREDS_PATH = (
    APP_CONFIG.get("credentials_path")
    or APP_CONFIG.get("credentials")
    or APP_CONFIG.get("json_path")
    or APP_CONFIG.get("json")
    or os.getenv("GOOGLE_APPLICATION_CREDENTIALS", None)
)

if GOOGLE_CREDS_PATH:
    creds_path = Path(GOOGLE_CREDS_PATH)
    if not creds_path.is_absolute():
        GOOGLE_CREDS_PATH = str(BASE_DIR / creds_path)

# Parâmetros de estimativa
LTO_WRITE_SPEED_MB = float(os.getenv("LTO_WRITE_SPEED_MB", "120.0"))
LTO_FILE_OVERHEAD = float(os.getenv("LTO_FILE_OVERHEAD", "0.05"))

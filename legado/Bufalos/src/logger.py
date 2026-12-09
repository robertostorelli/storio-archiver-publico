import os
import sys
import threading
from datetime import datetime
from pathlib import Path
from typing import Optional, Callable

# Determina o diretório base da aplicação
if getattr(sys, 'frozen', False):
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent.parent

LOG_FILE_PATH = BASE_DIR / "ingest.log"

class IngestLogger:
    """
    Gerenciador central de logs para o projeto Bufalos LTO Archiver.
    Formata cada log com: dd-mm-aaaa - hh-mm-ss -> [NÍVEL] Mensagem Simples | [DEV: Detalhes Técnicos]
    Grava no arquivo ingest.log e emite para o console ou GUI.
    """
    _instance = None
    _lock = threading.Lock()

    def __new__(cls, *args, **kwargs):
        with cls._lock:
            if cls._instance is None:
                cls._instance = super(IngestLogger, cls).__new__(cls)
                cls._instance._initialized = False
            return cls._instance

    def __init__(self, gui_callback: Optional[Callable[[str, str], None]] = None):
        if self._initialized:
            if gui_callback is not None:
                self.gui_callback = gui_callback
            return
            
        self.gui_callback = gui_callback
        self.log_file_path = LOG_FILE_PATH
        self._file_lock = threading.Lock()
        self._initialized = True

    def set_gui_callback(self, callback: Optional[Callable[[str, str], None]]) -> None:
        self.gui_callback = callback

    def log(self, simple_msg: str, complex_msg: str = "", level: str = "INFO") -> str:
        """
        Grava uma entrada de log no formato:
        dd-mm-aaaa - hh-mm-ss -> [NÍVEL] Mensagem Simples | [DEV: Detalhes Técnicos]
        """
        now = datetime.now()
        date_str = now.strftime("%d-%m-%Y")
        time_str = now.strftime("%H-%M-%S")
        level_upper = level.upper()

        if complex_msg and complex_msg.strip():
            content = f"{simple_msg} | [DEV: {complex_msg.strip()}]"
        else:
            content = simple_msg

        log_line = f"{date_str} - {time_str} -> [{level_upper}] {content}"

        # 1. Grava no arquivo ingest.log
        with self._file_lock:
            try:
                with open(self.log_file_path, "a", encoding="utf-8") as f:
                    f.write(log_line + "\n")
            except Exception as e:
                print(f"[ERRO LOGGER] Falha ao escrever no ingest.log: {e}", file=sys.stderr)

        # 2. Transmite para callback visual (GUI) ou Imprime no Console
        if self.gui_callback:
            try:
                self.gui_callback(log_line, level_upper)
            except Exception:
                pass
        else:
            print(log_line)

        return log_line

    def info(self, simple_msg: str, complex_msg: str = "") -> str:
        return self.log(simple_msg, complex_msg, level="INFO")

    def success(self, simple_msg: str, complex_msg: str = "") -> str:
        return self.log(simple_msg, complex_msg, level="SUCCESS")

    def warning(self, simple_msg: str, complex_msg: str = "") -> str:
        return self.log(simple_msg, complex_msg, level="WARNING")

    def error(self, simple_msg: str, complex_msg: str = "") -> str:
        return self.log(simple_msg, complex_msg, level="ERROR")

    def debug(self, simple_msg: str, complex_msg: str = "") -> str:
        return self.log(simple_msg, complex_msg, level="DEBUG")

# Instância global compartilhada
logger = IngestLogger()

def get_logger() -> IngestLogger:
    return logger

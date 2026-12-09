"""Sobe o Storio-Archiver real para o e2e do M2, sem rede: config.ini sintético e fábricas falsas.

Uso: .venv/bin/python scripts/e2e/servidor_m2.py [--port 8799]
Escreve no terminal o endereço, o token de entrada e a pasta para colar na Varredura (Y:\\ACERVO, com a
unidade Y: mapeada pelo path_map_y do config.ini para a pasta temporária; vale fora do Windows).
Para com Ctrl+C (ou SIGTERM).
"""

from __future__ import annotations

import argparse
import signal
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fabricas_falsas import FabricasFalsas, PlanilhaFalsa  # noqa: E402

from storio_archiver.app.bootstrap import build_runtime, shutdown_runtime  # noqa: E402
from storio_archiver.app.wiring import build_services  # noqa: E402
from storio_archiver.web.server import pick_port, run_server  # noqa: E402

TOKEN = "token-de-desenvolvimento"
SUBPASTAS = ("260101_ALFA", "260102_BETA", "260103_GAMA")
ACERVO = "Y:\\ACERVO"  # pasta de categoria (2 partes): a varredura lista as 3 subpastas
CONFIG = """[General]
debug = true

[P5]
ip = 192.0.2.1
user = operador
password = senha-p5-sintetica
volume = VOLUME-E2E

[GoogleSheets]
ID = ID-FALSO-PLANILHA-E2E-0000
Page = Aba de teste
processar_Logado = false

[Scheduler]
scheduler_enabled = false
scheduler_start = 21:00
scheduler_end = 06:00
"""


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Lê os argumentos da linha de comando."""
    parser = argparse.ArgumentParser(description="Servidor do e2e do M2 (sem rede, fábricas falsas).")
    parser.add_argument("--port", type=int, default=8799, help="porta preferida (cai para outra se ocupada)")
    return parser.parse_args(argv)


def prepare(folder: Path) -> Path:
    """Cria a pasta de dados com o config.ini sintético (Y: mapeada para a pasta) e o acervo."""
    data = folder / "dados"
    data.mkdir()
    (data / "config.ini").write_text(CONFIG + f"path_map_y = {folder.as_posix()}\n", encoding="utf-8")
    acervo = folder / "ACERVO"
    for name in SUBPASTAS:
        (acervo / name).mkdir(parents=True)
        (acervo / name / "video.mov").write_bytes(b"0" * 4096)
    return data


def stop_on_signal(signum: int, frame: object) -> None:
    """Trata o SIGTERM como Ctrl+C."""
    raise KeyboardInterrupt


def main(argv: list[str] | None = None) -> int:
    """Sobe o app real com as fábricas falsas e espera até Ctrl+C."""
    args = parse_args(argv)
    signal.signal(signal.SIGTERM, stop_on_signal)
    with tempfile.TemporaryDirectory(prefix="storio-archiver-e2e-") as temp:
        data = prepare(Path(temp))
        runtime = build_runtime("server", str(data), env={})
        runtime.local_token = TOKEN
        runtime.redactor.add(TOKEN)
        planilha = PlanilhaFalsa([f"{ACERVO}\\{SUBPASTAS[0]}", f"{ACERVO}\\{SUBPASTAS[1]}"])
        services = build_services(runtime, factories=FabricasFalsas(runtime, planilha))
        handle = run_server(runtime, "127.0.0.1", pick_port(args.port, "127.0.0.1"))
        services.set_listeners([{"scheme": "http", "host": "127.0.0.1", "port": handle.port, "lan": False}])
        runtime.heartbeat.start()
        print(f"URL {handle.url}", flush=True)
        print(f"TOKEN {TOKEN}", flush=True)
        print(f"ACERVO {ACERVO}", flush=True)
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            print("Encerrando.", flush=True)
        finally:
            handle.stop()
            services.shutdown()
            shutdown_runtime(runtime)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

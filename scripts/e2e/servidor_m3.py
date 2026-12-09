"""Sobe o Storio-Archiver real para o e2e do M3: o do M2 mais o catálogo alongado e a entrada pela rede.

Uso: .venv/bin/python scripts/e2e/servidor_m3.py [--port 8799] [--lang en-US] [--alongar] [--rede]
--alongar troca o catálogo de inglês por um em que toda tradução é o português 35 % mais longo.
--rede escuta em todas as interfaces, liga o acesso pela rede «somente acompanhar» com uma senha
sintética e escreve o endereço da máquina (REDE) e a senha (SENHA), para entrar por um IP que não é
127.0.0.1. Sem rede real de fora: P5 e planilha são as fábricas falsas do M2.
Para com Ctrl+C (ou SIGTERM).
"""

from __future__ import annotations

import argparse
import signal
import socket
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "tests" / "web"))

from apoio_web import stretched_locales  # noqa: E402
from fabricas_falsas import FabricasFalsas, PlanilhaFalsa  # noqa: E402
from servidor_m2 import ACERVO, SUBPASTAS, TOKEN, prepare, stop_on_signal  # noqa: E402

from storio_archiver.app.bootstrap import build_runtime, shutdown_runtime  # noqa: E402
from storio_archiver.app.wiring import build_services  # noqa: E402
from storio_archiver.web.security import hash_password  # noqa: E402
from storio_archiver.web.server import pick_port, run_server  # noqa: E402

SENHA = "senha-sintetica-do-e2e"
PROBE = ("192.0.2.1", 9)  # endereço de documentação: só escolhe a interface, nada é enviado


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Lê os argumentos da linha de comando."""
    parser = argparse.ArgumentParser(description="Servidor do e2e do M3 (sem rede de fora, fábricas falsas).")
    parser.add_argument("--port", type=int, default=8799, help="porta preferida (cai para outra se ocupada)")
    parser.add_argument("--lang", default="pt-BR", help="idioma padrão (pt-BR ou en-US)")
    parser.add_argument("--alongar", action="store_true", help="catálogo com toda tradução 35 % maior")
    parser.add_argument("--rede", action="store_true", help="escuta na rede, somente acompanhar, com senha")
    return parser.parse_args(argv)


def machine_address() -> str:
    """Descobre o endereço desta máquina na rede local (um socket UDP sem enviar nada)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(PROBE)
            return str(probe.getsockname()[0])
        except OSError:
            return "127.0.0.1"


def extra_config(args: argparse.Namespace) -> str:
    """Linhas a mais do config.ini: idioma e, com --rede, o acesso pela rede com a senha sintética."""
    lines = [f"web_language = {args.lang}"]
    if args.rede:
        lines += ["web_lan_access = true", "web_lan_allow_control = false"]
        lines.append(f"web_password_hash = {hash_password(SENHA, n=2**12)}")
    return "\n".join(lines) + "\n"


def start(args: argparse.Namespace, temp: Path) -> tuple[object, object, object]:
    """Prepara a pasta de dados, monta o runtime e os serviços e sobe o servidor."""
    data = prepare(temp)
    config = data / "config.ini"
    config.write_text(config.read_text(encoding="utf-8").replace("[P5]", extra_config(args) + "\n[P5]"))
    runtime = build_runtime("server", str(data), env={})
    runtime.local_token = TOKEN
    runtime.redactor.add(TOKEN)
    if args.alongar:
        runtime.locales_dir = stretched_locales(temp / "locales")
    planilha = PlanilhaFalsa([f"{ACERVO}\\{SUBPASTAS[0]}", f"{ACERVO}\\{SUBPASTAS[1]}"])
    services = build_services(runtime, factories=FabricasFalsas(runtime, planilha))
    host = "0.0.0.0" if args.rede else "127.0.0.1"
    handle = run_server(runtime, host, pick_port(args.port, host))
    services.set_listeners([{"scheme": "http", "host": host, "port": handle.port, "lan": args.rede}])
    runtime.heartbeat.start()
    return runtime, services, handle


def main(argv: list[str] | None = None) -> int:
    """Sobe o app real com as fábricas falsas e espera até Ctrl+C."""
    args = parse_args(argv)
    signal.signal(signal.SIGTERM, stop_on_signal)
    with tempfile.TemporaryDirectory(prefix="storio-archiver-e2e-m3-") as temp:
        runtime, services, handle = start(args, Path(temp))
        print(f"URL http://127.0.0.1:{handle.port}", flush=True)  # type: ignore[attr-defined]
        print(f"TOKEN {TOKEN}", flush=True)
        print(f"ACERVO {ACERVO}", flush=True)
        if args.rede:
            print(f"REDE http://{machine_address()}:{handle.port}", flush=True)  # type: ignore[attr-defined]
            print(f"SENHA {SENHA}", flush=True)
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            print("Encerrando.", flush=True)
        finally:
            handle.stop()  # type: ignore[attr-defined]
            services.shutdown()  # type: ignore[attr-defined]
            shutdown_runtime(runtime)  # type: ignore[arg-type]
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

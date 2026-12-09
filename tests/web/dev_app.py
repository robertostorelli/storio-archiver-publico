"""App de desenvolvimento da web: dublê do runtime, TICK e linhas de log de exemplo a cada segundo.

Uso: .venv/bin/python tests/web/dev_app.py --port 8799 [--estado gravando]
Com --estado, o retrato fica preso num estado de tests/web/estados_exemplo.py (vitrine dos estados).
"""

from __future__ import annotations

import argparse
import itertools
import signal
import sys
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from apoio_web import make_runtime, quick_hash  # noqa: E402
from estados_exemplo import ESTADOS, retrato  # noqa: E402
from fastapi import Request  # noqa: E402
from fastapi.responses import HTMLResponse  # noqa: E402

from storio_archiver.core.clock import SystemClock  # noqa: E402
from storio_archiver.web.server import ServerHandle, pick_port, run_server  # noqa: E402

DEV_TOKEN = "token-de-desenvolvimento"
DEV_PASSWORD = "senha-de-desenvolvimento"
SHOWCASE = Path(__file__).resolve().parent / "vitrine.html"
SAMPLES = (
    ("INFO", "[CONFIG] Configuração carregada | [DEV: code=CFG-LOAD-OK | chaves=41 origem=config.ini]"),
    ("DEBUG", "Conectando ao P5 por SSH | [DEV: code=SSH-CONNECT | host=192.0.2.11 porta=22 tentativa=1]"),
    ("SUCCESS", "Conexão com o P5 estabelecida | [DEV: code=P5-CONNECT-OK | duration_ms=412]"),
    ("INFO", "[AGENDADOR 24/7] Dentro da janela de gravação (21:00 às 06:00)"),
    ("TRACE", "nsdchat <- Job 11267 describe | [DEV: lote=18 bytes=64]"),
    ("INFO", "Gravando EXEMPLO_FILME_2026/DIA_03: 42,7% a 118,4 MB/s, faltam 00:37:12"),
    ("WARNING", "Fita LTO000123L9 com 6,2% de espaço livre | [DEV: code=P5-TAPE-LOW | livre_gb=742.1]"),
    ("ERROR", "Planilha não respondeu a tempo | [DEV: code=SHEETS-TIMEOUT | linha=27 duration_ms=30000]"),
    ("DEBUG", "Linha 27 da planilha relida antes do envio | [DEV: status=Processando job_id=11267]"),
    ("CRITICAL", "Volume /Volumes/exemplo fora do ar; fluxo interrompido | [DEV: code=FLOW-ABORT]"),
)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Lê os argumentos da linha de comando."""
    parser = argparse.ArgumentParser(description="App de desenvolvimento da web do Storio-Archiver.")
    parser.add_argument("--port", type=int, default=8799, help="porta preferida (cai para outra se ocupada)")
    parser.add_argument("--host", default="127.0.0.1", help="endereço de escuta")
    parser.add_argument("--lang", default="pt-BR", help="idioma padrão (pt-BR ou en-US)")
    parser.add_argument("--scale", type=int, default=100, help="tamanho da interface (90 a 150)")
    parser.add_argument("--mode", default="window", help="modo mostrado na tela (window, server, cli)")
    parser.add_argument(
        "--debug", action="store_true", help="liga o modo debug (mostra o Monitor P5 no menu)"
    )
    parser.add_argument(
        "--lan", action="store_true", help="liga o acesso pela rede, com senha de desenvolvimento"
    )
    parser.add_argument("--no-config", action="store_true", help="não cria config.ini (mostra o aviso)")
    parser.add_argument("--quiet", action="store_true", help="não publica linhas de log de exemplo")
    parser.add_argument(
        "--estado", choices=sorted(ESTADOS), default="", help="prende o retrato num estado de exemplo do M3"
    )
    return parser.parse_args(argv)


def build_dev_runtime(args: argparse.Namespace, data_dir: Path) -> SimpleNamespace:
    """Monta o dublê do runtime com relógio real e a configuração pedida."""
    if not args.no_config:
        (data_dir / "config.ini").write_text("[General]\ndebug = false\n", encoding="utf-8")
    runtime = make_runtime(
        data_dir,
        clock=SystemClock(),
        mode=args.mode,
        web_language=args.lang,
        web_ui_scale=args.scale,
        debug=args.debug,
        web_lan_access=args.lan,
        web_password_hash=quick_hash(DEV_PASSWORD) if args.lan else "",
    )
    runtime.local_token = DEV_TOKEN
    if args.estado:
        pin_state(runtime, args.estado)
    return runtime


def sample_rows(total: int) -> list[dict[str, Any]]:
    """Monta linhas sintéticas da tabela da varredura, com as três cores de linha e algumas selecionadas."""
    kinds = (
        ("indexed", "Logado (VOL01)", "Concluido", "VOL01 / 10234", "27/11/2026", "120,5 GB"),
        ("not_indexed", "Não Logado", "Não Cadastrado", "--", "--", "--"),
        ("error", "Erro P5: tempo esgotado", "Processar", "--", "--", "--"),
    )
    rows = []
    for index in range(total):
        kind, p5, sheet, tape, date, size = kinds[index % 3]
        folder = f"EXEMPLO_PROJETO_{index + 1:03d}"
        cells = [folder, p5, sheet, "98,2 GB", tape, date, size, f"Y:\\01_CLIENTE\\{folder}"]
        rows.append({"index": index, "selected": index < 3, "cells": cells, "row_class": kind})
        rows[-1]["unproven"] = index == 0
    return rows


def pin_state(runtime: SimpleNamespace, name: str) -> None:
    """Prende o retrato do dublê no estado de exemplo pedido (as linhas da varredura vêm junto)."""
    state = retrato(name)
    services = runtime.services
    services.snapshot = lambda: retrato(name)
    services.archive.snapshot = lambda: retrato(name)["flow"]
    services.scan.scan = state["scan"]
    services.scan.table = sample_rows(int(state["scan"].get("total") or 0))
    services.watch.value = state["warnings"].get("pend03")


def log_line(runtime: SimpleNamespace, level: str, text: str) -> None:
    """Publica uma linha de log no formato do ingest.log."""
    stamp = runtime.clock.now().strftime("%d-%m-%Y - %H-%M-%S")
    line = f"{stamp} -> [{level}] {text}"
    runtime.bus.publish("LOG_LINE", {"line": line, "level": level, "code": "", "area": "dev"}, topic="log")


def tick(runtime: SimpleNamespace) -> None:
    """Publica o evento de relógio, como o app fará a cada segundo."""
    now = runtime.clock.now().isoformat(timespec="seconds")
    runtime.bus.publish("TICK", {"now": now}, topic="tick")


def publish_forever(runtime: SimpleNamespace, stop: threading.Event, quiet: bool) -> None:
    """Publica TICK e uma linha de log de exemplo a cada segundo, até pedirem para parar."""
    for level, text in itertools.cycle(SAMPLES):
        tick(runtime)
        if not quiet:
            log_line(runtime, level, text)
        if stop.wait(1.0):
            return


async def showcase(request: Request) -> HTMLResponse:
    """Serve a vitrine de componentes (só existe no app de desenvolvimento)."""
    return HTMLResponse(SHOWCASE.read_text(encoding="utf-8"))


def start(args: argparse.Namespace, data_dir: Path) -> tuple[ServerHandle, threading.Event, Any]:
    """Sobe o servidor e a thread que publica os eventos de exemplo."""
    runtime = build_dev_runtime(args, data_dir)
    if not args.quiet:
        for level, text in SAMPLES * 4:
            log_line(runtime, level, text)
    handle = run_server(runtime, args.host, pick_port(args.port, args.host))
    handle.app.add_api_route("/vitrine", showcase, methods=["GET"])
    stop = threading.Event()
    worker = threading.Thread(target=publish_forever, args=(runtime, stop, args.quiet), daemon=True)
    worker.start()
    return handle, stop, runtime


def stop_on_signal(signum: int, frame: object) -> None:
    """Trata o SIGTERM como Ctrl+C, para o servidor encerrar limpo também em segundo plano."""
    raise KeyboardInterrupt


def main(argv: list[str] | None = None) -> int:
    """Roda o app de desenvolvimento até Ctrl+C (ou SIGTERM)."""
    args = parse_args(argv)
    signal.signal(signal.SIGTERM, stop_on_signal)
    with tempfile.TemporaryDirectory(prefix="storio-archiver-dev-") as folder:
        handle, stop, _runtime = start(args, Path(folder))
        print(f"Storio-Archiver (desenvolvimento) em {handle.url}", flush=True)
        print(f"Entrar como janela local: {handle.url}/entrar?token={DEV_TOKEN}", flush=True)
        if args.lan:
            print(f"Senha de rede (sintética): {DEV_PASSWORD}", flush=True)
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            print("Encerrando.", flush=True)
        finally:
            stop.set()
            handle.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

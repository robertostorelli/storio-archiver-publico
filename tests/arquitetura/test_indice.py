"""O índice de funções (docs/indice-de-funcoes.md) está em dia com o código."""

from __future__ import annotations

import subprocess
import sys

from ._comum import ROOT

SCRIPT = ROOT / "scripts" / "gerar_indice.py"
MAX_SAIDA = 6000


def test_indice_esta_em_dia() -> None:
    """Falha se scripts/gerar_indice.py --check apontar diferença entre o código e o índice."""
    feito = subprocess.run(  # noqa: S603 - comando fixo, montado aqui
        [sys.executable, "-X", "utf8", "-B", str(SCRIPT), "--check"],  # utf8: a saída tem acento
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
        check=False,
    )
    saida = (feito.stdout + feito.stderr)[-MAX_SAIDA:]
    assert feito.returncode == 0, (
        "docs/indice-de-funcoes.md está desatualizado.\n"
        "Como corrigir: rode `python scripts/gerar_indice.py` e inclua o arquivo no mesmo commit.\n"
        f"Diferença (fim da saída):\n{saida}"
    )

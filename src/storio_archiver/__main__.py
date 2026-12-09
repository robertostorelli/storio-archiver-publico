"""Permite rodar o app com "python -m storio_archiver"."""

from __future__ import annotations

import sys

from storio_archiver.app.cli import main

if __name__ == "__main__":
    sys.exit(main())

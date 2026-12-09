"""Entrada do executável de janela (sem terminal)."""

import sys

from storio_archiver.app.cli import main_window

if __name__ == "__main__":
    sys.exit(main_window())

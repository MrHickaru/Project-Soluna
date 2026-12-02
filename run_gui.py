"""Entry point for launching the Project Soluna clickable desktop GUI."""

from pathlib import Path

from soluna.interfaces.gui import run_gui


if __name__ == "__main__":
    raise SystemExit(run_gui(Path(__file__).resolve().parent))

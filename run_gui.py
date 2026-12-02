"""Entry point for launching the Project Genesis clickable desktop GUI."""

from pathlib import Path

from genesis.interfaces.gui import run_gui


if __name__ == "__main__":
    raise SystemExit(run_gui(Path(__file__).resolve().parent))

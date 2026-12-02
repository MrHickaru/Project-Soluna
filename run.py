"""Entry point for starting Project Soluna."""

import sys
from pathlib import Path

from soluna.interfaces.cli import run_cli


if __name__ == "__main__":
    raise SystemExit(run_cli(Path(__file__).resolve().parent))

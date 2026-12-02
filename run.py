"""Entry point for starting Project Genesis."""

import sys
from pathlib import Path

from genesis.interfaces.cli import run_cli


if __name__ == "__main__":
    raise SystemExit(run_cli(Path(__file__).resolve().parent))

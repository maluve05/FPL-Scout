#!/usr/bin/env python3
"""Entry point: run the CLI from the repository root.

    python run.py refresh
    python run.py team
    python run.py scout
    python run.py transfers
    python run.py captain
    python run.py fixtures
    python run.py export
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from fpl.cli import main

if __name__ == "__main__":
    sys.exit(main())

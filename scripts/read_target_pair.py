#!/usr/bin/env python3
"""Run the optical pair reader from a source checkout."""

from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from camsync_check.cli import main

    raise SystemExit(main())

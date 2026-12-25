#!/usr/bin/env python3
"""Run from an installed skill without modifying sys.path or global settings."""
from thesis_core.cli import main

if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Standalone fallback launcher: adds bundled source to path and runs TDM."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tdm.cli import main

if __name__ == "__main__":
    raise SystemExit(main())

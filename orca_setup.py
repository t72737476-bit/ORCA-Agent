#!/usr/bin/env python3
"""Orca Agent — pintu masuk perintah `orca-setup`."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from orca_agent.setup_web import run_setup

if __name__ == "__main__":
    raise SystemExit(run_setup())

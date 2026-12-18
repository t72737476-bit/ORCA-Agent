#!/usr/bin/env python3
"""Orca Agent — pintu masuk perintah `orca`."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from orca_agent.cli import main

if __name__ == "__main__":
    main()

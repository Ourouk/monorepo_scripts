#!/usr/bin/env python3
"""Shim for `devstack.py` — the package lives in ./devstack and the venv is the
manifest (rich + PyYAML). Kept as a thin entry point so existing invocations and
the test launchers keep working:

    python devstack.py          # -> devstack.main()
    python -m devstack          # equivalent
"""

from __future__ import annotations

from devstack.app import main

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nBye.")

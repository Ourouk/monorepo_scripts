"""Run the devstack TUI: python -m devstack"""

from __future__ import annotations

from .app import main

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nBye.")

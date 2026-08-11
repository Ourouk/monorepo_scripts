"""devstack — interactive Rich TUI helper for a docker compose development stack.

Profiles and services are derived from the compose file named in `stack.yaml`
(each service's `profiles:` key) — nothing is hardcoded. Run as
`python -m devstack` or via the top-level `devstack.py` shim.
"""

from __future__ import annotations

__version__ = "1.0.0"

from .app import main

__all__ = ["__version__", "main"]

#!/usr/bin/env bash
# Quick-launch devstack.py against the PProFirst sample compose file.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export STACK_CONFIG="test/stack.example2.yaml"
PY="${ROOT}/.venv/bin/python"
[[ -x "$PY" ]] || PY="python3"
exec "$PY" "$ROOT/devstack.py" "$@"

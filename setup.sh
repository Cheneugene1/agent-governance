#!/usr/bin/env bash
# One-click Agent Governance installer (Unix).
set -e
PY="$(command -v python3 || command -v python)"
if [ -z "$PY" ]; then
  echo "python3 not found — install Python 3.11+ first." >&2
  exit 1
fi
exec "$PY" "$(dirname "$0")/install.py" "$@"

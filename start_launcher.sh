#!/usr/bin/env bash
# Start the local Wildlife Alert browser launcher (no manual CLI flags needed).
set -euo pipefail
cd "$(dirname "$0")"

if [ -x ".venv/bin/python" ]; then
  PYTHON=".venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
  PYTHON="$(command -v python3)"
else
  echo "Python 3 was not found. Install Python 3 or create .venv first." >&2
  exit 1
fi

exec "$PYTHON" launcher.py "$@"

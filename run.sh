#!/usr/bin/env bash
set -e
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ -x "$ROOT/.venv/bin/python" ]; then
    PY="$ROOT/.venv/bin/python"
elif [ -x "$ROOT/../.venv/bin/python" ]; then
    PY="$ROOT/../.venv/bin/python"
else
    PY="python3"
fi

echo "Uruchamianie MaroFFB Studio z: $PY"
exec "$PY" "$ROOT/ffbGui.py" "$@"


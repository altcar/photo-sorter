#!/usr/bin/env bash
# Launch the local dashboard. No API keys, no cloud calls.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
PY=/mnt/friendly/igmlvenv/bin/python
if [[ ! -x "$PY" ]]; then
  echo "ML venv not found at $PY — edit run.sh" >&2
  exit 1
fi
cd "$ROOT"
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
exec "$PY" -m photo_sorter serve "$@"

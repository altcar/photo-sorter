#!/usr/bin/env bash
# Full local sorting pass: scan -> zero-shot labels -> embeddings -> faces
# -> lecture/event groups -> JSON export. Source directory is only read.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
PY=/mnt/friendly/igmlvenv/bin/python
cd "$ROOT"
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
exec "$PY" -m photo_sorter all "$@"

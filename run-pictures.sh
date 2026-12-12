#!/usr/bin/env bash
# Preview dashboard for the photos already in userdata/Pictures.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
exec /mnt/friendly/igmlvenv/bin/python -m photo_sorter --config config-pictures.json serve

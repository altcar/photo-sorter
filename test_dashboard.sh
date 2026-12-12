#!/usr/bin/env bash
# Quick dashboard smoke test against the sample index.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
CFG=/tmp/opencode/sample-config.json
PY=/mnt/friendly/igmlvenv/bin/python
cd "$ROOT"
HF_HOME=/mnt/friendly/hf "$PY" -m photo_sorter --config "$CFG" serve >/tmp/opencode/serve.log 2>&1 &
PID=$!
trap 'kill $PID 2>/dev/null || true' EXIT
for i in $(seq 1 30); do
  curl -fsS http://127.0.0.1:7860/api/stats >/dev/null 2>&1 && break
  sleep 1
done
echo "stats:";   curl -fsS http://127.0.0.1:7860/api/stats; echo
echo "models:";  curl -fsS http://127.0.0.1:7860/api/models; echo
echo "photos:";  curl -fsS "http://127.0.0.1:7860/api/photos?limit=2" | head -c 900; echo
echo "search:";  curl -fsS "http://127.0.0.1:7860/api/photos?q=blue%20whale&limit=2" | head -c 400; echo
echo "home:";    curl -fsS -o /dev/null -w "%{http_code}\n" http://127.0.0.1:7860/

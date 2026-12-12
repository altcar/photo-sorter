#!/usr/bin/env bash
# Verify the dashboard's model selector actually re-indexes.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
PY=/mnt/friendly/igmlvenv/bin/python
cd "$ROOT"
HF_HOME=/mnt/friendly/hf "$PY" -m photo_sorter --config /tmp/opencode/sample-config.json serve >/tmp/opencode/serve2.log 2>&1 &
PID=$!
trap 'kill $PID 2>/dev/null || true' EXIT
for i in $(seq 1 30); do curl -fsS http://127.0.0.1:7860/api/stats >/dev/null 2>&1 && break; sleep 1; done
echo "before:"; curl -fsS http://127.0.0.1:7860/api/stats; echo
JID=$(curl -fsS -X POST -H 'Content-Type: application/json' -d '{"model":"clip"}' http://127.0.0.1:7860/api/model | /usr/bin/python3 -c 'import json,sys;print(json.load(sys.stdin)["job"])')
echo "job: $JID"
for i in $(seq 1 90); do
  S=$(curl -fsS "http://127.0.0.1:7860/api/job/$JID")
  ST=$(echo "$S" | /usr/bin/python3 -c 'import json,sys;print(json.load(sys.stdin)["state"])')
  [[ "$ST" != "running" ]] && { echo "$S" | head -c 700; echo; break; }
  sleep 1
done
echo "after:"; curl -fsS http://127.0.0.1:7860/api/stats; echo

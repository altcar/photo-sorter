#!/usr/bin/env bash
set -uo pipefail
cd "$(dirname "$0")"
PY=/mnt/friendly/igmlvenv/bin/python
HF_HOME=/mnt/friendly/hf "$PY" -m photo_sorter --config config-pictures.json serve >/tmp/opencode/serve-pictures.log 2>&1 &
PID=$!
trap 'kill $PID 2>/dev/null || true' EXIT
for i in $(seq 1 30); do curl -fsS http://127.0.0.1:7861/api/stats >/dev/null 2>&1 && break; sleep 1; done
echo "stats:  $(curl -fsS http://127.0.0.1:7861/api/stats)"
echo "home:   $(curl -fsS -o /dev/null -w '%{http_code}' http://127.0.0.1:7861/)"
for q in "blue whale" "selfie" "lecture"; do
  n=$(curl -fsS -G --data-urlencode "q=$q" --data-urlencode 'limit=3' http://127.0.0.1:7861/api/photos | /usr/bin/python3 -c 'import json,sys;d=json.load(sys.stdin);print(d["total"], [i["filename"] for i in d["items"]])')
  echo "search '$q': $n"
done

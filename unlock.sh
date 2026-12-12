#!/usr/bin/env bash
# Temporarily allow writes to the source (to add/remove photos), then re-lock
# with ./protect.sh. The sorter never needs this.
set -euo pipefail
SRC="${1:-/mnt/expansion/save/backup/DCIM/Camera}"
if [[ ! -d "$SRC" ]]; then
  echo "Source not found: $SRC" >&2
  exit 1
fi
if [[ $EUID -eq 0 ]]; then
  find "$SRC" -exec chattr -i {} + 2>/dev/null || true
fi
find "$SRC" -exec chmod u+w {} +
echo "Unlocked $SRC — remember to run ./protect.sh afterwards."

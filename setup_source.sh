#!/usr/bin/env bash
# One-time helper: create the protected source tree.
# /mnt/expansion is root-owned, so this needs sudo (interactive password).
set -euo pipefail
SRC="${1:-/mnt/expansion/save/backup/DCIM/Camera}"
if [[ ! -d "$SRC" ]]; then
  sudo mkdir -p "$SRC"
  sudo chown -R "$(id -un):$(id -gn)" "$(dirname "$(dirname "$(dirname "$SRC")")")"
fi
echo "Ready: $SRC"
echo "Copy your photos in, then run: sudo ./protect.sh"

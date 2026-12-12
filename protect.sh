#!/usr/bin/env bash
# Make the photo source read-only. The sorter itself never writes there.
# Usage: sudo ./protect.sh [source_dir]
set -euo pipefail
SRC="${1:-/mnt/expansion/save/backup/DCIM/Camera}"
if [[ ! -d "$SRC" ]]; then
  echo "Source not found: $SRC" >&2
  exit 1
fi
echo "Protecting $SRC"
find "$SRC" -exec chmod a-w {} +
if [[ $EUID -eq 0 ]]; then
  if find "$SRC" -exec chattr +i {} + 2>/dev/null; then
    echo "Immutable bit (+i) set — even root cannot modify until ./unlock.sh"
  else
    echo "chattr +i not supported on this filesystem (e.g. NTFS); chmod protection is active."
  fi
else
  echo "chmod applied. Run with sudo to also set the immutable bit."
fi
echo "Done. Add photos with: ./unlock.sh ; copy files ; ./protect.sh"

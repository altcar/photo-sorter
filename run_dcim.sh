#!/usr/bin/env bash
# Full virtual sort of the 11,203-item DCIM camera-roll backup.
# Source is opened read-only; all output goes to data-dcim/.
set -euo pipefail
cd "$(dirname "$0")"
export HF_HOME=/mnt/friendly/hf
P=/mnt/friendly/igmlvenv/bin/python
C=config-dcim.json
$P -m photo_sorter --config $C scan
$P -m photo_sorter --config $C labels
$P -m photo_sorter --config $C embed --model siglip
$P -m photo_sorter --config $C groups
$P -m photo_sorter --config $C folders
$P -m photo_sorter --config $C export

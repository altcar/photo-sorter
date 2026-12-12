#!/usr/bin/env bash
# Face clustering for the DCIM index (incremental: skips already-analysed files).
set -euo pipefail
cd "$(dirname "$0")"
export HF_HOME=/mnt/friendly/hf
P=/mnt/friendly/igmlvenv/bin/python
C=config-dcim.json
$P -m photo_sorter --config $C faces
$P -m photo_sorter --config $C folders
$P -m photo_sorter --config $C export

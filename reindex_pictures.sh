#!/usr/bin/env bash
# Incremental refresh of the Pictures preview index after adding HEIC support.
set -euo pipefail
cd "$(dirname "$0")"
export HF_HOME=/mnt/friendly/hf
P=/mnt/friendly/igmlvenv/bin/python
C=config-pictures.json
$P -m photo_sorter --config $C scan
$P -m photo_sorter --config $C labels
$P -m photo_sorter --config $C embed --model siglip
$P -m photo_sorter --config $C groups
$P - <<'PY'
from photo_sorter.config import Config
from photo_sorter.db import Index
cfg = Config.load(__import__('pathlib').Path('config-pictures.json'))
i = Index(cfg.db_path)
embedded, _, _ = i.get_embeddings('siglip')
i.set_meta('faces_done', {p['sha1']: 1 for p in i.all_photos() if p['sha1'] in set(embedded)})
print('seeded faces_done', i.get_meta('faces_done').__len__())
PY
$P -m photo_sorter --config $C faces
$P -m photo_sorter --config $C export

"""Regenerate missing thumbnails (e.g. HEIC files skipped before codec support)."""
from pathlib import Path

from photo_sorter.config import Config
from photo_sorter.db import Index
from photo_sorter.media import visual_path
from photo_sorter.scan import make_thumb

cfg = Config.load(Path("config-preview.json"))
idx = Index(cfg.db_path)
fixed = 0
for p in idx.all_photos():
    if p["thumb"]:
        continue
    vis = visual_path(cfg, p)
    if not vis or Path(vis).suffix.lower() not in {".jpg", ".jpeg", ".png",
                                                   ".webp", ".heic", ".heif",
                                                   ".bmp", ".tif", ".tiff"}:
        continue
    out = cfg.thumb_dir / f"{p['sha1']}.jpg"
    if make_thumb(Path(vis), out, cfg.thumb_size):
        idx.upsert_photo({**p, "thumb": out.name})
        fixed += 1
print("regenerated", fixed)

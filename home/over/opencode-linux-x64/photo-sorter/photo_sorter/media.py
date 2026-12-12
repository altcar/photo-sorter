"""Resolve the visual representation of a record (still image or video frame)."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageStat

from .config import Config


def visual_path(cfg: Config, rec: dict) -> str | None:
    """Path to something Pillow/the vision model can open, or None for audio."""
    if rec.get("source_type") in ("music", "sound"):
        return None
    if rec.get("thumb"):
        cached = cfg.data_path / rec["thumb"]
        if cached.exists():
            # 360px JPEG thumbs (or video frames) are far cheaper to decode
            # than 8000x6000 HEIC originals and are plenty for CLIP/SigLIP.
            return str(cached)
    if rec.get("is_video"):
        frame = cfg.frames_dir / f"{rec['sha1']}.jpg"
        return str(frame) if frame.exists() else None
    return rec["path"]


def visual_variance(path: str | Path) -> float:
    """Higher = more visually interesting (used to pick folder cover photos)."""
    try:
        with Image.open(path) as im:
            im = im.convert("RGB").resize((32, 32))
            return float(sum(ImageStat.Stat(im).stddev) / 3)
    except Exception:
        return -1.0

"""Offline self-test: no model downloads, no GPU, no source photos needed."""
from __future__ import annotations

import tempfile
from datetime import datetime
from pathlib import Path

from PIL import Image

from photo_sorter.config import Config
from photo_sorter.db import Index
from photo_sorter.events import group_events
from photo_sorter.scan import classify_source, scan


def main() -> int:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        src = root / "DCIM" / "Camera"
        src.mkdir(parents=True)
        data = root / "data"
        for i, (name, colour) in enumerate([
            ("IMG_0001.jpg", (10, 90, 200)),
            ("IMG_0002.jpg", (12, 95, 205)),
            ("IMG_0003.jpg", (200, 30, 20)),
            ("Screenshot_2025-01-02.png", (255, 255, 255)),
            ("178414001_123456789_987654321_n.jpg", (20, 20, 20)),
        ]):
            Image.new("RGB", (64, 64), colour).save(src / name)
        assert classify_source(Path("Screenshot_1.png"), None, 1080, 2400) == "screenshot"
        assert classify_source(Path("178414001_1_2_n.jpg"), None, 1080, 1080) == "instagram"
        assert classify_source(Path("IMG_1234.JPG"), "Samsung", 4000, 3000) == "camera"

        cfg = Config(source_dir=str(src), data_dir=str(data), device="cpu")
        summary = scan(cfg, progress=False)
        assert summary["files"] == 5, summary
        idx = Index(cfg.db_path)
        assert idx.photo_count() == 5
        # synthesize vectors so grouping can be tested without a model
        import numpy as np
        from photo_sorter.models import vec_to_blob
        photos = idx.all_photos()
        vecs = []
        for p in photos:
            v = np.zeros(8, "float32")
            v[0 if p["filename"].startswith("IMG_00") and p["filename"] != "IMG_0003.jpg" else 1] = 1
            vecs.append((p["sha1"], vec_to_blob(v), 8))
        idx.put_embeddings("siglip", vecs)
        idx.put_labels("siglip", photos[0]["sha1"], [("lecture", 0.8)])
        idx.put_labels("siglip", photos[1]["sha1"], [("lecture", 0.75)])
        # force all timestamps into a tight window
        with idx.connect() as con:
            base = datetime(2025, 3, 4, 10, 0, 0)
            for i, p in enumerate(photos):
                con.execute("UPDATE photos SET exif_dt=? WHERE sha1=?",
                            ((base.replace(minute=i)).isoformat(), p["sha1"]))
        res = group_events(cfg, idx, "siglip")
        assert res["groups"] >= 1, res
        print("selftest OK", summary, res)


if __name__ == "__main__":
    raise SystemExit(main())

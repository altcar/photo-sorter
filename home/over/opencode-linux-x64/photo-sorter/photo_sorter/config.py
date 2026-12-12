"""Configuration for photo_sorter.

All paths are writable only under ``data_dir``.  ``source_dir`` is opened
read-only by every component; nothing in this package ever writes to it.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, asdict, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


DEFAULT_SOURCE = "/mnt/expansion/save/backup/DCIM/Camera"
DEFAULT_DATA = str(ROOT / "data")

# The three user-selectable embedding backends.  ``image_text`` means the
# model embeds images and text into one shared space.  ``text_only`` models
# need a vision helper to describe a photo before the text model embeds it.
MODEL_REGISTRY = {
    "gemma": {
        "label": "EmbeddingGemma 300M (+ local vision caption)",
        "kind": "text_only",
        "model_id": "google/embeddinggemma-300m",
        "fallback_model_id": "sentence-transformers/all-MiniLM-L6-v2",
        "dim": 768,
        "caption_model": "Salesforce/blip-image-captioning-base",
        "note": "License-gated on Hugging Face: run `hf auth login` and accept "
                "https://huggingface.co/google/embeddinggemma-300m once.",
    },
    "siglip": {
        "label": "SigLIP base patch16 224",
        "kind": "image_text",
        "model_id": "google/siglip-base-patch16-224",
        "dim": 768,
        "note": "Recommended default. Strong zero-shot image/text alignment.",
    },
    "clip": {
        "label": "OpenAI CLIP ViT-B/32",
        "kind": "image_text",
        "model_id": "openai/clip-vit-base-patch32",
        "dim": 512,
        "note": "Classic CLIP embeddings, slightly lower resolution than SigLIP.",
    },
}

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff",
              ".heic", ".heif", ".gif", ".dng"}
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm", ".hevc",
              ".h265", ".3gp", ".mts", ".m2ts"}
AUDIO_EXTS = {".mp3", ".m4a", ".aac", ".wav", ".flac", ".ogg", ".opus",
              ".aiff", ".aif"}

SCREENSHOT_HINTS = ("screenshot", "screen shot", "屏幕截图", "screenrecord",
                    "screen_shot", "capture", "截屏")
INSTAGRAM_HINTS = ("instagram", "ig_", "insta", "_n.jpg", "_n.jpeg")
CAMERA_HINTS = ("img_", "dsc_", "dscf", "pxl_", "photo_", "mvimg", "vid_",
                "2020", "2021", "2022", "2023", "2024", "2025", "2026")


@dataclass
class Config:
    source_dir: str = DEFAULT_SOURCE
    data_dir: str = DEFAULT_DATA
    model: str = "siglip"
    # label vocabulary scoring
    label_threshold: float = 0.02
    top_labels: int = 6
    # event / lecture grouping
    event_gap_minutes: int = 45
    event_min_photos: int = 2
    event_sim_threshold: float = 0.42
    near_dup_threshold: float = 0.97
    # faces
    face_min_size: int = 24
    face_cluster_threshold: float = 0.30
    # thumbnails
    thumb_size: int = 360
    # device
    device: str = "cuda"
    batch_size: int = 16
    # video / audio
    ffmpeg: str = "ffmpeg"
    ffprobe: str = "ffprobe"
    video_frame_seconds: float = 1.0
    # Full SHA-1 reads every byte; size+mtime identity is far faster on huge
    # external camera-roll archives (no content dedup in that mode).
    hash_files: bool = True
    # server
    host: str = "127.0.0.1"
    port: int = 7860
    extras: dict = field(default_factory=dict)
    _path: Path | None = field(default=None, repr=False, compare=False)

    @property
    def source_path(self) -> Path:
        return Path(self.source_dir).expanduser()

    @property
    def data_path(self) -> Path:
        return Path(self.data_dir).expanduser()

    @property
    def db_path(self) -> Path:
        return self.data_path / "index.sqlite"

    @property
    def thumb_dir(self) -> Path:
        return self.data_path / "thumbs"

    @property
    def frames_dir(self) -> Path:
        return self.data_path / "frames"

    @property
    def export_path(self) -> Path:
        return self.data_path / "export.json"

    def ensure_dirs(self) -> None:
        self.data_path.mkdir(parents=True, exist_ok=True)
        self.thumb_dir.mkdir(parents=True, exist_ok=True)
        self.frames_dir.mkdir(parents=True, exist_ok=True)

    def to_dict(self) -> dict:
        return {k: v for k, v in asdict(self).items() if not k.startswith("_")}

    @classmethod
    def load(cls, path: Path | None = None) -> "Config":
        path = path or (ROOT / "config.json")
        data = {}
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
        known = {f.name for f in cls.__dataclass_fields__.values()}  # type: ignore[attr-defined]
        kwargs = {k: v for k, v in data.items() if k in known and k != "extras"}
        kwargs["extras"] = {k: v for k, v in data.items() if k not in known}
        cfg = cls(**kwargs)
        cfg.extras.update(data.get("extras", {}))
        cfg._path = Path(path).resolve() if path else (ROOT / "config.json")
        return cfg

    def save(self, path: Path | None = None) -> None:
        # Always write back to the file this config was loaded from, so a
        # dashboard model switch cannot overwrite an unrelated config.json.
        path = path or self._path or (ROOT / "config.json")
        Path(path).write_text(json.dumps(self.to_dict(), indent=2) + "\n", encoding="utf-8")
        self._path = Path(path).resolve()


def torch_device(name: str):
    """Return a torch device, falling back to CPU when CUDA is unavailable."""
    import torch
    if name.startswith("cuda") and torch.cuda.is_available():
        return torch.device(name)
    return torch.device("cpu")

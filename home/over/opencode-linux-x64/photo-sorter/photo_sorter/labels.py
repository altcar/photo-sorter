"""Zero-shot content tagging with a fixed label vocabulary (no LLM tokens)."""
from __future__ import annotations

import logging

import numpy as np

from .config import Config
from .db import Index
from .media import visual_path
from .models import BaseBackend, load_backend

log = logging.getLogger("photo_sorter.labels")

# Deliberately broad; add your own words in config.json -> "extra_labels".
LABELS = [
    # animals / nature
    "blue whale", "whale", "dolphin", "fish", "shark", "dog", "cat", "bird",
    "horse", "cow", "insect", "butterfly", "flower", "tree", "mountain",
    "beach", "sea", "ocean", "sunset", "sunrise", "sky", "clouds", "snow",
    "rain", "forest", "garden", "plant", "river", "lake", "cactus",
    # people / moments
    "selfie", "portrait", "person", "group of people", "family", "friends",
    "baby", "child", "wedding", "birthday", "party", "concert", "festival",
    "graduation", "hug", "smiling person", "running", "cycling", "hiking",
    "swimming", "sports", "dance", "performance", "outfit", "fashion",
    "clothes", "gym", "yoga", "hiking trail",
    # university / work
    "lecture", "classroom", "university lecture hall", "whiteboard",
    "presentation slides", "professor", "student", "notebook", "textbook",
    "exam", "library", "desk", "laptop", "computer screen", "meeting",
    "conference", "office", "lab", "robot", "code on screen",
    # objects / food
    "coffee", "tea", "food", "pizza", "cake", "restaurant", "breakfast",
    "bottle", "book", "camera", "phone", "car", "bus", "train", "airplane",
    "bicycle", "boat", "house", "building", "street", "city", "bridge",
    "art", "painting", "music instrument", "violin", "guitar",
    "interior", "architecture", "room", "hotel", " cafe interior",
    # qualities / style
    "beautiful", "cute", "funny", "colorful", "black and white", "blurry",
    "dark", "bright", "aesthetic", "vintage", "minimalist", "crowded",
    "empty", "close-up", "aerial view", "reflection", "shadow",
    # source-ish
    "screenshot", "social media post", "instagram story", "text on screen",
    "chat conversation", "document", "diagram", "map",
]


def build_vocabulary(cfg: Config) -> list[str]:
    extra = cfg.extras.get("extra_labels", [])
    return list(dict.fromkeys(LABELS + list(extra)))


def prompts_for(labels: list[str]) -> list[str]:
    return [f"a photo of {lab}" for lab in labels]


def _cosine(matrix: np.ndarray, query: np.ndarray) -> np.ndarray:
    """matrix: (n, dim), query: (dim, m) -> (n, m) cosine similarities."""
    return matrix @ query


def score_labels(cfg: Config, backend: BaseBackend, photos: list[dict],
                 idx: Index, progress=True) -> dict:
    """Store top zero-shot labels per photo for the active backend."""
    vocab = build_vocabulary(cfg)
    prompts = prompts_for(vocab)
    helper = None
    if backend.kind == "text_only":
        # Gemma has no vision tower: use local SigLIP for zero-shot scoring.
        helper = load_backend(cfg, "siglip")
        vec_model = helper
    else:
        vec_model = backend
    text_vec = vec_model.embed_texts(prompts)  # (n_labels, dim)
    cap = cfg.batch_size
    done = 0
    for start in range(0, len(photos), cap):
        batch = [p for p in photos[start:start + cap] if visual_path(cfg, p)]
        paths = [visual_path(cfg, p) for p in batch]
        img_vec, keep = vec_model.embed_images(paths)
        if len(img_vec):
            sims = _cosine(img_vec, text_vec.T)  # (n_images, n_labels)
            for row, k in enumerate(keep):
                photo = batch[k]
                scores = sims[row]
                top = np.argsort(-scores)[:max(cfg.top_labels * 3, 12)]
                picked = [(vocab[j], float(scores[j])) for j in top
                          if float(scores[j]) >= cfg.label_threshold][:cfg.top_labels]
                idx.put_labels(backend.name, photo["sha1"], picked)
                if not photo.get("caption") and picked:
                    caption = "a photo of " + ", ".join(x[0] for x in picked[:3])
                    idx.update_caption(photo["sha1"], caption)
        done += len(batch)
        if progress and (done % 100 < cap or done == len(photos)):
            print(f"\r  labels {done}/{len(photos)}", end="", flush=True)
    if progress:
        print()
    if helper:
        helper.close()
    idx.set_meta(f"labels_{backend.name}", len(photos))
    return {"model": backend.name, "vocab": len(vocab), "photos": len(photos)}


def dominant_label(idx: Index, sha1s: list[str], model: str) -> str | None:
    counts: dict[str, float] = {}
    for s in sha1s:
        for lab in idx.labels_for(s, model)[:3]:
            counts[lab["label"]] = counts.get(lab["label"], 0) + lab["score"]
    if not counts:
        return None
    return max(counts, key=counts.get)

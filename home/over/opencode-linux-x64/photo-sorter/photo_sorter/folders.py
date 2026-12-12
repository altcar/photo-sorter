"""Virtual 'folders' — the Google-Photos-style stacks shown in the dashboard.

Nothing is copied or moved: each photo gets exactly one folder label in
SQLite, and the UI groups thumbnails by that label.
"""
from __future__ import annotations

from .config import Config
from .db import Index
from .media import visual_path, visual_variance
from .taxonomy import CATEGORY_DEFS, assign_categories, categorize

PHOTO_FOLDERS = [
    "Selfies & talking", "Outfits", "Food & cafés", "Nature", "Travel & vibes",
    "Aesthetic spaces", "Sport & wellness", "Music & hobby", "Work from home",
    "Text & captions", "Screenshots", "People & friends", "Lectures & study",
    "Events & moments", "Other photos",
]
VIDEO_FOLDERS = ["Talking head", "B-roll", "Screen recordings", "Music video"]
AUDIO_FOLDERS = ["Music", "Sounds"]
SPECIAL_FOLDERS = ["Duplicates"]


def _has(labs: list[str], words: tuple[str, ...]) -> bool:
    return any(any(w in lab for w in words) for lab in labs)


def assign_folder(rec: dict, labels: list[dict], dup_keys: set[str]) -> tuple[str, str]:
    sha = rec["sha1"]
    labs = [l["label"] for l in labels[:8]]
    st = rec.get("source_type") or "other"

    if sha in dup_keys:
        return "Duplicates", "special"
    if st in ("music", "sound"):
        return ("Music" if st == "music" else "Sounds"), "audio"
    if st == "screenshot":
        return "Screenshots", "video" if rec.get("is_video") else "photo"
    if rec.get("is_video"):
        if _has(labs, ("selfie", "person", "talking", "group of people", "portrait")):
            return "Talking head", "video"
        if _has(labs, ("music", "concert", "dance", "instrument")):
            return "Music video", "video"
        return "B-roll", "video"

    if _has(labs, ("selfie", "portrait", "smiling person")):
        return "Selfies & talking", "photo"
    if _has(labs, ("outfit", "fashion", "clothes")):
        return "Outfits", "photo"
    if _has(labs, ("food", "coffee", "tea", "restaurant", "breakfast", "cake", "pizza")):
        return "Food & cafés", "photo"
    if _has(labs, ("nature", "beach", "sea", "ocean", "mountain", "forest",
                   "flower", "sunset", "sky", "snow", "garden", "tree")):
        return "Nature", "photo"
    if _has(labs, ("travel", "city", "street", "airplane", "train", "hotel",
                   "bridge", "aerial view", "boat")):
        return "Travel & vibes", "photo"
    if _has(labs, ("interior", "architecture", "aesthetic", "minimalist", "room")):
        return "Aesthetic spaces", "photo"
    if _has(labs, ("sport", "gym", "yoga", "running", "cycling", "swimming", "hiking")):
        return "Sport & wellness", "photo"
    if _has(labs, ("music", "concert", "instrument", "violin", "guitar", "dance")):
        return "Music & hobby", "photo"
    if _has(labs, ("lecture", "classroom", "whiteboard", "presentation",
                   "student", "professor", "exam", "library", "textbook")):
        return "Lectures & study", "photo"
    if _has(labs, ("work", "office", "meeting", "conference", "laptop", "desk", "code")):
        return "Work from home", "photo"
    if _has(labs, ("text on screen", "document", "diagram", "map", "chat")):
        return "Text & captions", "photo"
    if st == "instagram":
        return "People & friends", "photo"
    if _has(labs, ("person", "people", "family", "friends", "baby", "child",
                   "wedding", "party", "birthday")):
        return "People & friends", "photo"
    if _has(labs, ("wedding", "birthday", "party", "graduation", "festival", "hug")):
        return "Events & moments", "photo"
    return "Other photos", "photo"


def build_folders(cfg: Config, idx: Index, model: str | None = None) -> dict:
    model = model or cfg.model
    dup_keys = set((idx.get_meta("near_duplicates", {}) or {}).keys())
    face_counts: dict[str, int] = {}
    for f in idx.all_faces():
        face_counts[f["sha1"]] = face_counts.get(f["sha1"], 0) + 1
    photos = idx.all_photos()
    assignments: list[tuple[str, str, str]] = []
    cat_rows: list[tuple[str, str]] = []
    by_folder: dict[str, list[dict]] = {}
    kinds: dict[str, str] = {}
    ranks: dict[str, float] = {}
    for p in photos:
        labels = idx.labels_for(p["sha1"], model)
        name, kind, _conf = categorize(p, labels, dup_keys,
                                       face_counts.get(p["sha1"], 0))
        assignments.append((p["sha1"], name, kind))
        by_folder.setdefault(name, []).append(p)
        kinds[name] = kind
        for c in assign_categories(p, labels, dup_keys, face_counts.get(p["sha1"], 0)):
            cat_rows.append((p["sha1"], c))
        vis = visual_path(cfg, p)
        if vis and p["sha1"] not in ranks:
            ranks[p["sha1"]] = visual_variance(vis)
    idx.set_folders(assignments)
    idx.replace_auto_categories(cat_rows, CATEGORY_DEFS)
    cover_map: dict[str, list[str]] = {}

    order = (PHOTO_FOLDERS + VIDEO_FOLDERS + AUDIO_FOLDERS + SPECIAL_FOLDERS)
    groups = []
    for name in order:
        items = by_folder.get(name, [])
        if not items:
            continue
        # Put the most visually distinct images on top of the stack so
        # blank screenshots / whiteboard shots don't hide the good covers.
        best = sorted((i for i in items if i["thumb"]),
                      key=lambda i: ranks.get(i["sha1"], -1), reverse=True)[:6]
        covers = [i["thumb"] for i in best]
        cover_map[name] = covers
        groups.append({"name": name, "kind": kinds[name], "count": len(items),
                       "covers": covers, "items": [i["sha1"] for i in items]})
    # any custom labels not in the standard order
    for name, items in by_folder.items():
        if name not in order:
            best = sorted((i for i in items if i["thumb"]),
                          key=lambda i: ranks.get(i["sha1"], -1), reverse=True)[:6]
            cover_map[name] = [i["thumb"] for i in best]
            groups.append({"name": name, "kind": kinds[name], "count": len(items),
                           "covers": cover_map[name], "items": [i["sha1"] for i in items]})
    idx.set_meta("folder_covers", cover_map)
    idx.set_meta("folders", len(groups))
    idx.set_meta("folders_model", model)
    return {"folders": len(groups), "photos": len(photos)}

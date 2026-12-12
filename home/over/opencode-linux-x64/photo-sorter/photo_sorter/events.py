"""Group photos into events (especially lectures) by time + visual similarity."""
from __future__ import annotations

from datetime import datetime, timedelta

import numpy as np

from .config import Config
from .db import Index
from .labels import dominant_label


def _parse_dt(value: str | None):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def group_events(cfg: Config, idx: Index, model: str) -> dict:
    photos = [p for p in idx.all_photos() if p.get("exif_dt")]
    sha1s, blobs, dim = idx.get_embeddings(model)
    embs = {}
    if dim:
        for s, b in zip(sha1s, blobs):
            embs[s] = np.frombuffer(b, dtype="float32", count=dim)
    idx.clear_events()
    groups: list[list[dict]] = []
    current: list[dict] = []
    prev_dt = None
    for p in photos:
        dt = _parse_dt(p["exif_dt"])
        if dt is None:
            continue
        join = False
        if current and prev_dt:
            gap = (dt - prev_dt).total_seconds() / 60
            if 0 <= gap <= cfg.event_gap_minutes:
                a, b = embs.get(current[-1]["sha1"]), embs.get(p["sha1"])
                if a is not None and b is not None:
                    sim = float(np.dot(a, b))
                    join = sim >= cfg.event_sim_threshold or gap <= cfg.event_gap_minutes / 3
                else:
                    join = gap <= cfg.event_gap_minutes / 3
        if join:
            current.append(p)
        else:
            if current:
                groups.append(current)
            current = [p]
        prev_dt = dt
    if current:
        groups.append(current)

    created = 0
    dup_map: dict[str, str] = {}
    for g in groups:
        if len(g) < cfg.event_min_photos:
            continue
        label = dominant_label(idx, [p["sha1"] for p in g], model)
        start = g[0]["exif_dt"][:10]
        end = g[-1]["exif_dt"][:10]
        lecture = bool(label and any(w in label.lower() for w in
                                     ("lecture", "classroom", "whiteboard", "presentation", "student")))
        kind = "lecture" if lecture else "event"
        name = f"{label.title() if label else 'Photos'} · {start}"
        idx.put_event(name, start, end, kind, [p["sha1"] for p in g])
        created += 1
        # near-duplicates within the event
        for i, a in enumerate(g):
            va = embs.get(a["sha1"])
            if va is None:
                continue
            for b in g[i + 1:]:
                vb = embs.get(b["sha1"])
                if vb is not None and float(np.dot(va, vb)) >= cfg.near_dup_threshold:
                    dup_map.setdefault(b["sha1"], a["sha1"])
    idx.set_meta("near_duplicates", dup_map)
    idx.set_meta("events_model", model)
    return {"groups": created, "photos_grouped": sum(
        len(g) for g in groups if len(g) >= cfg.event_min_photos),
        "near_duplicates": len(dup_map)}

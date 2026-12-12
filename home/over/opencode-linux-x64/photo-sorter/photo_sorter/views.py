"""Faceted views — the Google Photos / PhotoPrism navigation model.

All views are computed from the same read-only index; no files are moved.
Supported: timeline, people, places, daynight, labels, folders, videos,
moments (events), duplicates, media.
"""
from __future__ import annotations

from collections import defaultdict

from .config import Config
from .db import Index

ORDER_DAYPART = ["Morning", "Afternoon", "Golden hour", "Dawn", "Dusk", "Night", "Unknown"]
ORDER_MEDIA = ["camera", "instagram", "screenshot", "other", "music", "sound"]


def _group(name: str, items: list[dict], kind: str = "photo", subtitle: str = "",
           id: int | None = None) -> dict:
    return {
        "name": name, "kind": kind, "count": len(items), "subtitle": subtitle,
        "id": id,
        "covers": [i["thumb"] for i in items[:6] if i.get("thumb")],
        "items": [i["sha1"] for i in items],
    }


def build_view(cfg: Config, idx: Index, view: str) -> list[dict]:
    photos = idx.all_photos()
    if view == "categories":
        by_sha = {p["sha1"]: p for p in photos}
        defs = {d["name"]: d for d in idx.category_defs()}
        with idx.connect() as con:
            rows = con.execute("SELECT sha1,category FROM photo_categories").fetchall()
        groups: dict[str, list[dict]] = defaultdict(list)
        for r in rows:
            if r["sha1"] in by_sha:
                groups[r["category"]].append(by_sha[r["sha1"]])
        out = []
        for name, items in groups.items():
            d = defs.get(name, {})
            g = _group(name, sorted(items, key=lambda p: p["exif_dt"] or "", reverse=True),
                       d.get("kind", "photo"))
            g["color"] = d.get("color")
            out.append(g)
        special = {"Unsorted", "Duplicates"}
        return sorted(out, key=lambda g: (g["name"] in special, -g["count"]))
    if view == "folders":
        out = []
        with idx.connect() as con:
            defs = {r["name"]: r["kind"] for r in con.execute("SELECT * FROM folders")}
            rows = con.execute(
                "SELECT pf.folder AS folder, p.sha1, p.thumb FROM photo_folders pf "
                "JOIN photos p ON p.sha1=pf.sha1").fetchall()
        groups: dict[str, list[dict]] = defaultdict(list)
        by_sha = {p["sha1"]: p for p in photos}
        for r in rows:
            groups[r["folder"]].append(by_sha[r["sha1"]])
        preferred = idx.get_meta("folder_covers", {}) or {}
        for name, items in groups.items():
            g = _group(name, items, defs.get(name, "photo"))
            if preferred.get(name):
                g["covers"] = preferred[name]
            out.append(g)
        return sorted(out, key=lambda g: (g["kind"] != "photo", -g["count"]))

    if view == "timeline":
        groups: dict[str, list[dict]] = defaultdict(list)
        for p in photos:
            groups[(p["exif_dt"] or "")[:7] or "Undated"].append(p)
        return [_group(k, sorted(v, key=lambda p: p["exif_dt"]), "timeline")
                for k, v in sorted(groups.items(), reverse=True)]

    if view == "day":
        groups: dict[str, list[dict]] = defaultdict(list)
        for p in photos:
            groups[(p["exif_dt"] or "")[:10] or "Undated"].append(p)
        return [_group(k, sorted(v, key=lambda p: p["exif_dt"]), "timeline")
                for k, v in sorted(groups.items(), reverse=True)]

    if view == "people":
        out = []
        by_sha = {p["sha1"]: p for p in photos}
        faces = idx.all_faces()
        groups: dict[int, list[dict]] = defaultdict(list)
        for f in faces:
            if f["person_id"] and f["sha1"] in by_sha:
                groups[f["person_id"]].append(by_sha[f["sha1"]])
        names = {x["id"]: x["name"] for x in idx.persons()}
        for pid, items in groups.items():
            out.append(_group(names.get(pid, f"Person {pid}"), items,
                              "person", subtitle=f"person id {pid}", id=pid))
        return sorted(out, key=lambda g: -g["count"])

    if view == "places":
        groups: dict[str, list[dict]] = defaultdict(list)
        for p in photos:
            if p.get("place_name"):
                groups[p["place_name"]].append(p)
        out = [_group(k, v, "place") for k, v in groups.items()]
        return sorted(out, key=lambda g: -g["count"])

    if view == "daynight":
        groups: dict[str, list[dict]] = defaultdict(list)
        for p in photos:
            groups[p.get("time_of_day") or "Unknown"].append(p)
        return [_group(k, groups[k], "light") for k in ORDER_DAYPART if groups.get(k)]

    if view == "labels":
        groups: dict[str, list[dict]] = defaultdict(list)
        with idx.connect() as con:
            rows = con.execute("SELECT sha1,label,score FROM labels WHERE model=?",
                               (cfg.model,)).fetchall()
        by_sha = {p["sha1"]: p for p in photos}
        for r in rows:
            if r["sha1"] in by_sha and r["score"] >= 0.06:
                groups[r["label"]].append(by_sha[r["sha1"]])
        return [_group(k, v, "label") for k, v in
                sorted(groups.items(), key=lambda kv: -len(kv[1]))]

    if view == "media":
        groups: dict[str, list[dict]] = defaultdict(list)
        for p in photos:
            groups[p["source_type"] or "other"].append(p)
        return [_group(k, groups[k], "media") for k in ORDER_MEDIA if groups.get(k)]

    if view == "videos":
        groups: dict[str, list[dict]] = defaultdict(list)
        for p in photos:
            if p["is_video"]:
                groups["Videos"].append(p)
            elif p["source_type"] in ("music", "sound"):
                groups["Sounds & music"].append(p)
        return [_group(k, v, "video") for k, v in groups.items()]

    if view == "moments":
        out = []
        by_sha = {p["sha1"]: p for p in photos}
        with idx.connect() as con:
            rows = con.execute("SELECT event_id, sha1 FROM photo_events").fetchall()
            events = {e["id"]: dict(e) for e in con.execute("SELECT * FROM events")}
        groups: dict[int, list[dict]] = defaultdict(list)
        for r in rows:
            if r["sha1"] in by_sha:
                groups[r["event_id"]].append(by_sha[r["sha1"]])
        for eid, items in groups.items():
            e = events.get(eid, {})
            out.append(_group(e.get("name", f"Event {eid}"), items,
                              e.get("kind", "event"), subtitle=e.get("start_dt", ""),
                              id=eid))
        return sorted(out, key=lambda g: g["subtitle"], reverse=True)

    if view == "duplicates":
        dups = set((idx.get_meta("near_duplicates", {}) or {}).keys())
        items = [p for p in photos if p["sha1"] in dups]
        return [_group("Duplicates → trash", items, "special")] if items else []

    raise ValueError(f"unknown view {view}")

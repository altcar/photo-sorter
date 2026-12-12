"""Context facets: approximate day/night and offline reverse-geocoded places."""
from __future__ import annotations

import math
from datetime import datetime

from .config import Config
from .db import Index


def daypart(dt_iso: str | None, lat: float | None, lon: float | None) -> str:
    """Sun-elevation bucket. EXIF timestamps are treated as local solar time."""
    if not dt_iso:
        return "Unknown"
    try:
        dt = datetime.fromisoformat(dt_iso)
    except ValueError:
        return "Unknown"
    hour = dt.hour + dt.minute / 60
    elevation = None
    if lat is not None and lon is not None and -90 <= lat <= 90:
        day = dt.timetuple().tm_yday
        decl = 23.44 * math.sin(math.radians(360 * (284 + day) / 365))
        ha = math.radians(15 * (hour - 12))
        la = math.radians(lat)
        de = math.radians(decl)
        elevation = math.degrees(math.asin(max(-1, min(1,
            math.sin(la) * math.sin(de) + math.cos(la) * math.cos(de) * math.cos(ha)))))
    if elevation is None:  # no GPS: approximate from clock time
        if hour < 5 or hour >= 22:
            return "Night"
        if hour < 7:
            return "Dawn"
        if hour < 12:
            return "Morning"
        if hour < 17:
            return "Afternoon"
        if hour < 20:
            return "Golden hour"
        return "Dusk"
    if elevation < -6:
        return "Night"
    if elevation < 0:
        return "Dawn" if hour < 12 else "Dusk"
    if elevation < 12:
        return "Golden hour" if hour >= 16 or hour < 8 else "Morning"
    return "Afternoon" if hour >= 12 else "Morning"


def annotate(cfg: Config, idx: Index, precision: float = 0.05) -> dict:
    """Fill time_of_day and place_name for every photo. No network/API calls."""
    photos = idx.all_photos()
    updates = []
    coords: dict[tuple[int, int], tuple[float, float]] = {}
    for p in photos:
        part = daypart(p["exif_dt"], p["lat"], p["lon"])
        updates.append((part, p["sha1"]))
        if p["lat"] is not None and p["lon"] is not None:
            key = (round(p["lat"] / precision), round(p["lon"] / precision))
            coords.setdefault(key, (p["lat"], p["lon"]))

    names: dict[tuple[int, int], str] = {}
    if coords:
        try:
            import reverse_geocoder as rg
            results = rg.search([v for v in coords.values()], verbose=False)
            for key, res in zip(coords.keys(), results):
                city = res.get("name") or "Unknown place"
                region = res.get("admin1") or ""
                country = res.get("cc") or ""
                names[key] = ", ".join(x for x in (city, region, country) if x)
        except Exception as exc:
            print("reverse geocoding unavailable:", exc)

    place_updates = []
    for p in photos:
        if p["lat"] is not None and p["lon"] is not None:
            key = (round(p["lat"] / precision), round(p["lon"] / precision))
            place_updates.append((names.get(key, f"{p['lat']:.2f}, {p['lon']:.2f}"), p["sha1"]))
    with idx.connect() as con:
        con.executemany("UPDATE photos SET time_of_day=? WHERE sha1=?", updates)
        con.executemany("UPDATE photos SET place_name=? WHERE sha1=?", place_updates)
    idx.set_meta("places", len(names))
    return {"photos": len(photos), "dayparts": len(set(u[0] for u in updates)),
            "places": len(names)}

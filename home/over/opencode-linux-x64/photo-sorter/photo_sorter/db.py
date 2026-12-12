"""SQLite index.  Lives entirely in ``data/``; source photos are never written."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

SCHEMA = """
CREATE TABLE IF NOT EXISTS photos (
    sha1        TEXT PRIMARY KEY,
    path        TEXT NOT NULL,
    relpath     TEXT NOT NULL,
    filename    TEXT NOT NULL,
    size        INTEGER,
    mtime       REAL,
    exif_dt     TEXT,
    dt_source   TEXT,
    source_type TEXT,
    make        TEXT,
    model       TEXT,
    lat         REAL,
    lon         REAL,
    width       INTEGER,
    height      INTEGER,
    caption     TEXT,
    thumb       TEXT,
    time_of_day TEXT,
    place_name  TEXT,
    duration    REAL,
    is_video    INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_photos_dt ON photos(exif_dt);
CREATE INDEX IF NOT EXISTS idx_photos_source ON photos(source_type);

CREATE TABLE IF NOT EXISTS embeddings (
    sha1  TEXT NOT NULL,
    model TEXT NOT NULL,
    dim   INTEGER NOT NULL,
    vec   BLOB NOT NULL,
    PRIMARY KEY (sha1, model)
);

CREATE TABLE IF NOT EXISTS labels (
    sha1  TEXT NOT NULL,
    label TEXT NOT NULL,
    score REAL NOT NULL,
    model TEXT NOT NULL,
    PRIMARY KEY (sha1, label, model)
);
CREATE INDEX IF NOT EXISTS idx_labels_label ON labels(label, score);

CREATE TABLE IF NOT EXISTS persons (
    id    INTEGER PRIMARY KEY AUTOINCREMENT,
    name  TEXT NOT NULL DEFAULT 'Person'
);
CREATE TABLE IF NOT EXISTS faces (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    sha1     TEXT NOT NULL,
    person_id INTEGER,
    bbox     TEXT,
    vec      BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_faces_sha1 ON faces(sha1);

CREATE TABLE IF NOT EXISTS events (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    name     TEXT NOT NULL,
    start_dt TEXT,
    end_dt   TEXT,
    kind     TEXT,
    count    INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS photo_events (
    sha1     TEXT NOT NULL,
    event_id INTEGER NOT NULL,
    PRIMARY KEY (sha1, event_id)
);

CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS folders (
    name TEXT PRIMARY KEY,
    kind TEXT
);
CREATE TABLE IF NOT EXISTS photo_folders (
    sha1   TEXT PRIMARY KEY,
    folder TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS categories (
    name  TEXT PRIMARY KEY,
    kind  TEXT,
    color TEXT
);
CREATE TABLE IF NOT EXISTS photo_categories (
    sha1     TEXT NOT NULL,
    category TEXT NOT NULL,
    source   TEXT NOT NULL DEFAULT 'auto',
    PRIMARY KEY (sha1, category)
);
CREATE INDEX IF NOT EXISTS idx_pc_cat ON photo_categories(category);
CREATE INDEX IF NOT EXISTS idx_pc_sha ON photo_categories(sha1);
"""


class Index:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as con:
            con.executescript(SCHEMA)
            cols = {r[1] for r in con.execute("PRAGMA table_info(photos)")}
            if "duration" not in cols:
                con.execute("ALTER TABLE photos ADD COLUMN duration REAL")
            if "time_of_day" not in cols:
                con.execute("ALTER TABLE photos ADD COLUMN time_of_day TEXT")
            if "place_name" not in cols:
                con.execute("ALTER TABLE photos ADD COLUMN place_name TEXT")

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        con = sqlite3.connect(str(self.db_path), timeout=30)
        con.row_factory = sqlite3.Row
        try:
            yield con
            con.commit()
        finally:
            con.close()

    # ---- generic helpers -------------------------------------------------
    def set_meta(self, key: str, value: Any) -> None:
        with self.connect() as con:
            con.execute("INSERT OR REPLACE INTO meta(key,value) VALUES (?,?)",
                        (key, json.dumps(value)))

    def get_meta(self, key: str, default=None):
        with self.connect() as con:
            row = con.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return json.loads(row["value"]) if row else default

    # ---- photos ----------------------------------------------------------
    def upsert_photo(self, rec: dict) -> None:
        cols = ["sha1", "path", "relpath", "filename", "size", "mtime", "exif_dt",
                "dt_source", "source_type", "make", "model", "lat", "lon",
                "width", "height", "caption", "thumb", "time_of_day",
                "place_name", "duration", "is_video"]
        vals = [rec.get(c) for c in cols]
        marks = ",".join("?" for _ in cols)
        with self.connect() as con:
            con.execute(
                f"INSERT INTO photos({','.join(cols)}) VALUES ({marks}) "
                f"ON CONFLICT(sha1) DO UPDATE SET " +
                ",".join(f"{c}=excluded.{c}" for c in cols if c != "sha1"),
                vals,
            )

    def all_photos(self) -> list[dict]:
        with self.connect() as con:
            return [dict(r) for r in con.execute("SELECT * FROM photos ORDER BY exif_dt, filename")]

    def photo_count(self) -> int:
        with self.connect() as con:
            return con.execute("SELECT COUNT(*) FROM photos").fetchone()[0]

    def get_photo(self, sha1: str) -> dict | None:
        with self.connect() as con:
            row = con.execute("SELECT * FROM photos WHERE sha1=?", (sha1,)).fetchone()
        return dict(row) if row else None

    def update_caption(self, sha1: str, caption: str) -> None:
        with self.connect() as con:
            con.execute("UPDATE photos SET caption=? WHERE sha1=?", (caption, sha1))

    # ---- embeddings ------------------------------------------------------
    def put_embeddings(self, model: str, items: list[tuple[str, bytes, int]]) -> None:
        with self.connect() as con:
            con.executemany(
                "INSERT OR REPLACE INTO embeddings(sha1,model,dim,vec) VALUES (?,?,?,?)",
                [(s, model, d, v) for s, v, d in items],
            )

    def get_embeddings(self, model: str) -> tuple[list[str], list[bytes], int]:
        with self.connect() as con:
            rows = con.execute(
                "SELECT sha1, vec, dim FROM embeddings WHERE model=?", (model,)
            ).fetchall()
        if not rows:
            return [], [], 0
        return ([r["sha1"] for r in rows], [r["vec"] for r in rows], rows[0]["dim"])

    def embedding_count(self, model: str) -> int:
        with self.connect() as con:
            return con.execute(
                "SELECT COUNT(*) FROM embeddings WHERE model=?", (model,)
            ).fetchone()[0]

    def delete_embeddings(self, model: str) -> None:
        with self.connect() as con:
            con.execute("DELETE FROM embeddings WHERE model=?", (model,))

    # ---- labels ----------------------------------------------------------
    def put_labels(self, model: str, sha1: str, labels: list[tuple[str, float]]) -> None:
        with self.connect() as con:
            con.executemany(
                "INSERT OR REPLACE INTO labels(sha1,label,score,model) VALUES (?,?,?,?)",
                [(sha1, lab, float(score), model) for lab, score in labels],
            )

    def labels_for(self, sha1: str, model: str | None = None) -> list[dict]:
        with self.connect() as con:
            if model:
                rows = con.execute(
                    "SELECT label,score FROM labels WHERE sha1=? AND model=? "
                    "ORDER BY score DESC", (sha1, model)
                ).fetchall()
            else:
                rows = con.execute(
                    "SELECT label,score,model FROM labels WHERE sha1=? ORDER BY score DESC",
                    (sha1,),
                ).fetchall()
        return [dict(r) for r in rows]

    def label_models(self) -> list[str]:
        with self.connect() as con:
            return [r[0] for r in con.execute("SELECT DISTINCT model FROM labels")]

    # ---- faces -----------------------------------------------------------
    def put_faces(self, faces: list[dict]) -> None:
        with self.connect() as con:
            con.executemany(
                "INSERT INTO faces(sha1,person_id,bbox,vec) VALUES (?,?,?,?)",
                [(f["sha1"], f.get("person_id"), json.dumps(f["bbox"]), f["vec"])
                 for f in faces],
            )

    def all_faces(self) -> list[dict]:
        with self.connect() as con:
            rows = con.execute("SELECT * FROM faces").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["bbox"] = json.loads(d["bbox"]) if d["bbox"] else None
            out.append(d)
        return out

    def clear_faces(self) -> None:
        with self.connect() as con:
            con.execute("DELETE FROM faces")

    def ensure_person(self, name: str = "Person") -> int:
        with self.connect() as con:
            cur = con.execute("INSERT INTO persons(name) VALUES (?)", (name,))
            return int(cur.lastrowid)

    def rename_person(self, pid: int, name: str) -> None:
        with self.connect() as con:
            con.execute("UPDATE persons SET name=? WHERE id=?", (name, pid))

    def set_face_person(self, face_id: int, person_id: int) -> None:
        with self.connect() as con:
            con.execute("UPDATE faces SET person_id=? WHERE id=?", (person_id, face_id))

    def persons(self) -> list[dict]:
        with self.connect() as con:
            return [dict(r) for r in con.execute("SELECT * FROM persons ORDER BY id")]

    def faces_by_sha1(self, sha1: str) -> list[dict]:
        with self.connect() as con:
            rows = con.execute(
                "SELECT f.id, f.person_id, f.bbox, p.name FROM faces f "
                "LEFT JOIN persons p ON p.id=f.person_id WHERE f.sha1=?", (sha1,)
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["bbox"] = json.loads(d["bbox"]) if d["bbox"] else None
            out.append(d)
        return out

    # ---- events ----------------------------------------------------------
    def clear_events(self) -> None:
        with self.connect() as con:
            con.execute("DELETE FROM photo_events")
            con.execute("DELETE FROM events")

    def put_event(self, name: str, start_dt: str, end_dt: str, kind: str,
                  sha1s: list[str]) -> int:
        with self.connect() as con:
            cur = con.execute(
                "INSERT INTO events(name,start_dt,end_dt,kind,count) VALUES (?,?,?,?,?)",
                (name, start_dt, end_dt, kind, len(sha1s)),
            )
            eid = int(cur.lastrowid)
            con.executemany(
                "INSERT OR REPLACE INTO photo_events(sha1,event_id) VALUES (?,?)",
                [(s, eid) for s in sha1s],
            )
        return eid

    def events(self) -> list[dict]:
        with self.connect() as con:
            return [dict(r) for r in con.execute("SELECT * FROM events ORDER BY start_dt")]

    def event_for(self, sha1: str) -> dict | None:
        with self.connect() as con:
            row = con.execute(
                "SELECT e.* FROM events e JOIN photo_events pe ON pe.event_id=e.id "
                "WHERE pe.sha1=?", (sha1,)
            ).fetchone()
        return dict(row) if row else None

    # ---- virtual folders -------------------------------------------------
    def set_folders(self, assignments: list[tuple[str, str, str]]) -> None:
        """assignments: (sha1, folder_name, kind)"""
        with self.connect() as con:
            con.execute("DELETE FROM photo_folders")
            con.execute("DELETE FROM folders")
            con.executemany("INSERT OR IGNORE INTO folders(name,kind) VALUES (?,?)",
                            [(f, k) for _, f, k in assignments])
            con.executemany("INSERT OR REPLACE INTO photo_folders(sha1,folder) VALUES (?,?)",
                            [(s, f) for s, f, _ in assignments])

    def folder_of(self, sha1: str) -> str | None:
        with self.connect() as con:
            row = con.execute("SELECT folder FROM photo_folders WHERE sha1=?", (sha1,)).fetchone()
        return row[0] if row else None

    # ---- multi-category tags --------------------------------------------
    def replace_auto_categories(self, rows: list[tuple[str, str]],
                                defs: list[tuple[str, str, str]]) -> None:
        """Replace AUTO assignments, keep every MANUAL (drag/drop) assignment."""
        with self.connect() as con:
            con.execute("DELETE FROM photo_categories WHERE source='auto'")
            con.executemany("INSERT OR IGNORE INTO categories(name,kind,color) VALUES (?,?,?)",
                            defs)
            con.executemany(
                "INSERT OR IGNORE INTO photo_categories(sha1,category,source) VALUES (?,?,'auto')",
                rows)

    def ensure_category(self, name: str, kind: str = "custom") -> None:
        with self.connect() as con:
            con.execute("INSERT OR IGNORE INTO categories(name,kind) VALUES (?,?)", (name, kind))

    def add_manual(self, sha1s: list[str], category: str) -> int:
        self.ensure_category(category)
        with self.connect() as con:
            con.executemany(
                "INSERT OR REPLACE INTO photo_categories(sha1,category,source) VALUES (?,?,'manual')",
                [(s, category) for s in sha1s])
            con.execute("DELETE FROM photo_categories WHERE category='Unsorted' AND sha1 IN (%s)"
                        % ",".join("?" * len(sha1s)), sha1s)
        return len(sha1s)

    def remove_manual(self, sha1s: list[str], category: str) -> int:
        with self.connect() as con:
            con.executemany(
                "DELETE FROM photo_categories WHERE sha1=? AND category=?",
                [(s, category) for s in sha1s])
        return len(sha1s)

    def set_unsorted(self, sha1s: list[str]) -> int:
        self.ensure_category("Unsorted", "special")
        with self.connect() as con:
            con.executemany("DELETE FROM photo_categories WHERE sha1=?", [(s,) for s in sha1s])
            con.executemany(
                "INSERT INTO photo_categories(sha1,category,source) VALUES (?,'Unsorted','manual')",
                [(s,) for s in sha1s])
        return len(sha1s)

    def categories_for(self, sha1: str) -> list[str]:
        with self.connect() as con:
            return [r[0] for r in con.execute(
                "SELECT category FROM photo_categories WHERE sha1=? ORDER BY category", (sha1,))]

    def category_defs(self) -> list[dict]:
        with self.connect() as con:
            return [dict(r) for r in con.execute("SELECT * FROM categories ORDER BY name")]

    def category_counts(self) -> dict[str, int]:
        with self.connect() as con:
            return {r[0]: r[1] for r in con.execute(
                "SELECT category,COUNT(*) FROM photo_categories GROUP BY category")}

    # ---- export ----------------------------------------------------------
    def export(self) -> dict:
        photos = self.all_photos()
        labels = {m: {} for m in self.label_models()}
        with self.connect() as con:
            for row in con.execute("SELECT sha1,model,label,score FROM labels"):
                labels.setdefault(row["model"], {}).setdefault(row["sha1"], []).append(
                    {"label": row["label"], "score": round(row["score"], 4)}
                )
            events = [dict(r) for r in con.execute("SELECT * FROM events")]
            ev_by_id = {e["id"]: e for e in events}
            pe_map = {r["sha1"]: ev_by_id.get(r["event_id"]) for r in
                      con.execute("SELECT sha1,event_id FROM photo_events")}
            persons = [dict(r) for r in con.execute("SELECT * FROM persons")]
            faces: dict[str, list[dict]] = {}
            for f in con.execute("SELECT id,sha1,person_id,bbox FROM faces"):
                faces.setdefault(f["sha1"], []).append(dict(f))
            folder_map = {r["sha1"]: r["folder"] for r in
                          con.execute("SELECT sha1,folder FROM photo_folders")}
            folder_defs = [dict(r) for r in con.execute("SELECT * FROM folders")]
            cat_map: dict[str, list[str]] = {}
            for r in con.execute("SELECT sha1,category FROM photo_categories"):
                cat_map.setdefault(r["sha1"], []).append(r["category"])
            cat_defs = [dict(r) for r in con.execute("SELECT * FROM categories")]
        for p in photos:
            p["labels"] = {m: v.get(p["sha1"], []) for m, v in labels.items()}
            p["event"] = pe_map.get(p["sha1"])
            p["faces"] = faces.get(p["sha1"], [])
            p["folder"] = folder_map.get(p["sha1"])
            p["categories"] = cat_map.get(p["sha1"], [])
        return {
            "schema": 3,
            "source_read_only": True,
            "photos": photos,
            "events": events,
            "folders": folder_defs,
            "categories": cat_defs,
            "persons": persons,
        }

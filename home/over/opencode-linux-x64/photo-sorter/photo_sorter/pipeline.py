"""CLI orchestration for the local photo sorting pipeline."""
from __future__ import annotations

import argparse
import json
import logging
from datetime import datetime
from pathlib import Path

import numpy as np

from . import events as events_mod
from . import faces as faces_mod
from . import context as context_mod
from . import folders as folders_mod
from . import labels as labels_mod
from . import scan as scan_mod
from .config import MODEL_REGISTRY, Config
from .db import Index
from .media import visual_path
from .models import load_backend

log = logging.getLogger("photo_sorter")


def caption_all(cfg: Config, idx: Index, backend, progress=True) -> int:
    """For text-only backends, describe each photo locally once and cache it."""
    if backend.kind != "text_only":
        return 0
    todo = [p for p in idx.all_photos() if not p.get("caption")]
    made = 0
    for i, p in enumerate(todo, 1):
        cap = backend.caption(p["path"])
        if cap:
            idx.update_caption(p["sha1"], cap)
            made += 1
        if progress and i % 20 == 0:
            print(f"\r  captions {i}/{len(todo)}", end="", flush=True)
    if progress and todo:
        print()
    return made


def embed(cfg: Config, model: str | None = None, force: bool = False,
          progress=True) -> dict:
    model = model or cfg.model
    idx = Index(cfg.db_path)
    photos = idx.all_photos()
    if not photos:
        raise RuntimeError("No photos indexed. Run `scan` first.")
    backend = load_backend(cfg, model)
    if getattr(backend, "used_fallback", False):
        idx.set_meta("gemma_fallback", True)
        model = backend.name  # 'gemma' remains the UI name; fallback is transparent
    done_sha1s = set()
    if not force:
        existing, _, _ = idx.get_embeddings(model)
        done_sha1s = set(existing)
    todo = [p for p in photos if p["sha1"] not in done_sha1s]
    made = 0
    if todo:
        caption_all(cfg, idx, backend, progress)
        photos = idx.all_photos()
        todo = [p for p in photos if p["sha1"] not in done_sha1s]
        start = 0
        chunk = max(cfg.batch_size * 4, 64)
        while start < len(todo):
            batch = [p for p in todo[start:start + chunk] if visual_path(cfg, p)]
            paths = [visual_path(cfg, p) for p in batch]
            captions = [p.get("caption") for p in batch]
            vecs, keep = backend.embed_images(paths, captions)
            items = [(batch[k]["sha1"], vecs[i].tobytes(), backend.dim)
                     for i, k in enumerate(keep)]
            idx.put_embeddings(model, items)
            made += len(items)
            start += len(batch)
            if progress:
                print(f"\r  embeddings {min(start, len(todo))}/{len(todo)}", end="", flush=True)
        if progress:
            print()
    backend.close()
    idx.set_meta(f"embedded_{model}", idx.embedding_count(model))
    idx.set_meta("active_model", model)
    return {"model": model, "embedded": made, "total": idx.embedding_count(model),
            "dim": backend.dim}


def relabel(cfg: Config, model: str | None = None) -> dict:
    model = model or cfg.model
    idx = Index(cfg.db_path)
    backend = load_backend(cfg, model, allow_fallback=True)
    result = labels_mod.score_labels(cfg, backend, idx.all_photos(), idx)
    backend.close()
    return result


def faces(cfg: Config) -> dict:
    return faces_mod.detect_faces(cfg, Index(cfg.db_path))


def groups(cfg: Config) -> dict:
    return events_mod.group_events(cfg, Index(cfg.db_path), cfg.model)


def context(cfg: Config) -> dict:
    return context_mod.annotate(cfg, Index(cfg.db_path))


def folders(cfg: Config) -> dict:
    return folders_mod.build_folders(cfg, Index(cfg.db_path))


def export(cfg: Config) -> dict:
    idx = Index(cfg.db_path)
    data = idx.export()
    cfg.export_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"path": str(cfg.export_path), "photos": len(data["photos"]),
            "events": len(data["events"])}


def search(cfg: Config, query: str, model: str | None = None, top_k: int = 24) -> list[dict]:
    model = model or cfg.model
    idx = Index(cfg.db_path)
    sha1s, blobs, dim = idx.get_embeddings(model)
    if not sha1s:
        return []
    mat = np.stack([np.frombuffer(b, dtype="float32", count=dim) for b in blobs])
    backend = load_backend(cfg, model)
    q = backend.embed_texts([query])[0]
    backend.close()
    sims = mat @ q
    order = np.argsort(-sims)[:top_k]
    out = []
    for j in order:
        p = idx.get_photo(sha1s[j])
        if p:
            out.append({"sha1": p["sha1"], "score": float(sims[j]),
                        "filename": p["filename"], "thumb": p["thumb"],
                        "caption": p["caption"], "source_type": p["source_type"]})
    return out


def run_all(cfg: Config, do_faces=True, do_groups=True) -> dict:
    cfg.ensure_dirs()
    out = {"scan": scan_mod.scan(cfg), "labels": relabel(cfg),
           "embeddings": embed(cfg)}
    if do_faces:
        try:
            out["faces"] = faces(cfg)
        except Exception as exc:
            out["faces"] = {"error": str(exc)}
    if do_groups:
        out["groups"] = groups(cfg)
    out["context"] = context(cfg)
    out["folders"] = folders(cfg)
    out["export"] = export(cfg)
    return out


# ---- CLI ------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="photo-sorter",
                                description="Local GPU photo sorter — originals stay read-only")
    p.add_argument("--config", default=None, help="path to config.json")
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("scan", help="index media + EXIF + thumbnails (read-only source)")
    sub.add_parser("labels", help="zero-shot content labels")
    e = sub.add_parser("embed", help="compute embeddings for the selected model")
    e.add_argument("--model", choices=list(MODEL_REGISTRY), default=None)
    e.add_argument("--force", action="store_true")
    sub.add_parser("faces", help="detect faces and cluster into people")
    sub.add_parser("groups", help="group lecture/event photos by time + similarity")
    sub.add_parser("folders", help="build Google-Photos-style virtual folder stacks")
    sub.add_parser("context", help="annotate day/night and reverse-geocoded places")
    sub.add_parser("export", help="write data/export.json")
    s = sub.add_parser("search", help="semantic search")
    s.add_argument("query")
    s.add_argument("--model", choices=list(MODEL_REGISTRY), default=None)
    s.add_argument("-k", type=int, default=24)
    a = sub.add_parser("all", help="run scan -> labels -> embed -> faces -> groups -> export")
    a.add_argument("--no-faces", action="store_true")
    a.add_argument("--no-groups", action="store_true")
    sub.add_parser("serve", help="start the preview dashboard")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(levelname)s %(name)s: %(message)s")
    from pathlib import Path as _P
    cfg = Config.load(_P(args.config) if args.config else None)
    cfg.ensure_dirs()
    started = datetime.now()
    if args.cmd == "scan":
        result = scan_mod.scan(cfg)
    elif args.cmd == "labels":
        result = relabel(cfg)
    elif args.cmd == "embed":
        result = embed(cfg, args.model, args.force)
    elif args.cmd == "faces":
        result = faces(cfg)
    elif args.cmd == "groups":
        result = groups(cfg)
    elif args.cmd == "folders":
        result = folders(cfg)
    elif args.cmd == "context":
        result = context(cfg)
    elif args.cmd == "export":
        result = export(cfg)
    elif args.cmd == "search":
        result = search(cfg, args.query, args.model, args.k)
    elif args.cmd == "all":
        result = run_all(cfg, not args.no_faces, not args.no_groups)
    elif args.cmd == "serve":
        from .web import run_server
        run_server(cfg)
        return 0
    else:
        raise SystemExit(f"unknown command {args.cmd}")
    print(json.dumps(result, indent=2, default=str))
    print(f"done in {(datetime.now() - started).total_seconds():.1f}s")
    return 0

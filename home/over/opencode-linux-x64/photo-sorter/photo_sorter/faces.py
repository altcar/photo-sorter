"""Local face detection, embedding and clustering. No cloud face API."""
from __future__ import annotations

import logging

import numpy as np
import torch

from .config import Config, torch_device
from .db import Index
from .media import visual_path
from .models import _open_image

log = logging.getLogger("photo_sorter.faces")


def _cluster(vectors: np.ndarray, threshold: float) -> np.ndarray:
    """Greedy cosine clustering (no heavy dependency). Returns ids 0..k-1."""
    n = len(vectors)
    if n == 0:
        return np.array([], dtype=int)
    vecs = vectors / (np.linalg.norm(vectors, axis=1, keepdims=True) + 1e-9)
    ids = np.full(n, -1, dtype=int)
    centres: list[np.ndarray] = []
    cid = 0
    for i in range(n):
        if not centres:
            centres.append(vecs[i].copy()); ids[i] = cid; cid += 1
            continue
        mats = np.stack(centres)
        sims = mats @ vecs[i]
        best = int(np.argmax(sims))
        if float(sims[best]) >= 1.0 - threshold:
            ids[i] = best
            centres[best] = (centres[best] * np.count_nonzero(ids == best) + vecs[i]) / (
                np.count_nonzero(ids == best) + 1)
            centres[best] /= np.linalg.norm(centres[best]) + 1e-9
        else:
            centres.append(vecs[i].copy()); ids[i] = cid; cid += 1
    return ids


def detect_faces(cfg: Config, idx: Index, progress=True, force=False) -> dict:
    try:
        from facenet_pytorch import InceptionResnetV1, MTCNN
    except ImportError as exc:
        raise RuntimeError(
            "facenet-pytorch is required for face clustering: "
            "pip install facenet-pytorch"
        ) from exc
    device = torch_device(cfg.device)
    mtcnn = MTCNN(min_face_size=cfg.face_min_size, device=device,
                  keep_all=True, post_process=True)
    embedder = InceptionResnetV1(pretrained="vggface2", classify=False).to(device).eval()
    done_before: dict = idx.get_meta("faces_done", {}) if not force else {}
    photos = [p for p in idx.all_photos()
              if not p["is_video"] and p["source_type"] not in ("music", "sound")
              and p["sha1"] not in done_before]
    records: list[dict] = []
    done = 0
    for p in photos:
        vis = visual_path(cfg, p)
        im = _open_image(vis) if vis else None
        if im is None:
            continue
        with torch.no_grad():
            boxes, probs = mtcnn.detect(im)
        if boxes is None:
            done += 1
            continue
        faces = []
        for box, prob in zip(boxes, probs if probs is not None else [1.0] * len(boxes)):
            x1, y1, x2, y2 = [int(v) for v in box]
            if (x2 - x1) < cfg.face_min_size or (y2 - y1) < cfg.face_min_size:
                continue
            crop = im.crop((max(0, x1), max(0, y1), x2, y2))
            from torchvision import transforms
            tf = transforms.Compose([transforms.Resize((160, 160)),
                                     transforms.ToTensor(),
                                     transforms.Normalize([0.5] * 3, [0.5] * 3)])
            with torch.no_grad():
                vec = embedder(tf(crop).unsqueeze(0).to(device)).cpu().numpy().astype("float32")[0]
            faces.append({"sha1": p["sha1"], "bbox": [x1, y1, x2, y2],
                          "vec": vec.tobytes(), "prob": float(prob)})
        records.extend(faces)
        done += 1
        if progress and done % 50 == 0:
            print(f"\r  faces {done}/{len(photos)}", end="", flush=True)
    if progress:
        print()
    with idx.connect() as con:
        for p in photos:
            con.execute("DELETE FROM faces WHERE sha1=?", (p["sha1"],))
    if records:
        mat = np.stack([np.frombuffer(f["vec"], dtype="float32") for f in records])
        clusters = _cluster(mat, cfg.face_cluster_threshold)
        offset = len(idx.persons())
        for cid in range(int(clusters.max()) + 1):
            if offset + cid >= len(idx.persons()):
                idx.ensure_person(f"Person {offset + cid + 1}")
        for f, cid in zip(records, clusters):
            f["person_id"] = int(cid) + offset + 1
        idx.put_faces(records)
    done_before.update({p["sha1"]: 1 for p in photos})
    idx.set_meta("faces_done", done_before)
    idx.set_meta("faces_count", len(idx.all_faces()))
    return {"photos": len(photos), "faces": len(records),
            "persons": len(idx.persons())}

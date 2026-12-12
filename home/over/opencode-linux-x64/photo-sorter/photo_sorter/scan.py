"""Read-only media discovery, EXIF extraction, source classification, thumbnails."""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps, UnidentifiedImageError

from . import image_support  # noqa: F401 — registers HEIC/HEIF if available
from .config import (AUDIO_EXTS, CAMERA_HINTS, IMAGE_EXTS, INSTAGRAM_HINTS,
                     SCREENSHOT_HINTS, VIDEO_EXTS, Config)

SKIP_DIRS = {"$RECYCLE.BIN", ".Trash-1000", ".Trash", "System Volume Information",
             ".Spotlight-V100", "__pycache__", ".git", "thumbs"}


def sha1_of(path: Path) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def iter_media(source: Path):
    """Yield media files.  Never follows symlinks out of the source tree."""
    for root, dirs, files in source.walk():
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
        for name in sorted(files):
            p = root / name
            if p.is_symlink():
                continue
            ext = p.suffix.lower()
            if ext in IMAGE_EXTS or ext in VIDEO_EXTS or ext in AUDIO_EXTS:
                yield p


def classify_source(path: Path, exif_make: str | None, width: int, height: int) -> str:
    """camera | screenshot | instagram | other — heuristic, no API calls."""
    name = path.name.lower()
    lowered = str(path).lower()
    if any(h in name for h in SCREENSHOT_HINTS) or re.match(r"^screen\s*shot", name):
        return "screenshot"
    if any(h in name for h in INSTAGRAM_HINTS) or "instagram" in lowered:
        return "instagram"
    # Instagram's CDN naming: <digits>_<digits>_<digits>_n.jpg
    if re.match(r"^\d{6,}_{1}\d+_{1}\d+_n\.(jpg|jpeg|png)$", name):
        return "instagram"
    if exif_make:
        return "camera"
    if any(h in name for h in CAMERA_HINTS):
        return "camera"
    if re.match(r"^\d{4}[-_]\d{2}[-_]\d{2}[_ ]\d{2}[-_]\d{2}[-_]\d{2}", name):
        return "camera"
    # screenshots commonly have no EXIF and exact phone-sized dimensions
    if width and height and not exif_make:
        if (width, height) in {(1080, 2400), (1080, 2340), (1170, 2532),
                               (1179, 2556), (1440, 3120), (720, 1600)}:
            return "screenshot"
        if width == height and width in (1080, 1440):
            return "instagram"
    return "other"


def _dt_from_exif(value) -> str | None:
    try:
        s = str(value).strip()
        return datetime.strptime(s, "%Y:%m:%d %H:%M:%S").isoformat()
    except Exception:
        return None


def read_exif(path: Path) -> dict:
    info = {"exif_dt": None, "make": None, "model": None,
            "lat": None, "lon": None, "width": 0, "height": 0}
    try:
        with Image.open(path) as im:
            info["width"], info["height"] = im.size
            exif = im.getexif()
            if not exif:
                return info
            for tag in (36867, 36868, 306):  # DateTimeOriginal, Digitized, DateTime
                val = exif.get(tag)
                dt = _dt_from_exif(val) if val else None
                if dt:
                    info["exif_dt"] = dt
                    break
            info["make"] = (exif.get(271) or "").strip() or None
            info["model"] = (exif.get(272) or "").strip() or None
            gps = exif.get_ifd(34853)
            if gps:
                lat = gps.get(2)
                lon = gps.get(4)
                if lat and lon:
                    lat_v = float(lat[0]) + float(lat[1]) / 60 + float(lat[2]) / 3600
                    lon_v = float(lon[0]) + float(lon[1]) / 60 + float(lon[2]) / 3600
                    info["lat"] = round(lat_v, 6) * (-1 if str(gps.get(1, "N")).upper() == "S" else 1)
                    info["lon"] = round(lon_v, 6) * (-1 if str(gps.get(3, "E")).upper() == "W" else 1)
    except (UnidentifiedImageError, OSError, ValueError, KeyError):
        pass
    return info


def make_thumb(path: Path, out: Path, size: int) -> bool:
    try:
        with Image.open(path) as im:
            im = ImageOps.exif_transpose(im)
            im.thumbnail((size, size), Image.Resampling.LANCZOS)
            if im.mode in ("RGBA", "P", "LA"):
                bg = Image.new("RGB", im.size, (245, 245, 245))
                bg.paste(im, mask=im.convert("RGBA").getchannel("A"))
                im = bg
            else:
                im = im.convert("RGB")
            im.save(out, "JPEG", quality=78)
        return True
    except Exception:
        return False


def probe_duration(path: Path, cfg: Config) -> float:
    exe = shutil.which(cfg.ffprobe) or cfg.ffprobe
    try:
        out = subprocess.run(
            [exe, "-v", "quiet", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", str(path)],
            capture_output=True, text=True, timeout=30).stdout.strip()
        return round(float(out), 2) if out and out != "N/A" else 0.0
    except Exception:
        return 0.0


def extract_video_frame(path: Path, out: Path, cfg: Config, duration: float) -> bool:
    """Grab one frame via ffmpeg — works for HEVC/H.265, MP4, MOV, MKV, WebM."""
    exe = shutil.which(cfg.ffmpeg) or cfg.ffmpeg
    at = min(cfg.video_frame_seconds, max(duration * 0.1, 0.0)) if duration else 0.0
    try:
        r = subprocess.run(
            [exe, "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{at:.2f}",
             "-i", str(path), "-frames:v", "1", "-q:v", "3", str(out)],
            capture_output=True, timeout=90)
        if r.returncode != 0 or not out.exists() or out.stat().st_size == 0:
            # retry from the start (some HEVC streams dislike -ss before -i)
            r = subprocess.run(
                [exe, "-hide_banner", "-loglevel", "error", "-y", "-i", str(path),
                 "-frames:v", "1", "-q:v", "3", str(out)],
                capture_output=True, timeout=90)
        return r.returncode == 0 and out.exists() and out.stat().st_size > 0
    except Exception:
        return False


def audio_thumb(path: Path, out: Path) -> bool:
    """Deterministic waveform-like cover for music / sound files."""
    try:
        seed = hashlib.sha1(path.name.encode()).digest()
        im = Image.new("RGB", (320, 320), (32, 33, 36))
        d = ImageDraw.Draw(im)
        for x in range(16, 305, 6):
            h = 12 + (seed[x % len(seed)] * (x % 37)) % 110
            d.rectangle([x, 160 - h // 2, x + 3, 160 + h // 2],
                        fill=(236, 162, 197))
        im.save(out, "JPEG", quality=80)
        return True
    except Exception:
        return False


def classify_audio(name: str, duration: float) -> str:
    n = name.lower()
    if any(h in n for h in ("sound", "voice", "recording", "note", "sfx", "effect")):
        return "sound"
    if duration >= 60 or any(h in n for h in ("music", "song", "audio", "track", "album")):
        return "music"
    return "sound"


def scan(cfg: Config, progress=True) -> dict:
    """Index every media file in the read-only source. Returns a summary."""
    cfg.ensure_dirs()
    from .db import Index
    idx = Index(cfg.db_path)
    src = cfg.source_path
    if not src.is_dir():
        raise FileNotFoundError(f"Source directory not found: {src}")
    files = list(iter_media(src))
    added = updated = skipped = 0
    # Fast path: a file whose size+mtime are unchanged cannot need re-hashing.
    known: dict[str, tuple[int, float, str]] = {}
    with idx.connect() as con:
        for row in con.execute("SELECT path, size, mtime, sha1 FROM photos"):
            known[row["path"]] = (row["size"], row["mtime"], row["sha1"])
    for i, p in enumerate(files, 1):
        if progress and (i % 50 == 0 or i == len(files)):
            print(f"\r  scanning {i}/{len(files)}", end="", flush=True)
        st = p.stat()
        prior = known.get(str(p))
        # Videos/audio are always revisited: their frame thumbnails and
        # duration may have been added by a newer ffmpeg/codec setup.
        if (prior and p.suffix.lower() not in VIDEO_EXTS
                and p.suffix.lower() not in AUDIO_EXTS
                and prior[0] == st.st_size and float(prior[1] or 0) == st.st_mtime):
            skipped += 1
            continue
        if cfg.hash_files:
            digest = sha1_of(p)
        else:
            # 531 GB camera-roll backup: avoid reading every byte.
            import hashlib
            digest = hashlib.sha1(
                f"{st.st_size}:{st.st_mtime:.3f}:{p.name}".encode()).hexdigest()
        existing = idx.get_photo(digest)
        ext = p.suffix.lower()
        is_video = ext in VIDEO_EXTS
        is_audio = ext in AUDIO_EXTS
        ex = read_exif(p) if ext in IMAGE_EXTS else {
            "exif_dt": None, "make": None, "model": None,
            "lat": None, "lon": None, "width": 0, "height": 0}
        duration = 0.0
        thumb_name = f"{digest}.jpg"
        thumb_path = cfg.thumb_dir / thumb_name
        frame_path = cfg.frames_dir / thumb_name
        thumb_rel = f"thumbs/{digest}.jpg"
        if is_video:
            duration = probe_duration(p, cfg)
            if not frame_path.exists():
                extract_video_frame(p, frame_path, cfg, duration)
            if frame_path.exists():
                thumb_rel = f"frames/{digest}.jpg"
        elif is_audio:
            duration = probe_duration(p, cfg)
            if not thumb_path.exists():
                audio_thumb(p, thumb_path)
        elif not thumb_path.exists():
            make_thumb(p, thumb_path, cfg.thumb_size)
        dt = ex["exif_dt"] or datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds")
        dt_source = "exif" if ex["exif_dt"] else "mtime"
        source_type = (classify_audio(p.name, duration) if is_audio
                       else classify_source(p, ex["make"], ex["width"], ex["height"]))
        rec = {
            "sha1": digest,
            "path": str(p),
            "relpath": str(p.relative_to(src)),
            "filename": p.name,
            "size": st.st_size,
            "mtime": st.st_mtime,
            "exif_dt": dt,
            "dt_source": dt_source,
            "source_type": source_type,
            "make": ex["make"],
            "model": ex["model"],
            "lat": ex["lat"],
            "lon": ex["lon"],
            "width": ex["width"],
            "height": ex["height"],
            "caption": (existing or {}).get("caption"),
            "thumb": thumb_rel if (cfg.data_path / thumb_rel).exists() else None,
            "duration": duration,
            "is_video": 1 if is_video else 0,
        }
        idx.upsert_photo(rec)
        added += 1 if not existing else 0
        updated += 1 if existing else 0
    if progress:
        print()
    summary = {"files": len(files), "added": added, "updated": updated,
               "unchanged": skipped, "total": idx.photo_count()}
    idx.set_meta("last_scan", datetime.now().isoformat(timespec="seconds"))
    idx.set_meta("source_dir", str(src))
    return summary

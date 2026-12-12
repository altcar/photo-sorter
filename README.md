# Photo Sorter — local GPU photo indexing

A local, **virtual** photo sorter inspired by
[cull](https://github.com/tlennon-ie/cull) (curation pipeline / dashboard) and
[Yanny Studio's "sort my footage"](https://yanny.space/studio/#sort) (one button,
named folders in your own words).

It **never moves, renames or edits a photo**. It builds a searchable index in
`data/` (SQLite + JSON) and a dashboard that previews the sorted result. Your
source folder is protected read-only.

**No OpenCode tokens, no API keys, no cloud calls.** Every embedding, caption and
face vector is computed on your RTX 3070 with `torch` / `transformers`.

---

## What it tags

| Tag | How it is produced |
| --- | --- |
| `date/time` | EXIF `DateTimeOriginal` → fallback to file mtime. Stored as ISO 8601. |
| `source` | `camera` / `screenshot` / `instagram` / `other`, from filename, EXIF camera make and image dimensions. |
| `what is in the picture` | Zero-shot labels from a fixed vocabulary: *blue whale, selfie, beautiful, lecture, whiteboard, coffee…* Compute cosine similarity between image and `"a photo of <label>"` text embeddings. No captioning API. |
| `faces` | MTCNN detects faces → InceptionResnetV1 embeds each → cosine clustering → `Person 1`, `Person 2`… Names are editable in the dashboard. |
| `folders` | Virtual Google-Photos-style stacks: Selfies & talking, Outfits, Food & cafés, Nature, Work from home, Screenshots, Talking head, B-roll, Music, Sounds, Duplicates… |
| `duration` | ffprobe duration for videos/audio; ffmpeg extracts a real frame from HEVC/H.265, MP4, MOV, MKV, WebM so clips are embedded and previewed like photos. |
| `day/night` | Sun elevation from EXIF time + GPS (clock-based fallback), bucketed into Morning / Afternoon / Golden hour / Dawn / Dusk / Night. |
| `places` | GPS clustered at ~5 km and named **offline** with `reverse_geocoder` (no API key, no requests leave the machine). |
| `lecture / event groups` | Photos within a configurable time window **and** with similar embeddings are grouped; lecture-like labels set `kind=lecture`. Near-duplicates are flagged. |

Output lives in `data/export.json` — a plain JSON file you own, no proprietary
database.

## Models (selectable in the dashboard)

| Key | Model | Notes |
| --- | --- | --- |
| `siglip` | `google/siglip-base-patch16-224` | **Default.** Best zero-shot image/text alignment. |
| `clip` | `openai/clip-vit-base-patch32` | Classic CLIP, 512-d, widely supported. |
| `gemma` | `google/embeddinggemma-300m` | True Gemma embedding. Gemma3-**text** has no vision tower, so each photo is first described by the locally cached BLIP captioner, then the caption is embedded with Gemma. License-gated on Hugging Face — see below. |

Switching models re-labels and re-embeds everything into a separate vector
column; nothing is lost. The dashboard shows vector counts per backend.

### Enabling EmbeddingGemma

`google/embeddinggemma-300m` requires accepting Google's license once:

```bash
/mnt/friendly/igmlvenv/bin/hf auth login     # paste a HF token with read access
# open https://huggingface.co/google/embeddinggemma-300m and click "Acknowledge license"
```

A fine-grained token must also have the `user.gated-repos-requests.write`
permission if you want the sorter to accept the license for you; otherwise
accept it in the browser while logged in as the same user. The token is stored
only in `HF_HOME` (`/mnt/friendly/hf/token`), never in the project files.

The pipeline auto-falls back to `all-MiniLM-L6-v2` if the gated model is
unavailable, and shows a `gemma_fallback` flag in `/api/stats`.

## Quick start

```bash
cd /home/over/opencode-linux-x64/photo-sorter
chmod +x *.sh

# 1. (one time) install the few extra packages into the existing ML venv
# --no-deps avoids a Pillow source rebuild on Python 3.14
/mnt/friendly/igmlvenv/bin/pip install --no-deps -r requirements.txt

# 2. create the protected source tree and put photos in it
./setup_source.sh          # uses sudo once: /mnt/expansion is root-owned
# ... copy your photos there, then lock it:
sudo ./protect.sh

# 3. run the whole local pipeline
./sort.sh

# 4. open the dashboard
./run.sh          # → http://127.0.0.1:7860
```

### Your 11,203-item camera-roll backup

`config-dcim.json` points at `/mnt/expansion/save/backup/DCIM/Camera` with a
dedicated index in `data-dcim/`. It uses a fast size+mtime identity instead of
full SHA-1 (531 GB would otherwise need reading twice) and prefers cached
thumbnails for inference, so 8,092 HEIC photos don't have to be decoded at
full resolution repeatedly.

```bash
chmod +x run_dcim.sh
./run_dcim.sh                       # scan → labels → GPU embeddings → groups → folders → JSON
./run_dcim_faces.sh                 # optional: face clustering pass
```

Completed index: 11,203 files (9,091 photos + 2,112 videos), 10,946 SigLIP
vectors, 897 time/similarity event groups, 1,812 near-duplicate flags, 19
folders, 1,480 detected faces clustered into 431 people. Full index:
`data-dcim/export.json` (17 MB) and `data-dcim/index.sqlite` (68 MB). The
source folder is only read — no file was moved, renamed or modified.

### Try it on the photos already on this machine

No setup needed: `config-pictures.json` + `run-pictures.sh` are preconfigured
for `userdata/Pictures` and a ready-made index of 1,528 photos lives in
`data-pictures/`:

```bash
./run-pictures.sh      # → http://127.0.0.1:7861
```

The preview index currently holds 1,529 files, 1,527 image/video-frame vectors
(SigLIP), zero-shot labels, 3,180 detected faces, 206 time/similarity event
groups and 209 near-duplicate flags, organised into 20 virtual folders.
`config-preview.json` is the config used to build this preview; `run.sh` reads
`config.json` (your DCIM source) but the same `data/` index, so the dashboard
shows all photos until you rescan your own camera roll.

Or edit `config.json` and set `"source_dir": "/mnt/friendly/save/userdata/Pictures"`.

## CLI

```bash
PY=/mnt/friendly/igmlvenv/bin/python
$PY -m photo_sorter scan                       # EXIF, thumbnails, source type (read-only)
$PY -m photo_sorter labels                     # zero-shot labels
$PY -m photo_sorter embed --model siglip       # vectors on GPU
$PY -m photo_sorter embed --model clip
$PY -m photo_sorter embed --model gemma        # needs HF license
$PY -m photo_sorter faces                      # face clustering
$PY -m photo_sorter groups                     # lecture / event groups
$PY -m photo_sorter folders                    # Google-Photos-style folder stacks
$PY -m photo_sorter export                     # data/export.json
$PY -m photo_sorter search "blue whale" -k 12
$PY -m photo_sorter all                        # everything above
/mnt/friendly/igmlvenv/bin/python selftest.py   # offline logic test
```

## Dashboard

### How the pros categorise (and what this copies)

Researched from [Immich](https://github.com/immich-app/immich) (AGPL, 121k★),
[PhotoPrism](https://github.com/photoprism/photoprism) (40k★) and
[LibrePhotos](https://github.com/LibrePhotos/librephotos) (MIT, 8k★) — ideas
adapted, no code copied:

* **CLIP/SigLIP embeddings** for contextual search ("blue whale", "selfie") —
  Immich's "smart search" approach; no generated tags required.
* **Per-label rules** — PhotoPrism gives each label a threshold, priority and
  broad category; candidates compete by `score × priority` and ambiguous ones
  fall back to "Other photos" instead of being forced into a wrong folder
  (`taxonomy.py`). This replaces the old first-match list that mislabelled
  screenshots as "Nature".
* **Facets, not one hierarchy** — PhotoPrism/Google Photos expose People,
  Places, Moments, Calendar, Labels, Folders and original Folders as *views* of
  the same library; a photo belongs to many facets at once. `views.py` builds
  all of them from one SQLite index.
* **People** = face-detection → embedding → clustering → named person;
  **Places** = GPS + reverse geocoding; **Moments** = time/location grouping;
  **Duplicates** = perceptual similarity. Nothing is moved on disk.

Ready-made projects if you later want a full server stack: Immich (closest
Google Photos clone, mobile backup + map + albums), PhotoPrism (best for large
existing archives, RAW stacks, labels), LibrePhotos (MIT, React/MapLibre,
timeline by day and place). This tool stays a lightweight, read-only indexer.

### Dashboard

A Google-Photos-style dashboard (`ui.py`) instead of a raw gallery:

* **✿ Sort** button — one click runs the whole read-only pipeline (scan →
  label every frame → embed → group → build folders → JSON) with live progress.
* Stat cards: total files, videos, photos, folders created, duplicates found.
* View tabs: **Folders · Timeline · By day · People · Places · Day/night ·
  Things · Moments · Media type · Videos · Duplicates**. All from the same
  index, no file moves.
* Folder stacks with overlapping cover thumbnails; the **People** gallery uses
  circular portrait stacks and lets you rename a person.
* **Places** has an optional Leaflet/OpenStreetMap view of all geotagged
  photos (map tiles need internet; your photos never leave the machine).
* Click a folder for a full-screen lightbox with filmstrip and arrow-key
  navigation; search by what's in the frame returns a photo grid.
* **model** dropdown in the header switches embedding backend and re-indexes.
* Download the full index from `/api/export.json`.

Formats: JPEG/PNG/WebP/GIF/TIFF/**HEIC/HEIF** stills; MP4/MOV/MKV/WebM/**
HEVC/H.265** videos (frame extracted with ffmpeg); MP3/M4A/WAV/FLAC/OGG audio
(synth waveform cover, duration from ffprobe).

## Read-only safety

`protect.sh` applies `chmod a-w` to every file and directory in the source and,
when run as root, the immutable bit (`chattr +i`) where the filesystem supports
it. The sorter opens files with `open(..., "rb")` only; all writes go to
`data/`. To add photos later: `sudo ./unlock.sh`, copy, `sudo ./protect.sh`.

Note: `/mnt/expansion` was **empty** when this project was created — the exact
`save/backup/DCIM/Camera` tree was created for you. If your photos live on a
drive that is not currently mounted, mount it there before running `scan`.

## Tuning (`config.json`)

| Key | Meaning |
| --- | --- |
| `label_threshold`, `top_labels` | Zero-shot label cut-off / how many to keep. |
| `event_gap_minutes` | Max gap between consecutive shots in one event (default 45). |
| `event_sim_threshold` | Minimum visual similarity to join a group (lowered automatically for shots < 15 min apart). |
| `near_dup_threshold` | Cosine similarity above which two shots are flagged as near-duplicates. |
| `face_cluster_threshold` | Cosine distance for merging two faces into one person. |
| `batch_size` | Lower it if you hit 8 GB VRAM limits. |
| `device` | `cuda` (auto-falls back to CPU) or `cpu`. |

Add your own content words under `extras.extra_labels`.

## Layout

```
photo-sorter/
├── config.json
├── data/                # writable: index.sqlite, thumbs/, export.json
├── photo_sorter/
│   ├── config.py        # paths, model registry
│   ├── db.py            # SQLite schema + export
│   ├── scan.py          # read-only discovery, EXIF, source classification
│   ├── models.py        # Gemma / SigLIP / CLIP backends
│   ├── labels.py        # zero-shot vocabulary
│   ├── faces.py         # MTCNN + InceptionResnetV1 + clustering
│   ├── events.py        # lecture/event grouping + near-duplicates
│   ├── pipeline.py      # CLI orchestration + semantic search
│   └── web.py           # Flask preview dashboard
├── run.sh / sort.sh
├── protect.sh / unlock.sh
└── selftest.py
```

MIT — built to run on your own machine with your own files.

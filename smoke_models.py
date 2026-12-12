"""Smoke test: load each backend on GPU and embed one synthetic image."""
from pathlib import Path
from PIL import Image
from photo_sorter.config import Config
from photo_sorter.models import load_backend

img = Path("/tmp/opencode/ps-smoke.jpg")
img.parent.mkdir(parents=True, exist_ok=True)
Image.new("RGB", (224, 224), (30, 90, 180)).save(img)
cfg = Config()
for name in ("siglip", "clip", "gemma"):
    print(f"\n=== {name} ===", flush=True)
    try:
        b = load_backend(cfg, name)
        tv = b.embed_texts(["a photo of a blue whale", "a selfie"])
        iv, keep = b.embed_images([str(img)])
        print("backend", b.name, "kind", b.kind, "dim", b.dim,
              "text", tv.shape, "image", iv.shape, "keep", keep,
              "fallback", getattr(b, "used_fallback", False), flush=True)
        b.close()
    except Exception as e:
        print("FAILED", type(e).__name__, str(e)[:400], flush=True)

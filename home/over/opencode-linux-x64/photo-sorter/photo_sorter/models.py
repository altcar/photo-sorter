"""Three selectable, fully-local embedding backends (no API tokens)."""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image, ImageOps

from . import image_support  # noqa: F401 — registers HEIC/HEIF if available
from .config import MODEL_REGISTRY, Config, torch_device

log = logging.getLogger("photo_sorter.models")


def _unwrap(feats, names=("text_embeds", "image_embeds", "pooler_output", "last_hidden_state")):
    """transformers 5.x may return a ModelOutput instead of a tensor."""
    if isinstance(feats, torch.Tensor):
        return feats
    for n in names:
        v = getattr(feats, n, None)
        if isinstance(v, torch.Tensor):
            return v
    if isinstance(feats, (tuple, list)) and isinstance(feats[0], torch.Tensor):
        return feats[0]
    raise TypeError(f"cannot extract features from {type(feats)}")


def _norm(feats) -> np.ndarray:
    t = _unwrap(feats)
    return F.normalize(t.float(), p=2, dim=-1).cpu().numpy().astype("float32")


def _open_image(path: str | Path) -> Image.Image | None:
    try:
        with Image.open(path) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            return im.copy()
    except Exception as exc:  # corrupt / unsupported (e.g. HEIC without plugin)
        log.warning("cannot open %s: %s", path, exc)
        return None


class BaseBackend:
    name = "base"
    kind = "image_text"
    dim = 0
    model_id = ""
    note = ""

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.device = torch_device(cfg.device)
        self.model = None
        self.processor = None

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        raise NotImplementedError

    def embed_images(self, paths: list[str], captions: list[str] | None = None) -> tuple[np.ndarray, list[int]]:
        """Return (matrix, keep_indices) — failed images are omitted."""
        raise NotImplementedError

    def close(self) -> None:
        del self.model
        if torch.cuda.is_available():
            torch.cuda.empty_cache()


class ClipBackend(BaseBackend):
    name = "clip"
    def __init__(self, cfg: Config):
        super().__init__(cfg)
        from transformers import CLIPModel, CLIPProcessor
        meta = MODEL_REGISTRY["clip"]
        self.model_id = meta["model_id"]
        self.dim = meta["dim"]
        self.note = meta["note"]
        self.processor = CLIPProcessor.from_pretrained(self.model_id)
        self.model = CLIPModel.from_pretrained(self.model_id).to(self.device).eval()

    def embed_texts(self, texts):
        out = []
        for i in range(0, len(texts), self.cfg.batch_size):
            batch = texts[i:i + self.cfg.batch_size]
            inp = self.processor(text=batch, return_tensors="pt", padding=True,
                                 truncation=True, max_length=77)
            inp = {k: v.to(self.device) for k, v in inp.items()}
            with torch.no_grad():
                out.append(_norm(self.model.get_text_features(**inp)))
        return np.concatenate(out, axis=0) if out else np.zeros((0, self.dim), "float32")

    def embed_images(self, paths, captions=None):
        vecs, keep = [], []
        for i in range(0, len(paths), self.cfg.batch_size):
            batch = paths[i:i + self.cfg.batch_size]
            ims = [_open_image(p) for p in batch]
            good = [(j, im) for j, im in enumerate(ims) if im is not None]
            if not good:
                continue
            inp = self.processor(images=[im for _, im in good], return_tensors="pt")
            inp = {k: v.to(self.device) for k, v in inp.items()}
            with torch.no_grad():
                vecs.append(_norm(self.model.get_image_features(**inp)))
            keep.extend(i + j for j, _ in good)
        return (np.concatenate(vecs, axis=0) if vecs else np.zeros((0, self.dim), "float32")), keep


class SiglipBackend(BaseBackend):
    name = "siglip"
    def __init__(self, cfg: Config):
        super().__init__(cfg)
        from transformers import AutoModel, AutoProcessor
        meta = MODEL_REGISTRY["siglip"]
        self.model_id = meta["model_id"]
        self.dim = meta["dim"]
        self.note = meta["note"]
        self.processor = AutoProcessor.from_pretrained(self.model_id)
        self.model = AutoModel.from_pretrained(self.model_id).to(self.device).eval()

    def embed_texts(self, texts):
        out = []
        for i in range(0, len(texts), self.cfg.batch_size):
            batch = texts[i:i + self.cfg.batch_size]
            # SigLIP was trained with fixed-length text padding; dynamic
            # padding silently misaligns its pooled text embeddings.
            raw = self.processor(text=batch, return_tensors="pt",
                                 padding="max_length", truncation=True, max_length=64)
            inp = {k: v.to(self.device) for k, v in raw.items()
                   if k in ("input_ids", "attention_mask", "token_type_ids")}
            with torch.no_grad():
                feats = self.model.get_text_features(**inp)
            out.append(_norm(feats))
        return np.concatenate(out, axis=0) if out else np.zeros((0, self.dim), "float32")

    def embed_images(self, paths, captions=None):
        vecs, keep = [], []
        for i in range(0, len(paths), self.cfg.batch_size):
            batch = paths[i:i + self.cfg.batch_size]
            ims = [_open_image(p) for p in batch]
            good = [(j, im) for j, im in enumerate(ims) if im is not None]
            if not good:
                continue
            raw = self.processor(images=[im for _, im in good], return_tensors="pt")
            inp = {k: v.to(self.device) for k, v in raw.items() if k == "pixel_values"}
            with torch.no_grad():
                feats = self.model.get_image_features(**inp)
            vecs.append(_norm(feats))
            keep.extend(i + j for j, _ in good)
        return (np.concatenate(vecs, axis=0) if vecs else np.zeros((0, self.dim), "float32")), keep


class GemmaBackend(BaseBackend):
    """EmbeddingGemma (text) applied to locally-generated photo descriptions.

    Gemma3-text has no vision tower, so each photo is first described by the
    locally cached BLIP image-captioning model; the resulting caption is
    embedded with Gemma.  This keeps image and text queries in one space
    while using a genuine Gemma embedding — with zero API calls.
    """
    name = "gemma"
    kind = "text_only"

    def __init__(self, cfg: Config, allow_fallback: bool = True):
        super().__init__(cfg)
        meta = MODEL_REGISTRY["gemma"]
        self.model_id = meta["model_id"]
        self.caption_model_id = meta["caption_model"]
        self.note = meta["note"]
        self.used_fallback = False
        try:
            from sentence_transformers import SentenceTransformer
            self.model = SentenceTransformer(self.model_id, device=str(self.device))
            self.dim = int((getattr(self.model, "get_embedding_dimension", None)
                            or self.model.get_sentence_embedding_dimension)() or meta["dim"])
        except Exception as exc:
            if not allow_fallback:
                raise
            log.warning("EmbeddingGemma unavailable (%s). Falling back to %s",
                        str(exc)[:300], meta["fallback_model_id"])
            from sentence_transformers import SentenceTransformer
            self.model_id = meta["fallback_model_id"]
            self.used_fallback = True
            self.model = SentenceTransformer(self.model_id, device=str(self.device))
            self.dim = int((getattr(self.model, "get_embedding_dimension", None)
                            or self.model.get_sentence_embedding_dimension)() or meta["dim"])
        self._caption_model = None
        self._caption_processor = None

    def _load_captioner(self):
        if self._caption_model is not None:
            return True
        try:
            from transformers import BlipForConditionalGeneration, BlipProcessor
            self._caption_processor = BlipProcessor.from_pretrained(self.caption_model_id)
            self._caption_model = BlipForConditionalGeneration.from_pretrained(
                self.caption_model_id).to(self.device).eval()
            return True
        except Exception as exc:
            log.warning("BLIP captioner unavailable: %s", str(exc)[:200])
            return False

    def caption(self, path: str) -> str | None:
        im = _open_image(path)
        if im is None:
            return None
        if not self._load_captioner():
            return None
        inp = self._caption_processor(images=im, return_tensors="pt").to(self.device)
        with torch.no_grad():
            ids = self._caption_model.generate(**inp, max_new_tokens=32, num_beams=3)
        return self._caption_processor.decode(ids[0], skip_special_tokens=True).strip()

    def embed_texts(self, texts):
        emb = self.model.encode(list(texts), batch_size=self.cfg.batch_size,
                                normalize_embeddings=True, show_progress_bar=False)
        return np.asarray(emb, dtype="float32")

    def embed_images(self, paths, captions=None):
        # captions are produced by pipeline.caption_all() and stored in SQLite.
        if captions is None:
            captions = [self.caption(p) or Path(p).stem for p in paths]
        texts = [f"a photo: {c}" if c else "a photo" for c in captions]
        vecs = self.embed_texts(texts)
        keep = list(range(len(paths)))
        return vecs, keep


def load_backend(cfg: Config, name: str | None = None, allow_fallback: bool = True) -> BaseBackend:
    key = (name or cfg.model).lower()
    if key not in MODEL_REGISTRY:
        raise ValueError(f"Unknown embedding backend {key!r}; choose from {list(MODEL_REGISTRY)}")
    if key == "clip":
        return ClipBackend(cfg)
    if key == "siglip":
        return SiglipBackend(cfg)
    return GemmaBackend(cfg, allow_fallback=allow_fallback)


def vec_to_blob(vec: np.ndarray) -> bytes:
    return np.ascontiguousarray(vec, dtype="float32").tobytes()


def blob_to_vec(blob: bytes, dim: int) -> np.ndarray:
    return np.frombuffer(blob, dtype="float32", count=dim).reshape(1, dim)

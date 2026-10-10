"""SigLIP 2 encoder: images and multilingual text share one vector space."""

from __future__ import annotations

import threading
from collections.abc import Sequence

import numpy as np
import torch
from PIL import Image

from .config import BATCH_SIZE, MODEL, TEXT_MAX_LENGTH
from .log import get_logger

log = get_logger(__name__)


def pick_device() -> str:
    if torch.cuda.is_available():
        return "cuda"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


class Embedder:
    """Loads the model on first use; safe to share between threads."""

    def __init__(self, device: str | None = None, model_name: str = MODEL):
        self.device = device or pick_device()
        self.model_name = model_name
        self._model = None
        self._processor = None
        self._lock = threading.Lock()

    @property
    def ready(self) -> bool:
        return self._model is not None

    def load(self) -> None:
        with self._lock:
            if self._model is not None:
                return
            from transformers import AutoModel, AutoProcessor

            log.info("Loading %s on %s", self.model_name, self.device)
            self._processor = AutoProcessor.from_pretrained(self.model_name)
            self._model = AutoModel.from_pretrained(self.model_name).to(self.device).eval()

    def embed_images(self, images: Sequence[Image.Image], batch_size: int = BATCH_SIZE) -> np.ndarray:
        self.load()
        return self._run(
            list(images),
            batch_size,
            lambda batch: self._model.get_image_features(
                **self._processor(images=batch, return_tensors="pt").to(self.device)
            ),
        )

    def embed_texts(self, texts: Sequence[str], batch_size: int = BATCH_SIZE) -> np.ndarray:
        self.load()
        return self._run(
            list(texts),
            batch_size,
            lambda batch: self._model.get_text_features(
                **self._processor(
                    text=batch,
                    padding="max_length",
                    max_length=TEXT_MAX_LENGTH,
                    truncation=True,
                    return_tensors="pt",
                ).to(self.device)
            ),
        )

    def _run(self, items: list, batch_size: int, encode) -> np.ndarray:
        chunks = []
        with self._lock, torch.inference_mode():
            for i in range(0, len(items), batch_size):
                out = encode(items[i : i + batch_size])
                out = getattr(out, "pooler_output", out)
                chunks.append(torch.nn.functional.normalize(out.float(), dim=-1).cpu().numpy())
        return np.ascontiguousarray(np.concatenate(chunks), dtype=np.float32)

"""CLIP encoders: images and multilingual text share one 512-d space."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from PIL import Image

from .config import BATCH_SIZE, IMAGE_MODEL, TEXT_MODEL
from .log import get_logger

log = get_logger(__name__)


def pick_device() -> str:
    import torch

    if torch.cuda.is_available():
        return "cuda"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


class Embedder:
    """Loads each model on first use, so indexing never loads the text tower."""

    def __init__(self, device: str | None = None):
        self.device = device or pick_device()
        self._image_model = None
        self._text_model = None

    def _load(self, name: str):
        from sentence_transformers import SentenceTransformer

        log.info("Loading %s on %s", name, self.device)
        return SentenceTransformer(name, device=self.device)

    @property
    def image_model(self):
        if self._image_model is None:
            self._image_model = self._load(IMAGE_MODEL)
        return self._image_model

    @property
    def text_model(self):
        if self._text_model is None:
            self._text_model = self._load(TEXT_MODEL)
        return self._text_model

    def embed_images(self, images: Sequence[Image.Image], batch_size: int = BATCH_SIZE) -> np.ndarray:
        return self._encode(self.image_model, list(images), batch_size)

    def embed_texts(self, texts: Sequence[str], batch_size: int = BATCH_SIZE) -> np.ndarray:
        return self._encode(self.text_model, list(texts), batch_size)

    @staticmethod
    def _encode(model, items, batch_size: int) -> np.ndarray:
        vectors = model.encode(
            items,
            batch_size=batch_size,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return np.ascontiguousarray(vectors, dtype=np.float32)

"""Search: turn a text or image query into best matches plus weaker extras."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .config import IMAGE_FLOOR, IMAGE_NEAR_TOP, MAX_BEST, MAX_MORE, TEXT_FLOOR, TEXT_NEAR_TOP
from .relevance import count_best
from .store import Hit, VectorStore


@dataclass
class Results:
    best: list[Hit]  # confident matches, best first
    more: list[Hit]  # the next closest photos, shown only on request

    @property
    def confident(self) -> bool:
        return bool(self.best)


def rank(
    store: VectorStore, vector: np.ndarray, floor: float, near_top: float, exclude: int | None = None
) -> Results:
    hits = [h for h in store.search(vector, MAX_BEST + MAX_MORE + 1) if h.position != exclude]
    scores = [h.score for h in hits]
    best = min(count_best(scores, store.background(vector), floor, near_top), MAX_BEST)
    return Results(hits[:best], hits[best : best + MAX_MORE])


def search_text(store: VectorStore, embedder, query: str) -> Results:
    return rank(store, embedder.embed_texts([query])[0], TEXT_FLOOR, TEXT_NEAR_TOP)


def search_image(store: VectorStore, embedder, image) -> Results:
    return rank(store, embedder.embed_images([image])[0], IMAGE_FLOOR, IMAGE_NEAR_TOP)


def search_similar(store: VectorStore, position: int) -> Results:
    return rank(store, store.vector(position), IMAGE_FLOOR, IMAGE_NEAR_TOP, exclude=position)

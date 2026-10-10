"""FAISS vector index plus a JSON list of the files behind each vector."""

from __future__ import annotations

import hashlib
import json
import os
import threading
from dataclasses import asdict, dataclass
from pathlib import Path

import faiss
import numpy as np

from .config import EMBED_DIM, INDEX_DIR, INDEX_VERSION, MODEL

SAMPLE_SIZE = 4096


@dataclass(frozen=True)
class Entry:
    path: str
    mtime: float
    size: int
    ratio: float = 1.5  # width / height, for laying out the grid

    @classmethod
    def from_file(cls, path: str | os.PathLike, ratio: float = 1.5) -> Entry:
        stat = os.stat(path)
        return cls(str(path), stat.st_mtime, stat.st_size, ratio)

    @property
    def key(self) -> str:
        """Stable public id for URLs (positions shift when photos are removed)."""
        return hashlib.sha1(self.path.encode()).hexdigest()[:16]

    def same_file(self, other: Entry) -> bool:
        return (self.path, self.mtime, self.size) == (other.path, other.mtime, other.size)


@dataclass(frozen=True)
class Hit:
    position: int
    entry: Entry
    score: float


class VectorStore:
    """Row ``i`` of the FAISS index describes ``entries[i]``. Thread-safe."""

    def __init__(self, index_dir: str | os.PathLike = INDEX_DIR, dim: int = EMBED_DIM):
        self.dir = Path(index_dir)
        self.dim = dim
        self.index = faiss.IndexFlatIP(dim)
        self.entries: list[Entry] = []
        self._lock = threading.RLock()
        self._keys: dict[str, int] | None = None
        self._sample: np.ndarray | None = None

    @property
    def index_path(self) -> Path:
        return self.dir / "index.faiss"

    @property
    def meta_path(self) -> Path:
        return self.dir / "paths.json"

    def __len__(self) -> int:
        return len(self.entries)

    @classmethod
    def load(cls, index_dir: str | os.PathLike = INDEX_DIR, dim: int = EMBED_DIM) -> VectorStore:
        store = cls(index_dir, dim)
        if not (store.index_path.exists() and store.meta_path.exists()):
            return store
        meta = json.loads(store.meta_path.read_text(encoding="utf-8"))
        index = faiss.read_index(str(store.index_path))
        if (
            meta.get("version") != INDEX_VERSION
            or meta.get("model") != MODEL
            or index.d != dim
            or index.ntotal != len(meta["items"])
        ):
            raise ValueError(f"The index in {store.dir} was built by another version; rebuild it.")
        store.index, store.entries = index, [Entry(**item) for item in meta["items"]]
        return store

    def save(self) -> None:
        with self._lock:
            self.dir.mkdir(parents=True, exist_ok=True)
            meta = {
                "version": INDEX_VERSION,
                "model": MODEL,
                "dim": self.dim,
                "count": len(self.entries),
                "items": [asdict(e) for e in self.entries],
            }
            tmp_index = self.index_path.with_suffix(".faiss.tmp")
            tmp_meta = self.meta_path.with_suffix(".json.tmp")
            faiss.write_index(self.index, str(tmp_index))
            tmp_meta.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(tmp_index, self.index_path)
            os.replace(tmp_meta, self.meta_path)

    def add(self, vectors: np.ndarray, entries: list[Entry]) -> None:
        vectors = np.ascontiguousarray(vectors, dtype=np.float32).reshape(-1, self.dim)
        if len(vectors) != len(entries):
            raise ValueError("vectors and entries differ in length")
        if entries:
            with self._lock:
                self.index.add(vectors)
                self.entries.extend(entries)
                self._changed()

    def remove(self, positions: set[int]) -> None:
        if not positions:
            return
        with self._lock:
            keep = [i for i in range(len(self.entries)) if i not in positions]
            vectors = self.vectors()[keep] if keep else None
            self.index = faiss.IndexFlatIP(self.dim)
            self.entries = [self.entries[i] for i in keep]
            if keep:
                self.index.add(np.ascontiguousarray(vectors))
            self._changed()

    def clear(self) -> None:
        self.remove(set(range(len(self.entries))))

    def vectors(self) -> np.ndarray:
        with self._lock:
            if not self.entries:
                return np.empty((0, self.dim), np.float32)
            return self.index.reconstruct_n(0, self.index.ntotal)

    def vector(self, position: int) -> np.ndarray:
        with self._lock:
            return self.index.reconstruct(position)

    def position(self, key: str) -> int | None:
        with self._lock:
            if self._keys is None:
                self._keys = {entry.key: i for i, entry in enumerate(self.entries)}
            return self._keys.get(key)

    def search(self, vector: np.ndarray, k: int) -> list[Hit]:
        with self._lock:
            if not self.entries:
                return []
            query = np.ascontiguousarray(vector, dtype=np.float32).reshape(1, self.dim)
            scores, ids = self.index.search(query, min(k, len(self.entries)))
            return [
                Hit(int(i), self.entries[i], float(s))
                for s, i in zip(scores[0], ids[0], strict=True)
                if i >= 0
            ]

    def background(self, vector: np.ndarray) -> np.ndarray:
        """Scores of ``vector`` against a fixed random sample of the library."""
        with self._lock:
            if self._sample is None:
                total = self.index.ntotal
                if total <= SAMPLE_SIZE:
                    self._sample = self.vectors()
                else:
                    picks = np.random.default_rng(0).choice(total, SAMPLE_SIZE, replace=False)
                    self._sample = np.stack([self.index.reconstruct(int(i)) for i in picks])
            return self._sample @ np.asarray(vector, dtype=np.float32).reshape(self.dim)

    def _changed(self) -> None:
        self._keys = None
        self._sample = None

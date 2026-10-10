"""FAISS vector index plus a JSON list of the files behind each vector."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

import faiss
import numpy as np

from .config import EMBED_DIM, IMAGE_MODEL, INDEX_DIR, INDEX_VERSION


@dataclass(frozen=True)
class Entry:
    path: str
    mtime: float
    size: int

    @classmethod
    def from_file(cls, path: str | os.PathLike) -> Entry:
        stat = os.stat(path)
        return cls(str(path), stat.st_mtime, stat.st_size)


@dataclass(frozen=True)
class Hit:
    position: int
    entry: Entry
    score: float


class VectorStore:
    """Row ``i`` of the FAISS index describes ``entries[i]``."""

    def __init__(self, index_dir: str | os.PathLike = INDEX_DIR, dim: int = EMBED_DIM):
        self.dir = Path(index_dir)
        self.dim = dim
        self.index = faiss.IndexFlatIP(dim)
        self.entries: list[Entry] = []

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
        entries = [Entry(**item) for item in meta["items"]]
        if meta.get("version") != INDEX_VERSION or index.d != dim or index.ntotal != len(entries):
            raise ValueError(f"Index in {store.dir} is incompatible or corrupt; rebuild it with --rebuild.")
        store.index, store.entries = index, entries
        return store

    def save(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        meta = {
            "version": INDEX_VERSION,
            "image_model": IMAGE_MODEL,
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
            self.index.add(vectors)
            self.entries.extend(entries)

    def remove(self, positions: set[int]) -> None:
        if not positions:
            return
        keep = [i for i in range(len(self.entries)) if i not in positions]
        vectors = self.vectors()[keep] if keep else np.empty((0, self.dim), np.float32)
        self.index = faiss.IndexFlatIP(self.dim)
        self.entries = [self.entries[i] for i in keep]
        if keep:
            self.index.add(np.ascontiguousarray(vectors))

    def vectors(self) -> np.ndarray:
        if not self.entries:
            return np.empty((0, self.dim), np.float32)
        return self.index.reconstruct_n(0, self.index.ntotal)

    def vector(self, position: int) -> np.ndarray:
        return self.index.reconstruct(position)

    def search(self, vector: np.ndarray, k: int) -> list[Hit]:
        if not self.entries:
            return []
        query = np.ascontiguousarray(vector, dtype=np.float32).reshape(1, self.dim)
        scores, ids = self.index.search(query, min(k, len(self.entries)))
        return [
            Hit(int(i), self.entries[i], float(s)) for s, i in zip(scores[0], ids[0], strict=True) if i >= 0
        ]

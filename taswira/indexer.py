"""Incremental sync of a photo folder into the vector store."""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from .config import BATCH_SIZE
from .log import get_logger
from .sources import iter_images, load_image
from .store import Entry, VectorStore

log = get_logger(__name__)

Progress = Callable[[int, int], None]


@dataclass
class SyncStats:
    found: int = 0
    added: int = 0
    skipped: int = 0
    removed: int = 0
    failed: int = 0
    seconds: float = 0.0

    def summary(self) -> str:
        return (
            f"{self.found} found, {self.added} embedded, {self.skipped} already indexed, "
            f"{self.removed} removed, {self.failed} unreadable in {self.seconds:.1f}s"
        )


def sync_folder(
    folder: str | os.PathLike,
    store: VectorStore,
    embedder,
    batch_size: int = BATCH_SIZE,
    progress: Progress | None = None,
    save_every: int = 20,
) -> SyncStats:
    """Embed new or changed images under ``folder`` and drop entries whose file is gone.

    Entries outside ``folder`` are left alone, so several folders can share one index.
    """
    start = time.perf_counter()
    stats = SyncStats()
    root = os.path.join(os.path.realpath(os.path.expanduser(folder)), "")

    on_disk = {str(p): Entry.from_file(p) for p in iter_images(folder)}
    stats.found = len(on_disk)

    stale = set()
    indexed = set()
    for pos, entry in enumerate(store.entries):
        if not entry.path.startswith(root):
            continue
        current = on_disk.get(entry.path)
        if current is not None and current.same_file(entry):
            indexed.add(entry.path)
        else:  # deleted, or modified since it was embedded
            stale.add(pos)
    store.remove(stale)
    stats.removed = len(stale)
    stats.skipped = len(indexed)

    todo = [entry for path, entry in on_disk.items() if path not in indexed]
    done = 0
    with ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 4)) as pool:
        for batch_no, i in enumerate(range(0, len(todo), batch_size), 1):
            batch = todo[i : i + batch_size]
            images = list(pool.map(load_image, (e.path for e in batch)))
            good = [
                (Entry(e.path, e.mtime, e.size, round(img.width / img.height, 4)), img)
                for e, img in zip(batch, images, strict=True)
                if img is not None
            ]
            for entry, img in zip(batch, images, strict=True):
                if img is None:
                    log.warning("Unreadable image skipped: %s", entry.path)
            stats.failed += len(batch) - len(good)
            if good:
                vectors = embedder.embed_images([img for _, img in good], batch_size)
                store.add(vectors, [e for e, _ in good])
                stats.added += len(good)
            done += len(batch)
            if progress:
                progress(done, len(todo))
            if batch_no % save_every == 0:
                store.save()  # checkpoint so an interrupted run resumes

    if stats.added or stats.removed or not store.index_path.exists():
        store.save()
    stats.seconds = time.perf_counter() - start
    log.info("Sync %s: %s", folder, stats.summary())
    return stats

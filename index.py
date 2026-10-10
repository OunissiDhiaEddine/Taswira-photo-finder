#!/usr/bin/env python
"""Build or update the photo index.

python index.py demo_photos
python index.py ~/Pictures/Holidays
python index.py --photos-library            # the macOS Photos app library
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from taswira.config import BATCH_SIZE, DEMO_DIR, INDEX_DIR
from taswira.log import get_logger

log = get_logger("taswira.index")


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", nargs="?", help=f"folder of photos (default: {DEMO_DIR.name}/)")
    parser.add_argument(
        "--photos-library",
        nargs="?",
        const="",
        metavar="PATH",
        help="index the macOS Photos library (optionally a specific .photoslibrary)",
    )
    parser.add_argument("--index-dir", default=str(INDEX_DIR), help="where the index is stored")
    parser.add_argument("--batch-size", type=int, default=BATCH_SIZE)
    parser.add_argument("--device", choices=["cuda", "mps", "cpu"], help="override auto-detection")
    parser.add_argument("--rebuild", action="store_true", help="discard the index and start over")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)

    from taswira.embedder import Embedder
    from taswira.indexer import sync_folder
    from taswira.library import Library
    from taswira.sources import photos_library_folder
    from taswira.store import VectorStore

    try:
        if args.photos_library is not None:
            folder = photos_library_folder(args.photos_library or None)
        else:
            folder = args.folder or DEMO_DIR
        if args.rebuild:
            shutil.rmtree(args.index_dir, ignore_errors=True)
        store = VectorStore.load(args.index_dir)
        embedder = Embedder(args.device)
        log.info("Indexing %s (device: %s, already indexed: %d)", folder, embedder.device, len(store))

        def progress(done: int, total: int) -> None:
            print(f"\r  embedded {done}/{total}", end="", file=sys.stderr, flush=True)
            if done == total:
                print(file=sys.stderr)

        stats = sync_folder(folder, store, embedder, args.batch_size, progress)
        Library(store.dir).add(str(Path(folder).expanduser().resolve()))
    except (OSError, ValueError) as exc:
        log.error("%s", exc)
        return 1

    print(f"{stats.summary()}. Index now holds {len(store)} photos in {store.dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

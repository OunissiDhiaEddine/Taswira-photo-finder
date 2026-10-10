#!/usr/bin/env python
"""Search the index from the terminal.

python search.py "a dog on the beach"
python search.py "coucher de soleil sur la mer"
python search.py --image path/to/photo.jpg --more
"""

from __future__ import annotations

import argparse

from taswira.config import INDEX_DIR


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("query", nargs="?", help="text query in any supported language")
    parser.add_argument("--image", help="find photos similar to this image instead")
    parser.add_argument("--more", action="store_true", help="also list weaker results")
    parser.add_argument("--index-dir", default=str(INDEX_DIR))
    args = parser.parse_args(argv)
    if not (args.query or args.image):
        parser.error("give a text query or --image")

    from taswira.embedder import Embedder
    from taswira.engine import search_image, search_text
    from taswira.sources import load_image
    from taswira.store import VectorStore

    try:
        store = VectorStore.load(args.index_dir)
    except ValueError as exc:
        print(exc)
        return 1
    if not len(store):
        print("The index is empty. Run: python index.py <folder>")
        return 1
    embedder = Embedder()
    if args.image:
        image = load_image(args.image)
        if image is None:
            print(f"Cannot read image: {args.image}")
            return 1
        results = search_image(store, embedder, image)
    else:
        results = search_text(store, embedder, args.query)

    for hit in results.best:
        print(f"{hit.score:.3f}  {hit.entry.path}")
    if not results.confident:
        print("No confident match. Use --more to see the closest photos.")
    if args.more:
        print("-- weaker --")
        for hit in results.more:
            print(f"{hit.score:.3f}  {hit.entry.path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

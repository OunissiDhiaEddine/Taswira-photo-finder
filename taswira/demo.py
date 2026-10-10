"""Download ~50 free-licence demo photos into demo_photos/.

Photos come from Lorem Picsum (https://picsum.photos), which serves images
published under the Unsplash licence (free to use, no attribution required).
Authors and source links are still recorded in demo_photos/CREDITS.json.

    python scripts/download_demo.py            # 50 photos
    python scripts/download_demo.py --count 80
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .config import DEMO_DIR

LIST_URL = "https://picsum.photos/v2/list?page={page}&limit=100"
PHOTO_URL = "https://picsum.photos/id/{id}/800/600.jpg"
PAGES = 5  # a pool of ~500 photos, sampled evenly for variety
HEADERS = {"User-Agent": "taswira-demo/0.1"}


def fetch(url: str, timeout: int = 30) -> bytes:
    request = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def pick(count: int) -> list[dict]:
    pool: list[dict] = []
    for page in range(1, PAGES + 1):
        pool.extend(json.loads(fetch(LIST_URL.format(page=page))))
    if len(pool) <= count:
        return pool
    step = len(pool) / count
    return [pool[int(i * step)] for i in range(count)]


def download(item: dict, dest: Path) -> dict | None:
    target = dest / f"picsum_{int(item['id']):04d}.jpg"
    try:
        if not target.exists():
            data = fetch(PHOTO_URL.format(id=item["id"]))
            tmp = target.with_suffix(".part")
            tmp.write_bytes(data)
            tmp.replace(target)
    except Exception as exc:
        print(f"  failed {item['id']}: {exc}", file=sys.stderr)
        return None
    return {
        "file": target.name,
        "author": item["author"],
        "source": item["url"],
        "licence": "Unsplash License (https://unsplash.com/license)",
    }


def download_demo(count: int = 50, dest: Path = DEMO_DIR) -> int:
    """Fetch ``count`` photos into ``dest`` and return how many are ready."""
    dest.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=8) as pool:
        credits = [c for c in pool.map(lambda it: download(it, dest), pick(count)) if c]
    (dest / "CREDITS.json").write_text(json.dumps(credits, ensure_ascii=False, indent=1), encoding="utf-8")
    return len(credits)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--count", type=int, default=50)
    parser.add_argument("--dest", type=Path, default=DEMO_DIR)
    args = parser.parse_args(argv)
    try:
        ready = download_demo(args.count, args.dest)
    except Exception as exc:
        print(f"Could not reach picsum.photos: {exc}", file=sys.stderr)
        return 1
    print(f"{ready}/{args.count} photos ready in {args.dest}")
    return 0 if ready else 1

"""Central configuration: paths, model names and defaults."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

IMAGE_MODEL = "sentence-transformers/clip-ViT-B-32"
TEXT_MODEL = "sentence-transformers/clip-ViT-B-32-multilingual-v1"
EMBED_DIM = 512

INDEX_VERSION = 1
# Where the index, logs and demo photos live. The packaged desktop app points
# this at a writable per-user folder; from a checkout it is the project root.
HOME = Path(os.environ.get("TASWIRA_HOME", ROOT))
INDEX_DIR = Path(os.environ.get("TASWIRA_INDEX_DIR", HOME / ".taswira_index"))
DEMO_DIR = HOME / "demo_photos"
LOG_DIR = HOME / "logs"

TOP_K = 12
BATCH_SIZE = 32
# CLIP resizes to 224px; decoding to this size first keeps memory and time low.
DECODE_SIZE = 448

IMAGE_EXTS = frozenset({".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff", ".heic", ".heif"})

PHOTOS_LIBRARY = Path.home() / "Pictures" / "Photos Library.photoslibrary"

"""Central configuration: paths, model name and defaults."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# In the packaged app the web files sit in the bundle's resource folder.
WEB_DIR = Path(getattr(sys, "_MEIPASS", ROOT)) / "web"

# SigLIP 2 embeds images and text in 100+ languages into one space.
MODEL = "google/siglip2-base-patch16-224"
EMBED_DIM = 768
TEXT_MAX_LENGTH = 64

INDEX_VERSION = 2
# Where the index, logs and demo photos live. The packaged desktop app points
# this at a writable per-user folder; from a checkout it is the project root.
HOME = Path(os.environ.get("TASWIRA_HOME", ROOT))
INDEX_DIR = Path(os.environ.get("TASWIRA_INDEX_DIR", HOME / ".taswira_index"))
DEMO_DIR = HOME / "demo_photos"
LOG_DIR = HOME / "logs"

BATCH_SIZE = 16
# The model resizes to 224px; decoding to this size first keeps memory and time low.
DECODE_SIZE = 448

# Relevance cutoff (see taswira/relevance.py). Tuned for the model above on
# labelled queries in English, French, Arabic and Darija.
TEXT_FLOOR = 0.08  # minimum text→photo cosine for a confident match
TEXT_NEAR_TOP = 0.35
IMAGE_FLOOR = 0.70  # minimum photo→photo cosine
IMAGE_NEAR_TOP = 0.4
MAX_BEST = 60  # never show more than this many "best" results
MAX_MORE = 24  # weaker results available behind "show more"

IMAGE_EXTS = frozenset({".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff", ".heic", ".heif"})

PHOTOS_LIBRARY = Path.home() / "Pictures" / "Photos Library.photoslibrary"

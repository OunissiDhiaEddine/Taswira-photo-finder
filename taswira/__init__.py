"""Taswira: multilingual semantic photo search."""

import os

# faiss and torch each bundle an OpenMP runtime on macOS. torch must be loaded
# first, otherwise loading model weights after faiss segfaults (see
# logs/DECISIONS.md). Importing it here guarantees the order for every entry point.
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

import torch  # noqa: E402, F401

__version__ = "0.1.0"

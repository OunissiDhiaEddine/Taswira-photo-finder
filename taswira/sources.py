"""Where photos come from: a plain folder or the macOS Photos library."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

from PIL import Image, ImageOps

from .config import DECODE_SIZE, IMAGE_EXTS, PHOTOS_LIBRARY

try:  # HEIC/HEIF (iPhone photos) support is optional
    from pillow_heif import register_heif_opener

    register_heif_opener()
except ImportError:  # pragma: no cover
    pass


def iter_images(folder: str | os.PathLike) -> Iterator[Path]:
    """Yield every image file under ``folder`` (recursive, hidden dirs skipped)."""
    root = Path(folder).expanduser()
    if not root.is_dir():
        raise NotADirectoryError(f"Not a folder: {root}")
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        for name in sorted(filenames):
            if not name.startswith(".") and Path(name).suffix.lower() in IMAGE_EXTS:
                yield Path(dirpath, name).resolve()


def photos_library_folder(library: str | os.PathLike | None = None) -> Path:
    """Return the folder holding original files inside a Photos library."""
    lib = Path(library).expanduser() if library else PHOTOS_LIBRARY
    originals = lib / "originals"
    if not lib.exists():
        raise FileNotFoundError(f"Photos library not found: {lib}")
    try:
        next(os.scandir(originals), None)
    except PermissionError as exc:
        raise PermissionError(
            f"macOS blocked access to {lib}. Grant Full Disk Access to your terminal in "
            "System Settings → Privacy & Security → Full Disk Access, then retry."
        ) from exc
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"No 'originals' folder in {lib}") from exc
    return originals


def load_image(path: str | os.PathLike, size: int = DECODE_SIZE) -> Image.Image | None:
    """Decode an image to a small upright RGB copy, or None if unreadable."""
    try:
        with Image.open(path) as img:
            img.draft("RGB", (size, size))  # fast reduced-size JPEG decode
            img = ImageOps.exif_transpose(img)
            img.thumbnail((size, size))
            return img.convert("RGB")
    except Exception:
        return None

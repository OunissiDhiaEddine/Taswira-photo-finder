"""The list of folders the user has added, kept next to the index."""

from __future__ import annotations

import json
from pathlib import Path


class Library:
    """Folders the user has added, remembered so they can be refreshed."""

    def __init__(self, index_dir: Path):
        self.path = index_dir / "library.json"
        self.folders: list[str] = []
        if self.path.exists():
            self.folders = json.loads(self.path.read_text(encoding="utf-8")).get("folders", [])

    def add(self, folder: str) -> None:
        if folder not in self.folders:
            self.folders.append(folder)
            self.save()

    def remove(self, folder: str) -> None:
        if folder in self.folders:
            self.folders.remove(folder)
            self.save()

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps({"folders": self.folders}, ensure_ascii=False, indent=1), encoding="utf-8"
        )

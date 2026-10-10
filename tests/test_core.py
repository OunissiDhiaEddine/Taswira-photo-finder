"""Core behaviour, tested with a fake embedder so no model is downloaded."""

import numpy as np
import pytest
from PIL import Image

from taswira.indexer import sync_folder
from taswira.sources import iter_images, load_image
from taswira.store import Entry, VectorStore

DIM = 8


class FakeEmbedder:
    """Maps an image to a unit vector derived from its mean colour."""

    def __init__(self):
        self.calls = 0

    def embed_images(self, images, batch_size=32):
        self.calls += len(images)
        out = np.zeros((len(images), DIM), np.float32)
        for row, image in zip(out, images, strict=True):
            row[:3] = np.asarray(image, np.float32).mean(axis=(0, 1)) + 1.0
        return out / np.linalg.norm(out, axis=1, keepdims=True)


def make_photos(folder, colours):
    folder.mkdir(parents=True, exist_ok=True)
    for name, colour in colours.items():
        Image.new("RGB", (32, 32), colour).save(folder / name)


@pytest.fixture
def photos(tmp_path):
    folder = tmp_path / "photos"
    make_photos(folder, {"red.jpg": (255, 0, 0), "green.png": (0, 255, 0), "blue.jpg": (0, 0, 255)})
    (folder / "notes.txt").write_text("not an image")
    (folder / "broken.jpg").write_bytes(b"nope")
    make_photos(folder / ".hidden", {"secret.jpg": (9, 9, 9)})
    return folder


def unit(*values):
    vector = np.zeros(DIM, np.float32)
    vector[: len(values)] = values
    return vector / np.linalg.norm(vector)


def test_iter_images_filters_and_recurses(photos):
    make_photos(photos / "sub", {"deep.webp": (1, 2, 3)})
    names = [p.name for p in iter_images(photos)]
    assert names == ["blue.jpg", "broken.jpg", "green.png", "red.jpg", "deep.webp"]


def test_load_image_handles_bad_files(photos):
    assert load_image(photos / "broken.jpg") is None
    assert load_image(photos / "red.jpg").mode == "RGB"


def test_store_roundtrip_search_and_remove(tmp_path):
    store = VectorStore(tmp_path / "idx", DIM)
    store.add(
        np.stack([unit(1), unit(0, 1), unit(0, 0, 1)]),
        [Entry("a", 1.0, 1), Entry("b", 1.0, 1), Entry("c", 1.0, 1)],
    )
    store.save()

    loaded = VectorStore.load(tmp_path / "idx", DIM)
    assert [e.path for e in loaded.entries] == ["a", "b", "c"]
    top = loaded.search(unit(0, 1), 2)[0]
    assert (top.entry.path, round(top.score, 5)) == ("b", 1.0)

    loaded.remove({0})
    assert [e.path for e in loaded.entries] == ["b", "c"]
    assert loaded.search(unit(0, 0, 1), 1)[0].entry.path == "c"
    assert len(loaded.search(unit(1), 12)) == 2


def test_sync_is_incremental(photos, tmp_path):
    store, embedder = VectorStore(tmp_path / "idx", DIM), FakeEmbedder()

    first = sync_folder(photos, store, embedder)
    assert (first.found, first.added, first.failed) == (4, 3, 1)

    second = sync_folder(photos, store, embedder)
    assert (second.added, second.skipped) == (0, 3)
    assert embedder.calls == 3  # nothing was embedded twice

    make_photos(photos, {"white.jpg": (255, 255, 255)})
    (photos / "red.jpg").unlink()
    third = sync_folder(photos, store, embedder)
    assert (third.added, third.removed, third.skipped) == (1, 1, 2)

    reloaded = VectorStore.load(tmp_path / "idx", DIM)
    assert sorted(e.path.rsplit("/", 1)[1] for e in reloaded.entries) == [
        "blue.jpg",
        "green.png",
        "white.jpg",
    ]


def test_sync_reembeds_modified_files_and_keeps_other_folders(photos, tmp_path):
    other = tmp_path / "other"
    make_photos(other, {"grey.jpg": (128, 128, 128)})
    store, embedder = VectorStore(tmp_path / "idx", DIM), FakeEmbedder()
    sync_folder(other, store, embedder)
    sync_folder(photos, store, embedder)
    assert len(store) == 4

    Image.new("RGB", (64, 64), (10, 200, 10)).save(photos / "green.png")
    stats = sync_folder(photos, store, embedder)
    assert (stats.added, stats.removed) == (1, 1)
    assert len(store) == 4
    assert any(e.path.endswith("grey.jpg") for e in store.entries)


def test_search_finds_the_matching_colour(photos, tmp_path):
    store, embedder = VectorStore(tmp_path / "idx", DIM), FakeEmbedder()
    sync_folder(photos, store, embedder)
    query = embedder.embed_images([Image.new("RGB", (8, 8), (0, 0, 250))])[0]
    assert store.search(query, 1)[0].entry.path.endswith("blue.jpg")

"""Core behaviour, tested with a fake embedder so no model is downloaded."""

import numpy as np
import pytest
from PIL import Image

from taswira.engine import rank
from taswira.indexer import sync_folder
from taswira.relevance import count_best
from taswira.sources import iter_images, load_image
from taswira.store import Entry, VectorStore

DIM = 8


class FakeEmbedder:
    """Maps an image to a unit vector derived from its mean colour."""

    device = "cpu"
    ready = True

    def __init__(self):
        self.calls = 0

    def load(self):
        pass

    def embed_images(self, images, batch_size=32):
        self.calls += len(images)
        out = np.zeros((len(images), DIM), np.float32)
        for row, image in zip(out, images, strict=True):
            row[:3] = np.asarray(image, np.float32).mean(axis=(0, 1)) + 1.0
        return out / np.linalg.norm(out, axis=1, keepdims=True)

    def embed_texts(self, texts, batch_size=32):
        colours = {"red": (255, 0, 0), "green": (0, 255, 0), "blue": (0, 0, 255)}
        return self.embed_images([Image.new("RGB", (4, 4), colours.get(t, (90, 90, 90))) for t in texts])


def make_photos(folder, colours):
    folder.mkdir(parents=True, exist_ok=True)
    for name, colour in colours.items():
        Image.new("RGB", (48, 32), colour).save(folder / name)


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
        [Entry("a", 1.0, 1), Entry("b", 1.0, 1), Entry("c", 1.0, 1, 0.75)],
    )
    store.save()

    loaded = VectorStore.load(tmp_path / "idx", DIM)
    assert [e.path for e in loaded.entries] == ["a", "b", "c"]
    assert loaded.entries[2].ratio == 0.75
    top = loaded.search(unit(0, 1), 2)[0]
    assert (top.entry.path, round(top.score, 5)) == ("b", 1.0)
    assert loaded.position(loaded.entries[1].key) == 1

    loaded.remove({0})
    assert [e.path for e in loaded.entries] == ["b", "c"]
    assert loaded.position(loaded.entries[1].key) == 1
    assert loaded.search(unit(0, 0, 1), 1)[0].entry.path == "c"
    assert len(loaded.search(unit(1), 12)) == 2
    assert loaded.background(unit(0, 1)).shape == (2,)


def test_sync_is_incremental(photos, tmp_path):
    store, embedder = VectorStore(tmp_path / "idx", DIM), FakeEmbedder()

    first = sync_folder(photos, store, embedder)
    assert (first.found, first.added, first.failed) == (4, 3, 1)
    assert store.entries[0].ratio == 1.5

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


BACKGROUND = np.array([0.02, 0.03, 0.04, 0.05, 0.03, 0.04], np.float32)


@pytest.mark.parametrize(
    ("scores", "expected"),
    [
        ([0.15, 0.05, 0.04], 1),  # one clear winner
        ([0.15, 0.14, 0.13, 0.05], 3),  # several good matches are all kept
        ([0.07, 0.06, 0.05], 0),  # nothing clears the floor: no confident match
        ([0.15, 0.09, 0.085], 1),  # above the floor but far behind the top
        ([], 0),
    ],
)
def test_cutoff_keeps_only_strong_matches(scores, expected):
    assert count_best(scores, BACKGROUND, floor=0.08, near_top=0.35) == expected


def test_cutoff_ignores_an_exact_duplicate_when_judging_the_rest():
    background = np.array([0.6, 0.62, 0.65, 0.63], np.float32)
    assert count_best([1.0, 0.86, 0.85, 0.66], background, floor=0.7, near_top=0.4) == 3
    assert count_best([1.0, 0.66, 0.6], background, floor=0.7, near_top=0.4) == 1


def test_rank_splits_best_from_weaker_and_can_exclude_the_seed(photos, tmp_path):
    store, embedder = VectorStore(tmp_path / "idx", DIM), FakeEmbedder()
    sync_folder(photos, store, embedder)
    query = embedder.embed_texts(["blue"])[0]

    results = rank(store, query, floor=0.9, near_top=0.35)
    assert [h.entry.path.rsplit("/", 1)[1] for h in results.best] == ["blue.jpg"]
    assert len(results.more) == 2

    blue = results.best[0].position
    without_seed = rank(store, query, floor=0.9, near_top=0.35, exclude=blue)
    assert not without_seed.confident
    assert len(without_seed.more) == 2

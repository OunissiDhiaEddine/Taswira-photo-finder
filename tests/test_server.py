"""The HTTP API, driven through FastAPI's test client with a fake embedder."""

import io
import time

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from taswira import config, server
from taswira.store import VectorStore
from tests.test_core import DIM, FakeEmbedder, make_photos


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "TEXT_FLOOR", 0.9)
    monkeypatch.setattr("taswira.engine.TEXT_FLOOR", 0.9)
    monkeypatch.setattr("taswira.engine.IMAGE_FLOOR", 0.9)
    folder = tmp_path / "photos"
    make_photos(folder, {"red.jpg": (255, 0, 0), "green.png": (0, 255, 0), "blue.jpg": (0, 0, 255)})
    index_dir = tmp_path / "idx"
    app = server.create_app(VectorStore(index_dir, DIM), FakeEmbedder(), index_dir, warm_up=False)
    with TestClient(app) as http:
        http.folder = str(folder)
        yield http


def index(client, **body):
    assert client.post("/api/index", json=body).status_code == 200
    for _ in range(200):
        status = client.get("/api/status").json()
        if not status["job"]["running"]:
            return status
        time.sleep(0.02)
    raise AssertionError("indexing did not finish")


def test_empty_library(client):
    status = client.get("/api/status").json()
    assert (status["count"], status["folders"]) == (0, [])
    assert client.get("/api/search", params={"q": "red"}).status_code == 409
    assert client.get("/").status_code == 200
    assert "serviceWorker" in client.get("/app.js").text
    assert client.get("/manifest.json").json()["short_name"] == "Taswira"


def test_index_then_search_and_similar(client):
    status = index(client, source="folder", folder=client.folder)
    assert (status["count"], status["folders"], status["job"]["error"]) == (3, [client.folder], "")

    found = client.get("/api/search", params={"q": "red"}).json()
    assert found["confident"] and [p["name"] for p in found["best"]] == ["red.jpg"]
    assert len(found["more"]) == 2
    assert found["best"][0]["ratio"] == 1.5

    key = found["best"][0]["id"]
    thumb = client.get(f"/api/thumb/{key}", params={"s": 320})
    assert thumb.headers["content-type"] == "image/jpeg"
    assert Image.open(io.BytesIO(thumb.content)).size == (48, 32)
    assert client.get(f"/api/photo/{key}").status_code == 200
    assert client.get("/api/thumb/nope").status_code == 404

    like = client.get(f"/api/similar/{key}").json()
    assert like["seed"]["name"] == "red.jpg"
    assert "red.jpg" not in [p["name"] for p in like["best"] + like["more"]]

    buffer = io.BytesIO()
    Image.new("RGB", (20, 20), (0, 0, 250)).save(buffer, "PNG")
    upload = client.post("/api/similar", files={"file": ("mine.png", buffer.getvalue(), "image/png")}).json()
    assert [p["name"] for p in upload["best"]] == ["blue.jpg"]
    assert client.post("/api/similar", files={"file": ("x.png", b"junk", "image/png")}).status_code == 400

    assert len(client.get("/api/browse").json()["photos"]) == 3


def test_bad_folder_reports_an_error_and_folder_can_be_removed(client):
    status = index(client, source="folder", folder="/no/such/folder")
    assert "not found" in status["job"]["error"].lower()

    index(client, source="folder", folder=client.folder)
    assert client.delete("/api/folder", params={"folder": client.folder}).json() == {"count": 0}
    assert client.get("/api/status").json()["folders"] == []


def test_an_index_from_an_older_version_is_rebuilt_from_its_folders(tmp_path):
    index_dir = tmp_path / "idx"
    old = VectorStore(index_dir, DIM)
    old.save()
    meta = old.meta_path.read_text().replace('"version": 2', '"version": 1')
    old.meta_path.write_text(
        meta.replace(
            '"items": []', '"items": [{"path": "/pics/trip/a.jpg"}, {"path": "/pics/trip/day2/b.jpg"}]'
        )
    )

    assert len(server.open_store(index_dir)) == 0
    assert server.Library(index_dir).folders == ["/pics/trip"]

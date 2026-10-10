"""Local web server: JSON API plus the static web app in web/."""

from __future__ import annotations

import hashlib
import io
import json
import subprocess
import sys
import threading
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import __version__
from .config import DEMO_DIR, INDEX_DIR, MODEL, WEB_DIR
from .demo import download_demo
from .embedder import Embedder
from .engine import Results, search_image, search_similar, search_text
from .indexer import sync_folder
from .library import Library
from .log import get_logger
from .sources import load_image, photos_library_folder
from .store import Entry, Hit, VectorStore

log = get_logger(__name__)

BROWSER_FORMATS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
THUMB_SIZES = {320, 640, 1600}


class IndexRequest(BaseModel):
    source: str  # "folder" | "photos" | "demo" | "refresh"
    folder: str | None = None


class Job:
    """Progress of the one background indexing run."""

    def __init__(self):
        self.running = False
        self.phase = ""
        self.done = 0
        self.total = 0
        self.message = ""
        self.error = ""

    def snapshot(self) -> dict:
        return dict(vars(self))


class Shell(StaticFiles):
    """The web app's files, always revalidated so an update shows up at once."""

    async def get_response(self, path: str, scope) -> Response:
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response


def folders_of_old_index(index_dir: Path) -> list[str]:
    """Folders behind an index this version cannot read, so they can be re-indexed."""
    try:
        items = json.loads((index_dir / "paths.json").read_text(encoding="utf-8"))["items"]
        parents = sorted({str(Path(item["path"]).parent) for item in items})
    except (OSError, ValueError, KeyError, TypeError):
        return []
    roots = [p for p in parents if not any(p.startswith(other + "/") for other in parents)]
    return roots if len(roots) <= 20 else []


def open_store(index_dir: Path) -> VectorStore:
    try:
        return VectorStore.load(index_dir)
    except ValueError as exc:  # built by an older version: start clean and re-index its folders
        log.warning("%s Starting with an empty index.", exc)
        library = Library(index_dir)
        for folder in folders_of_old_index(index_dir):
            library.add(folder)
        return VectorStore(index_dir)


def create_app(
    store: VectorStore | None = None,
    embedder: Embedder | None = None,
    index_dir: Path = INDEX_DIR,
    warm_up: bool = True,
) -> FastAPI:
    index_dir = Path(index_dir)
    store = store if store is not None else open_store(index_dir)
    embedder = embedder or Embedder()
    library = Library(index_dir)
    job = Job()
    job_lock = threading.Lock()
    thumbs = index_dir / "thumbs"

    app = FastAPI(title="Taswira", version=__version__, docs_url=None, redoc_url=None)

    # ---- helpers -------------------------------------------------------------

    def photo(hit: Hit) -> dict:
        entry = hit.entry
        return {
            "id": entry.key,
            "name": Path(entry.path).name,
            "path": entry.path,
            "ratio": entry.ratio,
            "score": round(hit.score, 4),
            "v": int(entry.mtime),
        }

    def payload(results: Results, **extra) -> dict:
        return {
            "confident": results.confident,
            "best": [photo(h) for h in results.best],
            "more": [photo(h) for h in results.more],
            **extra,
        }

    def entry_for(key: str) -> tuple[int, Entry]:
        position = store.position(key)
        if position is None:
            raise HTTPException(404, "Photo not in the library")
        return position, store.entries[position]

    def require_photos() -> None:
        if not len(store):
            raise HTTPException(409, "The library is empty")

    def run(request: IndexRequest) -> None:
        def progress(done: int, total: int) -> None:
            job.phase, job.done, job.total = "Reading photos", done, total

        try:
            if request.source == "demo":
                job.phase = "Downloading demo photos"
                download_demo()
                folders = [str(DEMO_DIR)]
            elif request.source == "photos":
                folders = [str(photos_library_folder())]
            elif request.source == "refresh":
                folders = list(library.folders)
            else:
                folder = Path(request.folder or "").expanduser()
                if not request.folder or not folder.is_dir():
                    raise NotADirectoryError(f"Folder not found: {request.folder}")
                folders = [str(folder.resolve())]

            if not embedder.ready:
                job.phase = "Loading the search model (the first time downloads about 1.5 GB)"
                embedder.load()
            added = removed = failed = 0
            for folder in folders:
                job.phase, job.done, job.total = "Scanning", 0, 0
                if not Path(folder).is_dir():
                    log.warning("Folder is gone, skipped: %s", folder)
                    continue
                stats = sync_folder(folder, store, embedder, progress=progress)
                library.add(folder)
                added, removed, failed = added + stats.added, removed + stats.removed, failed + stats.failed
            job.message = f"{added} added, {removed} removed" + (f", {failed} unreadable" if failed else "")
        except Exception as exc:  # shown to the user in the library panel
            log.exception("Indexing failed")
            job.error = str(exc)
        finally:
            job.running = False
            job.phase = ""

    def start(request: IndexRequest) -> None:
        with job_lock:
            if job.running:
                raise HTTPException(409, "Indexing is already running")
            job.__init__()
            job.running = True
            job.phase = "Starting"
        threading.Thread(target=run, args=(request,), daemon=True).start()

    # ---- API -----------------------------------------------------------------

    @app.get("/api/status")
    def status() -> dict:
        return {
            "version": __version__,
            "count": len(store),
            "model": MODEL,
            "model_ready": embedder.ready,
            "device": embedder.device,
            "folders": library.folders,
            "has_demo": DEMO_DIR.is_dir(),
            "mac": sys.platform == "darwin",
            "job": job.snapshot(),
        }

    @app.get("/api/search")
    def search(q: str) -> dict:
        require_photos()
        query = q.strip()
        if not query:
            raise HTTPException(400, "Empty query")
        return payload(search_text(store, embedder, query), query=query)

    @app.get("/api/similar/{key}")
    def similar(key: str) -> dict:
        position, entry = entry_for(key)
        seed = photo(Hit(position, entry, 1.0))
        return payload(search_similar(store, position), seed=seed)

    @app.post("/api/similar")
    def similar_upload(file: UploadFile = File(...)) -> dict:  # noqa: B008
        require_photos()
        image = load_image(io.BytesIO(file.file.read()))
        if image is None:
            raise HTTPException(400, "That file could not be read as an image")
        return payload(search_image(store, embedder, image), upload=file.filename or "your photo")

    @app.get("/api/browse")
    def browse(limit: int = 60) -> dict:
        entries = store.entries[-max(1, min(limit, 200)) :][::-1]
        return {"photos": [photo(Hit(-1, e, 0.0)) for e in entries]}

    @app.get("/api/thumb/{key}")
    def thumb(key: str, s: int = 640) -> Response:
        _, entry = entry_for(key)
        size = s if s in THUMB_SIZES else 640
        tag = hashlib.sha1(f"{entry.path}|{entry.mtime}|{entry.size}|{size}".encode()).hexdigest()
        cached = thumbs / tag[:2] / f"{tag}.jpg"
        if not cached.exists():
            image = load_image(entry.path, size)
            if image is None:
                raise HTTPException(404, "The file is missing or unreadable")
            cached.parent.mkdir(parents=True, exist_ok=True)
            image.save(cached, "JPEG", quality=84, optimize=True)
        return FileResponse(cached, media_type="image/jpeg", headers={"Cache-Control": "max-age=31536000"})

    @app.get("/api/photo/{key}")
    def full(key: str) -> Response:
        _, entry = entry_for(key)
        if Path(entry.path).suffix.lower() in BROWSER_FORMATS and Path(entry.path).exists():
            return FileResponse(entry.path, headers={"Cache-Control": "max-age=3600"})
        return thumb(key, 1600)

    @app.post("/api/index")
    def index(request: IndexRequest) -> dict:
        start(request)
        return {"started": True}

    @app.delete("/api/folder")
    def forget(folder: str) -> dict:
        root = folder.rstrip("/") + "/"
        store.remove({i for i, e in enumerate(store.entries) if e.path.startswith(root)})
        store.save()
        library.remove(folder)
        return {"count": len(store)}

    @app.post("/api/pick-folder")
    def pick_folder() -> dict:
        if sys.platform != "darwin":
            raise HTTPException(501, "The folder picker is only available on macOS")
        script = 'POSIX path of (choose folder with prompt "Choose a folder of photos")'
        done = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=600)
        return {"folder": done.stdout.strip() or None}

    @app.post("/api/reveal/{key}")
    def reveal(key: str) -> dict:
        _, entry = entry_for(key)
        if sys.platform != "darwin":
            raise HTTPException(501, "Only available on macOS")
        subprocess.run(["open", "-R", entry.path], check=False)
        return {"ok": True}

    @app.get("/sw.js")
    def service_worker() -> Response:
        return FileResponse(
            WEB_DIR / "sw.js", media_type="text/javascript", headers={"Cache-Control": "no-cache"}
        )

    app.mount("/", Shell(directory=WEB_DIR, html=True), name="web")

    if warm_up:
        threading.Thread(target=embedder.load, daemon=True).start()
        if library.folders and not len(store):  # the index was reset by an upgrade
            start(IndexRequest(source="refresh"))

    return app


def main() -> None:
    import argparse

    import uvicorn

    parser = argparse.ArgumentParser(description="Run the Taswira web app")
    parser.add_argument("--port", type=int, default=8501)
    parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args()
    uvicorn.run(create_app(), host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()

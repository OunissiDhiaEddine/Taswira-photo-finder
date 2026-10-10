"""Taswira Photo Finder — Streamlit UI.

streamlit run app.py
"""

from __future__ import annotations

import io
import os
import sys
from pathlib import Path

import streamlit as st
from PIL import Image, ImageOps

from taswira.config import DEMO_DIR, INDEX_DIR, TOP_K
from taswira.demo import download_demo
from taswira.embedder import Embedder
from taswira.indexer import sync_folder
from taswira.sources import load_image, photos_library_folder
from taswira.store import Hit, VectorStore

COLUMNS = 4
THUMB = (480, 360)
MODE_TEXT, MODE_SIMILAR = "Describe it", "Find similar"

PWA_HEAD = """
<script>
(() => {
  const head = window.document.head;
  if (head.querySelector('link[rel="manifest"]')) return;
  const add = (tag, attrs) => head.appendChild(Object.assign(document.createElement(tag), attrs));
  add("link", {rel: "manifest", href: "app/static/manifest.json"});
  add("link", {rel: "apple-touch-icon", href: "app/static/icon-192.png"});
  add("meta", {name: "theme-color", content: "#0f766e"});
  add("meta", {name: "apple-mobile-web-app-capable", content: "yes"});
})();
</script>
<style>
  /* Arabic and Darija queries flow right-to-left automatically */
  input[type="text"] { unicode-bidi: plaintext; text-align: start; }
  [data-testid="stImage"] img { border-radius: 10px; }
</style>
"""


@st.cache_resource(show_spinner="Loading the CLIP models…")
def get_embedder() -> Embedder:
    return Embedder()


@st.cache_resource(show_spinner=False)
def get_store() -> VectorStore:
    return VectorStore.load(INDEX_DIR)


@st.cache_data(show_spinner=False, max_entries=512)
def embed_text(query: str):
    return get_embedder().embed_texts([query])[0]


@st.cache_data(show_spinner=False, max_entries=2048)
def thumbnail(path: str, mtime: float) -> Image.Image | None:
    image = load_image(path, max(THUMB) * 2)
    return ImageOps.fit(image, THUMB) if image else None


def run_index(folder: str | os.PathLike) -> None:
    store = get_store()
    bar = st.sidebar.progress(0.0, text="Scanning…")

    def progress(done: int, total: int) -> None:
        bar.progress(done / total, text=f"Embedding {done}/{total}")

    try:
        stats = sync_folder(folder, store, get_embedder(), progress=progress)
    except OSError as exc:
        bar.empty()
        st.sidebar.error(str(exc))
        return
    bar.empty()
    thumbnail.clear()
    st.session_state.pop("seed", None)  # positions may have shifted
    st.sidebar.success(stats.summary())


def show_similar_to(position: int) -> None:
    st.session_state.seed = position
    st.session_state.mode = MODE_SIMILAR


def sidebar() -> None:
    store = get_store()
    st.sidebar.header("Library")
    st.sidebar.metric("Photos indexed", f"{len(store):,}")
    folder = st.sidebar.text_input("Folder to index", value=str(DEMO_DIR))
    if st.sidebar.button("Index this folder", type="primary", width="stretch"):
        if Path(folder).expanduser().is_dir():
            run_index(folder)
        else:
            st.sidebar.error("That folder does not exist.")
    if not DEMO_DIR.is_dir() and st.sidebar.button("Get 50 demo photos", width="stretch"):
        try:
            with st.sidebar.status("Downloading demo photos…"):
                download_demo()
        except OSError as exc:
            st.sidebar.error(f"Download failed: {exc}")
        else:
            run_index(DEMO_DIR)
            st.rerun()
    if sys.platform == "darwin" and st.sidebar.button("Index my Photos library", width="stretch"):
        try:
            run_index(photos_library_folder())
        except OSError as exc:
            st.sidebar.error(str(exc))
    st.sidebar.caption(
        f"Only new or changed photos are embedded. Running on **{get_embedder().device}**. "
        "Photos never leave this computer."
    )


def grid(hits: list[Hit], key: str) -> None:
    if not hits:
        st.info("No results.")
        return
    for row in range(0, len(hits), COLUMNS):
        for col, hit in zip(st.columns(COLUMNS), hits[row : row + COLUMNS], strict=False):
            with col:
                image = thumbnail(hit.entry.path, hit.entry.mtime)
                if image is None:
                    st.warning("File missing. Re-index the folder.")
                    continue
                st.image(image, width="stretch")
                name = Path(hit.entry.path).name
                st.caption(f"**{hit.score:.3f}** · {name}", help=hit.entry.path)
                st.button(
                    "More like this",
                    key=f"{key}-{hit.position}",
                    on_click=show_similar_to,
                    args=(hit.position,),
                    width="stretch",
                )


def text_mode(store: VectorStore) -> None:
    query = st.text_input(
        "Describe the photo",
        placeholder="a boat on a lake · coucher de soleil sur la mer · جبال فيها الثلج",
        label_visibility="collapsed",
    ).strip()
    if query:
        grid(store.search(embed_text(query), TOP_K), "text")
    else:
        st.caption("Type a description in English, French, Arabic or Darija.")


def similar_mode(store: VectorStore) -> None:
    seed = st.session_state.get("seed")
    if seed is not None and seed < len(store):
        entry = store.entries[seed]
        left, right = st.columns([1, 3])
        with left:
            image = thumbnail(entry.path, entry.mtime)
            if image:
                st.image(image, width="stretch")
        with right:
            st.write(f"Photos similar to **{Path(entry.path).name}**")
            if st.button("Use an uploaded photo instead"):
                del st.session_state["seed"]
                st.rerun()
        hits = [h for h in store.search(store.vector(seed), TOP_K + 1) if h.position != seed]
        grid(hits[:TOP_K], "seed")
        return

    upload = st.file_uploader(
        "Upload a photo to find similar ones",
        type=["jpg", "jpeg", "png", "webp", "heic", "heif", "bmp", "gif", "tif", "tiff"],
    )
    if upload is None:
        return
    image = load_image(io.BytesIO(upload.getvalue()))
    if image is None:
        st.error("That file could not be read as an image.")
        return
    st.image(image, width=240)
    grid(store.search(get_embedder().embed_images([image])[0], TOP_K), "upload")


def main() -> None:
    st.set_page_config(page_title="Taswira Photo Finder", page_icon="static/icon-192.png", layout="wide")
    st.html(PWA_HEAD, unsafe_allow_javascript=True)
    sidebar()

    st.title("Taswira")
    st.caption("Find your photos by describing them · Retrouvez vos photos · لقى تصاورك بالكلام")

    store = get_store()
    if not len(store):
        st.info(
            "The index is empty. Pick a folder in the sidebar and press **Index this folder**, "
            "or press **Get 50 demo photos** for a quick try."
        )
        return

    st.session_state.setdefault("mode", MODE_TEXT)
    mode = st.segmented_control("Mode", [MODE_TEXT, MODE_SIMILAR], key="mode", label_visibility="collapsed")
    if mode == MODE_SIMILAR:
        similar_mode(store)
    else:
        text_mode(store)


main()

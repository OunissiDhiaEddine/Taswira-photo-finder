# Taswira Photo Finder

Search a folder of photos, or your macOS Photos library, by describing what you
are looking for in **English, French, Arabic or Darija**. Everything runs
locally: your photos never leave your computer.

- **Text → photo**: `a boat on a lake`, `coucher de soleil sur la mer`, `جبال فيها الثلج`
- **Photo → photo**: upload a picture, or press *More like this* on any result
- **Incremental index**: only new or changed files are embedded on later runs
- **Installable**: ships a web app manifest, so the browser can install it as an app

## Install on a Mac (no terminal)

Download `Taswira.dmg` from the [latest release](../../releases/latest), open it and
drag **Taswira** into **Applications**. Apple silicon only.

The app is not notarised by Apple yet, so the first launch is blocked. Open
**System Settings → Privacy & Security**, scroll to the message about Taswira
and press **Open Anyway**. On first use the app downloads the search models (~1 GB).

## Quick start from source

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python scripts/download_demo.py     # ~50 free-licence demo photos
python index.py demo_photos         # build the index (downloads the models once, ~1 GB)
streamlit run app.py                # open http://localhost:8501
```

Index your own photos:

```bash
python index.py ~/Pictures/Holidays
python index.py --photos-library    # macOS Photos app (terminal needs Full Disk Access)
```

Search from the terminal:

```bash
python search.py "un chien sur la plage"
python search.py --image some_photo.jpg -k 5
```

## How it works

| Piece | Choice |
|-------|--------|
| Image encoder | `sentence-transformers/clip-ViT-B-32` |
| Text encoder | `sentence-transformers/clip-ViT-B-32-multilingual-v1` (same vector space, 50+ languages) |
| Device | CUDA, then Apple MPS, then CPU, picked automatically |
| Index | FAISS `IndexFlatIP` on normalised vectors (`.taswira_index/index.faiss`) + `paths.json` |
| UI | Streamlit, top 12 results with cosine similarity scores |

Scores are cosine similarities. Text-to-photo matches typically land between
0.20 and 0.35; photo-to-photo matches are much higher (0.7+).

## Project layout

```
app.py                 Streamlit UI
index.py               build / update the index
search.py              terminal search
desktop.py             native window for the packaged Mac app
taswira/               config, embedder, sources, store, indexer, demo, logging
scripts/               demo downloader, icon generator
packaging/             macOS .app and .dmg build
static/                PWA manifest and icons
tests/                 unit tests (no model download needed)
```

## Development

```bash
pip install -r requirements-dev.txt
pytest -q && ruff check . && ruff format --check .

python desktop.py                   # the app in a native window
packaging/build_macos.sh            # builds dist/Taswira.app and dist/Taswira.dmg
```

## Limits

- Darija written in Arabic script works well; Latin-script Darija ("Arabizi") is weak.
- The app needs its local Python server, so the installed web app does not work offline.
- Photos that iCloud has offloaded from the Mac are not on disk and are skipped.

## Credits

Demo photos are served by [Lorem Picsum](https://picsum.photos) under the
[Unsplash License](https://unsplash.com/license); authors are listed in
`demo_photos/CREDITS.json` after download.

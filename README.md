# Taswira Photo Finder

Find a photo by describing it, in **English, French, Arabic or Darija**. Point
Taswira at a folder or at your macOS Photos library; everything runs on your
computer and your photos never leave it.

- **Describe it**: `a laptop on a desk`, `vieilles voitures`, `غروب الشمس`, `جبل فيه الثلج`
- **Only the best matches**: results are cut off where relevance drops, instead of
  always filling the screen. Weaker matches stay one click away.
- **Find similar**: drop, paste or upload a picture, or press the similar button on any photo
- **Incremental**: only new or changed files are read on later runs
- **Installable**: a Mac app, and a web app the browser can install

## Install on a Mac (no terminal)

Download `Taswira.dmg` from the [latest release](../../releases/latest), open it and
drag **Taswira** into **Applications**. Apple silicon only.

The app is not notarised by Apple yet, so the first launch is blocked. Open
**System Settings → Privacy & Security**, scroll to the message about Taswira
and press **Open Anyway**. On first use the app downloads the search model (about 1.5 GB).

## Run from source

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python -m taswira.server            # open http://localhost:8501
```

Add photos from the Library panel (a folder, the Photos library, or 50 demo
photos), or from the terminal:

```bash
python scripts/download_demo.py     # ~50 free-licence demo photos
python index.py demo_photos
python index.py ~/Pictures/Holidays
python index.py --photos-library    # macOS Photos app (terminal needs Full Disk Access)

python search.py "un chien sur la plage"
python search.py --image some_photo.jpg --more
```

## How it works

| Piece | Choice |
|-------|--------|
| Model | [SigLIP 2](https://huggingface.co/google/siglip2-base-patch16-224) base: one multilingual model for images and text, 768-d |
| Device | CUDA, then Apple MPS, then CPU, picked automatically |
| Index | FAISS `IndexFlatIP` on normalised vectors (`.taswira_index/index.faiss`) + `paths.json` |
| Cutoff | A match must clear an absolute floor and stay close to the top result, relative to how the query scores on the whole library (`taswira/relevance.py`) |
| Server | FastAPI on localhost, thumbnails cached on disk |
| Interface | Plain HTML, CSS and JavaScript in `web/`, with a web app manifest and service worker |
| Mac app | pywebview window around the same server, packaged with PyInstaller |

### Why this model

Measured on the 50 demo photos with 14 labelled subjects, each asked in five
ways. The number is how often the right photo came first, out of 14:

| Query language | CLIP ViT-B/32 + multilingual text | SigLIP 2 base |
|----------------|:---:|:---:|
| English | 14 | 14 |
| French | 11 | 12 |
| Arabic | 8 | 13 |
| Darija, Arabic script | 8 | 8 |
| Darija, Latin script | 1 | 3 |

With the cutoff on, English, French and Arabic returned the right photo among
the best matches for all 14 subjects, showing one to two photos on average.

## Project layout

```
taswira/     config, embedder, store, indexer, relevance, engine, server, demo
web/         the interface: index.html, app.css, app.js, sw.js, manifest, icons
index.py     build or update the index from the terminal
search.py    search from the terminal
desktop.py   native window for the packaged Mac app
packaging/   macOS .app and .dmg build
scripts/     demo downloader, icon generator
tests/       unit and API tests (no model download needed)
```

## Development

```bash
pip install -r requirements-dev.txt
pytest -q && ruff check . && ruff format --check .

python desktop.py                   # the app in a native window
packaging/build_macos.sh            # builds dist/Taswira.app and dist/Taswira.dmg
```

## Limits

- Darija works when the words are close to Arabic. Darija full of French
  loanwords, or written in Latin letters, often finds no confident match.
- The app needs its local server, so the web app shell opens offline but search does not.
- Photos that iCloud has offloaded from the Mac are not on disk and are skipped.
- An index built by version 0.1 cannot be reused, because the model changed. Its folders are re-indexed automatically on first launch.

## Credits

Demo photos are served by [Lorem Picsum](https://picsum.photos) under the
[Unsplash License](https://unsplash.com/license); authors are listed in
`demo_photos/CREDITS.json` after download. SigLIP 2 is published by Google
under the Apache 2.0 licence.

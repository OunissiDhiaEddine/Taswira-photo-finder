# PyInstaller spec for the macOS app. Build with packaging/build_macos.sh.
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules, copy_metadata

ROOT = Path(SPECPATH).parent

datas = [(str(ROOT / "app.py"), "."), (str(ROOT / "static"), "static")]
# app.py is shipped as data and run by Streamlit, so its imports are listed by hand.
binaries, hiddenimports = [], [*collect_submodules("taswira"), "pillow_heif", "PIL.ImageOps"]

for package in ("streamlit", "sentence_transformers", "transformers", "tokenizers", "faiss", "webview"):
    pkg_datas, pkg_binaries, pkg_hidden = collect_all(package)
    datas += pkg_datas
    binaries += pkg_binaries
    hiddenimports += pkg_hidden

for dist in ("streamlit", "sentence-transformers", "transformers", "tokenizers", "huggingface-hub",
             "safetensors", "torch", "tqdm", "regex", "requests", "packaging", "filelock", "numpy", "pyyaml"):
    datas += copy_metadata(dist)

a = Analysis(
    [str(ROOT / "desktop.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["pytest", "ruff", "tkinter", "matplotlib", "IPython", "notebook"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Taswira", console=False, target_arch="arm64")
coll = COLLECT(exe, a.binaries, a.datas, name="Taswira")
app = BUNDLE(
    coll,
    name="Taswira.app",
    icon=str(ROOT / "packaging" / "Taswira.icns"),
    bundle_identifier="com.taswira.photofinder",
    version="0.1.0",
    info_plist={
        "CFBundleDisplayName": "Taswira",
        "CFBundleShortVersionString": "0.1.0",
        "LSMinimumSystemVersion": "12.0",
        "NSHighResolutionCapable": True,
        "NSPhotoLibraryUsageDescription": "Taswira indexes your photos on this Mac so you can search them.",
        "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True},
    },
)

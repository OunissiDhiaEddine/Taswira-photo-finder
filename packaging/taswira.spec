# PyInstaller spec for the macOS app. Build with packaging/build_macos.sh.
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules, copy_metadata

ROOT = Path(SPECPATH).parent

datas = [(str(ROOT / "web"), "web")]
# The server is imported lazily by desktop.py, so its modules are listed by hand.
binaries, hiddenimports = [], [*collect_submodules("taswira"), "pillow_heif", "PIL.ImageOps"]

for package in ("transformers", "tokenizers", "faiss", "webview", "uvicorn"):
    pkg_datas, pkg_binaries, pkg_hidden = collect_all(package)
    datas += pkg_datas
    binaries += pkg_binaries
    hiddenimports += pkg_hidden

for dist in ("transformers", "tokenizers", "huggingface-hub", "safetensors", "torch", "tqdm",
             "regex", "requests", "packaging", "filelock", "numpy", "pyyaml"):
    datas += copy_metadata(dist)

a = Analysis(
    [str(ROOT / "desktop.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["pytest", "ruff", "tkinter", "matplotlib", "IPython", "notebook", "streamlit", "pandas",
              "pyarrow", "altair", "pydeck", "sentence_transformers", "sklearn", "scipy"],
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
    version="0.2.0",
    info_plist={
        "CFBundleDisplayName": "Taswira",
        "CFBundleShortVersionString": "0.2.0",
        "LSMinimumSystemVersion": "12.0",
        "NSHighResolutionCapable": True,
        "NSPhotoLibraryUsageDescription": "Taswira indexes your photos on this Mac so you can search them.",
        "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True},
    },
)

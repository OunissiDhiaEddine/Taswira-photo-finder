#!/bin/bash
# Build dist/Taswira.app and dist/Taswira.dmg (Apple silicon).
#   pip install -r requirements.txt pyinstaller pywebview
#   packaging/build_macos.sh
set -euo pipefail
cd "$(dirname "$0")/.."

PY=${PYTHON:-.venv/bin/python}

# App icon from the PWA icon generator
ICONSET=$(mktemp -d)/Taswira.iconset
mkdir -p "$ICONSET"
"$PY" - "$ICONSET" <<'PY'
import sys
sys.path.insert(0, "scripts")
from make_icons import icon
for size in (16, 32, 128, 256, 512):
    icon(size).save(f"{sys.argv[1]}/icon_{size}x{size}.png")
    icon(size * 2).save(f"{sys.argv[1]}/icon_{size}x{size}@2x.png")
PY
iconutil -c icns "$ICONSET" -o packaging/Taswira.icns

rm -rf build dist
"$PY" -m PyInstaller --noconfirm --distpath dist --workpath build packaging/taswira.spec

# Ad-hoc signature over the finished bundle
codesign --force --deep --sign - dist/Taswira.app

STAGE=$(mktemp -d)
cp -R dist/Taswira.app "$STAGE/"
ln -s /Applications "$STAGE/Applications"
rm -f dist/Taswira.dmg
hdiutil create -volname "Taswira" -srcfolder "$STAGE" -ov -format UDZO -imagekey zlib-level=9 dist/Taswira.dmg
rm -rf "$STAGE"
du -sh dist/Taswira.app dist/Taswira.dmg

#!/bin/sh
set -eu
# Offline build: no package installation, downloads, uploads, or CI.
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
cd "$ROOT"
python3 -c 'import tkinter; print("Tk:", tkinter.TkVersion)'
VERSION="$(python3 -m PyInstaller --version)"
[ "$VERSION" = "6.22.3" ] || { echo "Expected PyInstaller 6.22.3; found $VERSION. See packaging/BUILDING.md." >&2; exit 1; }
rm -rf build dist
python3 -m PyInstaller --noconfirm --clean --onedir --windowed --name ATMOSPHERE-X app/atmosphere_x.py
echo "Build complete: dist/ATMOSPHERE-X.app"
echo "This is an unsigned app bundle, not a signed/notarized installer."

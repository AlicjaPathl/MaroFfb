#!/usr/bin/env bash
# packaging/build_appimage.sh — Buduje AppImage z binarki PyInstaller
set -euo pipefail

VERSION="${1:-1.1.0}"
VERSION="${VERSION#v}"
BIN_PATH="${2:-dist/MaroFFB_Studio_Linux}"
OUT_DIR="dist/packages"

mkdir -p "$OUT_DIR"

if [ ! -f "$BIN_PATH" ]; then
    echo "ERROR: Binary not found at $BIN_PATH"
    exit 1
fi

echo "=== Building AppImage for version $VERSION ==="

# -- Przygotowanie AppDir --
APPDIR="build/MaroFFB_Studio.AppDir"
rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/bin"
mkdir -p "$APPDIR/usr/share/applications"
mkdir -p "$APPDIR/usr/share/metainfo"

# Binarka
cp "$BIN_PATH" "$APPDIR/usr/bin/maroffb-studio"
chmod 755 "$APPDIR/usr/bin/maroffb-studio"

# Desktop entry
cp packaging/maroffb-studio.desktop "$APPDIR/maroffb-studio.desktop"
cp packaging/maroffb-studio.desktop "$APPDIR/usr/share/applications/maroffb-studio.desktop"

# Metainfo (AppStream)
if [ -f packaging/com.github.alicjapathl.maroffb.metainfo.xml ]; then
    cp packaging/com.github.alicjapathl.maroffb.metainfo.xml "$APPDIR/usr/share/metainfo/"
fi

# Placeholder icon (1x1 PNG) — AppImage wymaga ikony
if ! command -v convert &>/dev/null; then
    # Minimalna 1x1 ikona PNG (48 bajtów hex)
    printf '\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82' > "$APPDIR/maroffb-studio.png"
else
    convert -size 256x256 xc:'#2d5016' "$APPDIR/maroffb-studio.png"
fi

# AppRun launcher
cat > "$APPDIR/AppRun" <<'APPRUN'
#!/bin/bash
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/bin/maroffb-studio" "$@"
APPRUN
chmod 755 "$APPDIR/AppRun"

# -- Pobranie appimagetool (jeśli brak) --
TOOL="build/appimagetool"
if [ ! -x "$TOOL" ]; then
    echo "Downloading appimagetool..."
    curl -sSL "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage" -o "$TOOL"
    chmod +x "$TOOL"
fi

# -- Budowa AppImage --
ARCH=x86_64 "$TOOL" --no-appstream "$APPDIR" "$OUT_DIR/MaroFFB_Studio-${VERSION}-x86_64.AppImage"
chmod +x "$OUT_DIR/MaroFFB_Studio-${VERSION}-x86_64.AppImage"
echo "Built AppImage: $OUT_DIR/MaroFFB_Studio-${VERSION}-x86_64.AppImage"


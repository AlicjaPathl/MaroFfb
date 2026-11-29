#!/usr/bin/env bash
set -euo pipefail

VERSION="${1:-2.0.0}"
VERSION="${VERSION#v}"
BIN_PATH="${2:-dist/MaroFFB_Studio_Linux}"
OUT_DIR="dist/packages"

mkdir -p "$OUT_DIR"

if [ ! -f "$BIN_PATH" ]; then
    echo "ERROR: Linux binary not found at $BIN_PATH"
    exit 1
fi

APPDIR="build/MaroFFB_Studio.AppDir"
rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/bin" "$APPDIR/usr/share/icons/hicolor/scalable/apps" "$APPDIR/usr/share/applications"

cp "$BIN_PATH" "$APPDIR/usr/bin/maroffb-studio"
chmod 755 "$APPDIR/usr/bin/maroffb-studio"

cp packaging/maroffb-studio.svg "$APPDIR/maroffb-studio.svg"
cp packaging/maroffb-studio.svg "$APPDIR/usr/share/icons/hicolor/scalable/apps/maroffb-studio.svg"
ln -sf maroffb-studio.svg "$APPDIR/.DirIcon"

cat > "$APPDIR/maroffb-studio.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=MaroFFB Studio
Comment=Force Feedback, Shifter & Radio Bridge for FS22 & FS25
Exec=maroffb-studio
Icon=maroffb-studio
Terminal=false
Categories=Game;Utility;
X-AppImage-Version=${VERSION}
EOF
cp "$APPDIR/maroffb-studio.desktop" "$APPDIR/usr/share/applications/maroffb-studio.desktop"

cat > "$APPDIR/AppRun" <<'EOF'
#!/usr/bin/env bash
HERE="$(dirname "$(readlink -f "${0}")")"
export PATH="${HERE}/usr/bin:${PATH}"
exec "${HERE}/usr/bin/maroffb-studio" "$@"
EOF
chmod 755 "$APPDIR/AppRun"

APPIMAGETOOL="build/appimagetool-x86_64.AppImage"
if [ ! -f "$APPIMAGETOOL" ]; then
    curl -fsSL -o "$APPIMAGETOOL" \
        "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage"
    chmod +x "$APPIMAGETOOL"
fi

ARCH=x86_64 "$APPIMAGETOOL" --appimage-extract-and-run "$APPDIR" "$OUT_DIR/MaroFFB_Studio-x86_64.AppImage"
chmod +x "$OUT_DIR/MaroFFB_Studio-x86_64.AppImage"
echo "Built AppImage: $OUT_DIR/MaroFFB_Studio-x86_64.AppImage"

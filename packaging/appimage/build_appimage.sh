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
mkdir -p "$APPDIR/usr/bin" \
         "$APPDIR/usr/share/icons/hicolor/256x256/apps" \
         "$APPDIR/usr/share/icons/hicolor/scalable/apps" \
         "$APPDIR/usr/share/applications" \
         "$APPDIR/usr/share/metainfo"

cp "$BIN_PATH" "$APPDIR/usr/bin/maroffb-studio"
chmod 755 "$APPDIR/usr/bin/maroffb-studio"

cp packaging/maroffb-studio.svg "$APPDIR/usr/share/icons/hicolor/scalable/apps/maroffb-studio.svg"

if command -v rsvg-convert >/dev/null 2>&1; then
    rsvg-convert -w 256 -h 256 packaging/maroffb-studio.svg -o "$APPDIR/maroffb-studio.png"
    cp "$APPDIR/maroffb-studio.png" "$APPDIR/usr/share/icons/hicolor/256x256/apps/maroffb-studio.png"
    ln -sf maroffb-studio.png "$APPDIR/.DirIcon"
else
    cp packaging/maroffb-studio.svg "$APPDIR/maroffb-studio.svg"
    ln -sf maroffb-studio.svg "$APPDIR/.DirIcon"
fi

cat > "$APPDIR/maroffb-studio.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=MaroFFB Studio
Comment=Force Feedback, Shifter & Radio Bridge for FS22 & FS25
Exec=maroffb-studio
Icon=maroffb-studio
Terminal=false
Categories=Game;Simulation;
X-AppImage-Version=${VERSION}
EOF
cp "$APPDIR/maroffb-studio.desktop" "$APPDIR/usr/share/applications/maroffb-studio.desktop"

if [ -f packaging/flatpak/io.github.alicyapathl.MaroFFB.metainfo.xml ]; then
    cp packaging/flatpak/io.github.alicyapathl.MaroFFB.metainfo.xml \
       "$APPDIR/usr/share/metainfo/maroffb-studio.appdata.xml"
fi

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

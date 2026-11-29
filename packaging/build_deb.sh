#!/usr/bin/env bash
set -euo pipefail

VERSION="${1:-2.0.0}"
VERSION="${VERSION#v}"
BIN_PATH="${2:-dist/MaroFFB_Studio_Linux}"
OUT_DIR="dist/packages"

mkdir -p "$OUT_DIR"

DEB_ROOT="build/pkg_deb"
rm -rf "$DEB_ROOT"
mkdir -p "$DEB_ROOT/DEBIAN"
mkdir -p "$DEB_ROOT/usr/bin"
mkdir -p "$DEB_ROOT/usr/share/applications"
mkdir -p "$DEB_ROOT/usr/share/icons/hicolor/scalable/apps"

cp "$BIN_PATH" "$DEB_ROOT/usr/bin/maroffb-studio"
chmod 755 "$DEB_ROOT/usr/bin/maroffb-studio"
cp packaging/maroffb-studio.desktop "$DEB_ROOT/usr/share/applications/maroffb-studio.desktop"
cp packaging/maroffb-studio.svg "$DEB_ROOT/usr/share/icons/hicolor/scalable/apps/maroffb-studio.svg"

INSTALLED_KB=$(du -sk "$DEB_ROOT/usr" | awk '{print $1}')

cat > "$DEB_ROOT/DEBIAN/control" <<EOF
Package: maroffb-studio
Version: ${VERSION}
Section: games
Priority: optional
Architecture: amd64
Installed-Size: ${INSTALLED_KB}
Depends: libc6, libegl1, libgl1, libxkbcommon0, libdbus-1-3
Maintainer: AlicjaPathl <https://github.com/AlicjaPathl/MaroFfb>
Homepage: https://github.com/AlicjaPathl/MaroFfb
Description: MaroFFB Studio - Force Feedback, Shifter & Radio for FS22 & FS25
 Unified Force Feedback physics engine, H-shifter bridge, and synced YT Music
 radio for Farming Simulator 22 and Farming Simulator 25.
EOF

DEB_FILE="$OUT_DIR/maroffb-studio_${VERSION}_amd64.deb"
dpkg-deb --build "$DEB_ROOT" "$DEB_FILE"
echo "Built DEB: $DEB_FILE"


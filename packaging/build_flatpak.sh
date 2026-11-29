#!/usr/bin/env bash
# packaging/build_flatpak.sh — Buduje Flatpak bundle (.flatpak)
set -euo pipefail

VERSION="${1:-1.1.0}"
VERSION="${VERSION#v}"
BIN_PATH="${2:-dist/MaroFFB_Studio_Linux}"
OUT_DIR="dist/packages"
APP_ID="com.github.alicjapathl.maroffb"

mkdir -p "$OUT_DIR"

if [ ! -f "$BIN_PATH" ]; then
    echo "ERROR: Binary not found at $BIN_PATH"
    exit 1
fi

echo "=== Building Flatpak bundle for version $VERSION ==="

# -- Zainstaluj runtime jeśli brak --
flatpak install --user --noninteractive flathub org.freedesktop.Platform//23.08 org.freedesktop.Sdk//23.08 || true

# -- Budowa Flatpak --
flatpak-builder --force-clean --user --install-deps-from=flathub \
    --repo=build/flatpak-repo \
    build/flatpak-build \
    packaging/com.github.alicjapathl.maroffb.yml

# -- Export do bundle --
flatpak build-bundle build/flatpak-repo \
    "$OUT_DIR/MaroFFB_Studio-${VERSION}.flatpak" \
    "$APP_ID"

echo "Built Flatpak: $OUT_DIR/MaroFFB_Studio-${VERSION}.flatpak"


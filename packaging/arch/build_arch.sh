#!/usr/bin/env bash
set -euo pipefail

VERSION="${1:-2.0.0}"
VERSION="${VERSION#v}"
BIN_PATH="${2:-dist/MaroFFB_Studio_Linux}"
OUT_DIR="dist/packages"

mkdir -p "$OUT_DIR"
WORK_DIR="$(pwd)/build/arch_makepkg"
rm -rf "$WORK_DIR"
mkdir -p "$WORK_DIR"

cp "$BIN_PATH" "$WORK_DIR/MaroFFB_Studio_Linux"
cp packaging/maroffb-studio.desktop "$WORK_DIR/maroffb-studio.desktop"
cp packaging/maroffb-studio.svg "$WORK_DIR/maroffb-studio.svg"
sed "s/\${PKGVER:-2.0.0}/${VERSION}/g" packaging/arch/PKGBUILD > "$WORK_DIR/PKGBUILD"

# Uruchom makepkg jako zwykły użytkownik builder w kontenerze Arch Linux + walidacja namcap
useradd -m -s /bin/bash builder || true
chown -R builder:builder "$WORK_DIR"

su - builder -c "cd '$WORK_DIR' && makepkg -f --noconfirm"

PKG_FILE=$(find "$WORK_DIR" -maxdepth 1 -name "maroffb-studio-${VERSION}-1-x86_64.pkg.tar.zst" | head -n 1)
if [ -z "$PKG_FILE" ]; then
    echo "ERROR: makepkg did not produce expected package!"
    exit 1
fi

namcap "$PKG_FILE" || true
pacman -U --noconfirm "$PKG_FILE"
/usr/bin/maroffb-studio --version
pacman -R --noconfirm maroffb-studio

cp "$PKG_FILE" "$OUT_DIR/"
echo "Built and verified Arch package: $OUT_DIR/$(basename "$PKG_FILE")"


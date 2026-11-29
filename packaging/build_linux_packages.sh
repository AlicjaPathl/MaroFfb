#!/usr/bin/env bash
set -euo pipefail

VERSION="${1:-1.0.0}"
VERSION="${VERSION#v}"
BIN_PATH="${2:-dist/MaroFFB_Studio_Linux}"
OUT_DIR="dist/packages"

mkdir -p "$OUT_DIR"

if [ ! -f "$BIN_PATH" ]; then
    echo "ERROR: Binary not found at $BIN_PATH"
    exit 1
fi

echo "=== Building Linux packages for version $VERSION ==="

# ------------------------------------------------------------------------------
# 1. Debian / Ubuntu (.deb)
# ------------------------------------------------------------------------------
DEB_ROOT="build/pkg_deb"
rm -rf "$DEB_ROOT"
mkdir -p "$DEB_ROOT/DEBIAN"
mkdir -p "$DEB_ROOT/usr/bin"
mkdir -p "$DEB_ROOT/usr/share/applications"

cp "$BIN_PATH" "$DEB_ROOT/usr/bin/maroffb-studio"
chmod 755 "$DEB_ROOT/usr/bin/maroffb-studio"
cp packaging/maroffb-studio.desktop "$DEB_ROOT/usr/share/applications/maroffb-studio.desktop"

cat > "$DEB_ROOT/DEBIAN/control" <<EOF
Package: maroffb-studio
Version: ${VERSION}
Section: games
Priority: optional
Architecture: amd64
Maintainer: AlicjaPathl <https://github.com/AlicjaPathl/MaroFfb>
Description: MaroFFB Studio - Force Feedback, Shifter & Radio for FS22 & FS25
 Unified Force Feedback physics engine, H-shifter bridge, and synced YT Music
 radio for Farming Simulator 22 and Farming Simulator 25.
EOF

dpkg-deb --build "$DEB_ROOT" "$OUT_DIR/maroffb-studio_${VERSION}_amd64.deb"
echo "Built DEB: $OUT_DIR/maroffb-studio_${VERSION}_amd64.deb"

# ------------------------------------------------------------------------------
# 2. Fedora / RHEL (.rpm)
# ------------------------------------------------------------------------------
RPM_TOP="$(pwd)/build/pkg_rpm"
rm -rf "$RPM_TOP"
mkdir -p "$RPM_TOP"/{BUILD,RPMS,SOURCES,SPECS,SRPMS}

cp "$BIN_PATH" "$RPM_TOP/SOURCES/maroffb-studio"
cp packaging/maroffb-studio.desktop "$RPM_TOP/SOURCES/maroffb-studio.desktop"

cat > "$RPM_TOP/SPECS/maroffb-studio.spec" <<EOF
Name:           maroffb-studio
Version:        ${VERSION}
Release:        1%{?dist}
Summary:        Force Feedback, Shifter & Radio Bridge for Farming Simulator 22 & 25
License:        MIT
URL:            https://github.com/AlicjaPathl/MaroFfb
BuildArch:      x86_64

%define _build_id_links none

%description
MaroFFB Studio provides unified Force Feedback physics, H-shifter support,
and synchronized radio for Farming Simulator 22 and Farming Simulator 25.

%install
mkdir -p %{buildroot}/usr/bin
mkdir -p %{buildroot}/usr/share/applications
install -m 755 %{_sourcedir}/maroffb-studio %{buildroot}/usr/bin/maroffb-studio
install -m 644 %{_sourcedir}/maroffb-studio.desktop %{buildroot}/usr/share/applications/maroffb-studio.desktop

%files
/usr/bin/maroffb-studio
/usr/share/applications/maroffb-studio.desktop
EOF

rpmbuild --define "_topdir $RPM_TOP" --define "_arch x86_64" -bb "$RPM_TOP/SPECS/maroffb-studio.spec"
find "$RPM_TOP/RPMS" -name "*.rpm" -exec cp {} "$OUT_DIR/maroffb-studio-${VERSION}-1.x86_64.rpm" \;
echo "Built RPM: $OUT_DIR/maroffb-studio-${VERSION}-1.x86_64.rpm"

# ------------------------------------------------------------------------------
# 3. Arch Linux / Pacman (.pkg.tar.zst)
# ------------------------------------------------------------------------------
ARCH_ROOT="build/pkg_arch"
rm -rf "$ARCH_ROOT"
mkdir -p "$ARCH_ROOT/usr/bin"
mkdir -p "$ARCH_ROOT/usr/share/applications"

cp "$BIN_PATH" "$ARCH_ROOT/usr/bin/maroffb-studio"
chmod 755 "$ARCH_ROOT/usr/bin/maroffb-studio"
cp packaging/maroffb-studio.desktop "$ARCH_ROOT/usr/share/applications/maroffb-studio.desktop"

INSTALLED_SIZE=$(du -sb "$ARCH_ROOT/usr" | awk '{print $1}')
BUILD_DATE=$(date +%s)

cat > "$ARCH_ROOT/.PKGINFO" <<EOF
pkgname = maroffb-studio
pkgbase = maroffb-studio
pkgver = ${VERSION}-1
pkgdesc = Force Feedback, Shifter & Radio Bridge for Farming Simulator 22 & 25
url = https://github.com/AlicjaPathl/MaroFfb
builddate = ${BUILD_DATE}
packager = MaroFFB CI <https://github.com/AlicjaPathl/MaroFfb>
size = ${INSTALLED_SIZE}
arch = x86_64
license = MIT
EOF

(
  cd "$ARCH_ROOT"
  tar --sort=name --owner=0 --group=0 --numeric-owner -cf - .PKGINFO usr | zstd -19 -o "../../$OUT_DIR/maroffb-studio-${VERSION}-1-x86_64.pkg.tar.zst"
)
echo "Built Pacman PKG: $OUT_DIR/maroffb-studio-${VERSION}-1-x86_64.pkg.tar.zst"


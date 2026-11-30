#!/usr/bin/env bash
set -euo pipefail

VERSION="${1:-2.0.0}"
VERSION="${VERSION#v}"
BIN_PATH="${2:-dist/MaroFFB_Studio_Linux}"
OUT_DIR="dist/packages"

mkdir -p "$OUT_DIR"

RPM_TOP="$(pwd)/build/pkg_rpm"
rm -rf "$RPM_TOP"
mkdir -p "$RPM_TOP"/{BUILD,RPMS,SOURCES,SPECS,SRPMS}

cp "$BIN_PATH" "$RPM_TOP/SOURCES/maroffb-studio"
cp packaging/maroffb-studio.desktop "$RPM_TOP/SOURCES/maroffb-studio.desktop"
cp packaging/maroffb-studio.svg "$RPM_TOP/SOURCES/maroffb-studio.svg"

cat > "$RPM_TOP/SPECS/maroffb-studio.spec" <<EOF
Name:           maroffb-studio
Version:        ${VERSION}
Release:        1%{?dist}
Summary:        Force Feedback, Shifter & Radio Bridge for Farming Simulator 22 & 25
License:        MIT
URL:            https://github.com/AlicjaPathl/MaroFfb
BuildArch:      x86_64
Requires:       mesa-libEGL, mesa-libGL, libxkbcommon, dbus-libs

%define _build_id_links none

%description
MaroFFB Studio provides unified Force Feedback physics, H-shifter support,
and synchronized radio for Farming Simulator 22 and Farming Simulator 25.

%install
mkdir -p %{buildroot}/usr/bin
mkdir -p %{buildroot}/usr/share/applications
mkdir -p %{buildroot}/usr/share/icons/hicolor/scalable/apps
install -m 755 %{_sourcedir}/maroffb-studio %{buildroot}/usr/bin/maroffb-studio
install -m 644 %{_sourcedir}/maroffb-studio.desktop %{buildroot}/usr/share/applications/maroffb-studio.desktop
install -m 644 %{_sourcedir}/maroffb-studio.svg %{buildroot}/usr/share/icons/hicolor/scalable/apps/maroffb-studio.svg

%files
/usr/bin/maroffb-studio
/usr/share/applications/maroffb-studio.desktop
/usr/share/icons/hicolor/scalable/apps/maroffb-studio.svg
EOF

rpmbuild --define "_topdir $RPM_TOP" --define "_arch x86_64" -bb "$RPM_TOP/SPECS/maroffb-studio.spec"
RPM_FILE="$OUT_DIR/maroffb-studio-${VERSION}-1.x86_64.rpm"
find "$RPM_TOP/RPMS" -name "*.rpm" -exec cp {} "$RPM_FILE" \;
echo "Built RPM: $RPM_FILE"


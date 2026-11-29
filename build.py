#!/usr/bin/env python3
"""
Cross-platform build and syntax verification script for MaroFfb (FS22 & FS25).
Works on both Windows and Linux without requiring GNU Make or `find`.
"""

import argparse
import os
import py_compile
import shutil
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
BUILD_DIR = ROOT_DIR / "build"
COMMON_DIR = ROOT_DIR / "maroFfbCommon"

PORTS = {
    "fs22": {
        "port_dir": ROOT_DIR / "portFs" / "fs22",
        "output": BUILD_DIR / "maroffb_fs22" / "FS22_maroFfb.zip",
    },
    "fs25": {
        "port_dir": ROOT_DIR / "portFs" / "fs25",
        "output": BUILD_DIR / "maroffb_fs25" / "FS25_maroFfb.zip",
    },
}


def build_mod(target: str) -> Path:
    """Build mod ZIP package by merging maroFfbCommon and portFs/<target>."""
    if target not in PORTS:
        raise ValueError(f"Unknown target: {target}")

    cfg = PORTS[target]
    port_dir: Path = cfg["port_dir"]
    output_zip: Path = cfg["output"]

    files_map: dict[str, Path] = {}
    for base_dir in (COMMON_DIR, port_dir):
        if not base_dir.is_dir():
            raise FileNotFoundError(f"Missing source directory: {base_dir}")
        for root, _, filenames in os.walk(base_dir):
            for fname in filenames:
                if base_dir == port_dir and fname == "port.mk":
                    continue
                src_path = Path(root) / fname
                rel_path = src_path.relative_to(base_dir).as_posix()
                files_map[rel_path] = src_path

    output_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel_path, src_path in sorted(files_map.items()):
            zf.write(src_path, rel_path)

    print(f"Archive created: {output_zip}")
    return output_zip


def validate_mod(target: str) -> bool:
    """Validate built FS22/FS25 mod archive structure, manifests, Lua & XML files."""
    if target not in PORTS:
        raise ValueError(f"Unknown target: {target}")

    output_zip: Path = PORTS[target]["output"]
    if not output_zip.is_file():
        print(f"[VALIDATE ERROR] Missing archive: {output_zip}")
        return False

    required_files = {
        "modDesc.xml",
        "icon_maroffb.dds",
        "scripts/maroFfb.lua",
        "scripts/maroFfbPort.lua",
        "scripts/maroFfbRegister.lua",
        "scripts/maroFfbSettings.lua",
        "scripts/MaroMusicSyncEvent.lua",
        "scripts/MaroAdEvent.lua",
        "l10n/l10n_pl.xml",
        "l10n/l10n_en.xml",
    }
    forbidden_patterns = (".pyc", "__pycache__", ".git", ".ds_store", "port.mk")

    with zipfile.ZipFile(output_zip, "r") as zf:
        bad_zip = zf.testzip()
        if bad_zip is not None:
            print(f"[VALIDATE ERROR] Corrupted entry in {output_zip.name}: {bad_zip}")
            return False

        names = zf.namelist()
        if len(names) != len(set(names)):
            print(f"[VALIDATE ERROR] Duplicate entries in {output_zip.name}")
            return False

        names_set = set(names)
        missing = sorted(required_files - names_set)
        if missing:
            print(f"[VALIDATE ERROR] {output_zip.name} missing required files: {missing}")
            return False

        for name in names:
            low = name.lower()
            if any(pat in low for pat in forbidden_patterns):
                print(f"[VALIDATE ERROR] Forbidden dev file in {output_zip.name}: {name}")
                return False
            if low.endswith(".xml"):
                try:
                    ET.fromstring(zf.read(name))
                except ET.ParseError as exc:
                    print(f"[VALIDATE ERROR] Invalid XML {name} in {output_zip.name}: {exc}")
                    return False

        mod_desc = ET.fromstring(zf.read("modDesc.xml"))
        expected_desc = "63" if target == "fs22" else "92"
        if mod_desc.attrib.get("descVersion") != expected_desc:
            print(f"[VALIDATE ERROR] {output_zip.name} descVersion={mod_desc.attrib.get('descVersion')}, expected {expected_desc}")
            return False

    print(f"[VALIDATE OK] {output_zip.name} ({len(names)} files verified)")
    return True


def check_syntax() -> bool:
    """Validate Python and XML syntax across the entire project."""
    ignored = {"__pycache__", "build", ".venv", ".git"}
    ok = True
    py_files = [
        p for p in ROOT_DIR.rglob("*.py")
        if not any(part in ignored for part in p.parts)
    ]
    for p in sorted(py_files):
        try:
            py_compile.compile(str(p), doraise=True)
        except py_compile.PyCompileError as exc:
            print(f"[PY ERROR] {p.relative_to(ROOT_DIR)}: {exc}")
            ok = False

    xml_files = [
        p for p in ROOT_DIR.rglob("*.xml")
        if not any(part in ignored for part in p.parts)
    ]
    for p in sorted(xml_files):
        try:
            ET.parse(p)
        except ET.ParseError as exc:
            print(f"[XML ERROR] {p.relative_to(ROOT_DIR)}: {exc}")
            ok = False

    if ok:
        print(f"All syntax checks passed! ({len(py_files)} Python, {len(xml_files)} XML)")
    return ok


def clean_build() -> None:
    if BUILD_DIR.exists():
        shutil.rmtree(BUILD_DIR)
        print(f"Removed: {BUILD_DIR}")


def install_mods(target_game: str | None = None) -> int:
    """Build and install mod ZIPs to all discovered FS22 / FS25 installations."""
    from connectEngine.discovery import GameDiscovery
    from connectEngine.installer import InstallStatus, ModInstaller

    targets = ["fs22", "fs25"] if target_game is None else [target_game]
    for tgt in targets:
        build_mod(tgt)

    entries = GameDiscovery().scan()
    if target_game is not None:
        want_id = target_game.upper()
        entries = [e for e in entries if e.game_id == want_id]

    if not entries:
        print("Nie znaleziono lokalnych instalacji FS22/FS25. Paczki ZIP czekają w katalogu build/.")
        return 0

    installer = ModInstaller(build_dir=str(BUILD_DIR))
    for entry in entries:
        res = installer.install(entry)
        prefix = "OK" if res.status in (InstallStatus.OK, InstallStatus.UPDATED, InstallStatus.ALREADY_UP) else "ERR"
        print(f"[{prefix}] {entry.game_id} ({entry.platform_label}): {res.message}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Build MaroFfb mods for FS22 & FS25")
    parser.add_argument(
        "action",
        nargs="?",
        default="all",
        choices=["all", "fs22", "fs25", "check", "validate", "clean", "install", "install-fs22", "install-fs25"],
        help="Build action to execute (default: all)",
    )
    args = parser.parse_args()

    if args.action == "clean":
        clean_build()
        return 0
    if args.action == "check":
        return 0 if check_syntax() else 1
    if args.action == "validate":
        build_mod("fs22")
        build_mod("fs25")
        return 0 if (validate_mod("fs22") and validate_mod("fs25")) else 1
    if args.action == "install":
        return install_mods(None)
    if args.action == "install-fs22":
        return install_mods("fs22")
    if args.action == "install-fs25":
        return install_mods("fs25")
    if args.action == "all":
        build_mod("fs22")
        build_mod("fs25")
        return 0

    build_mod(args.action)
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""
Cross-platform build and syntax verification script for MaroFfb (FS22 & FS25).
Works on both Windows and Linux without requiring GNU Make or `find`.
New modular structure:
- ffbEngine/ - Game-independent FFB physics engine
- ffbOs/ - OS-specific device managers (Windows/Linux) + wheel profiles
- ffbGame/ - Game-specific implementations (FS22, FS25, future ETS/ATS)
- connectEngine/ - Discovery, installer, protocol, auto-updater
- radioEngine/ - Radio/music functionality
"""

import argparse
import datetime
import hashlib
import json
import os
import platform
import py_compile
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
BUILD_DIR = ROOT_DIR / "build"
COMMON_DIR = ROOT_DIR / "gameMods" / "common"

# Clean modular structure ports
PORTS = {
    "fs22": {
        "port_dir": ROOT_DIR / "gameMods" / "fs22",
        "common_dir": ROOT_DIR / "gameMods" / "all",
        "mod_source": ROOT_DIR / "gameMods" / "fs22" / "mod_content",
        "output": BUILD_DIR / "maroffb_fs22" / "FS22_maroFfb.zip",
    },
    "fs25": {
        "port_dir": ROOT_DIR / "gameMods" / "fs25",
        "common_dir": ROOT_DIR / "gameMods" / "all",
        "mod_source": ROOT_DIR / "gameMods" / "fs25" / "mod_content",
        "output": BUILD_DIR / "maroffb_fs25" / "FS25_maroFfb.zip",
    },
}


def build_mod(target: str) -> Path:
    """Build mod ZIP package by merging common files and port-specific files."""
    if target not in PORTS:
        raise ValueError(f"Unknown target: {target}")

    cfg = PORTS[target]
    output_zip: Path = cfg["output"]

    files_map: dict[str, Path] = {}

    def should_skip(path: Path) -> bool:
        parts = path.parts
        return "__pycache__" in parts or any(p.startswith(".") for p in parts)

    # Add common FS files
    common_dir = cfg["common_dir"]
    if common_dir.is_dir():
        for root, _, filenames in os.walk(common_dir):
            root_path = Path(root)
            if should_skip(root_path):
                continue
            for fname in filenames:
                src_path = Path(root) / fname
                if should_skip(src_path):
                    continue
                rel_path = src_path.relative_to(common_dir).as_posix()
                files_map[rel_path] = src_path

    # Add port-specific files
    mod_source = cfg["mod_source"]
    if mod_source.is_dir():
        for root, _, filenames in os.walk(mod_source):
            root_path = Path(root)
            if should_skip(root_path):
                continue
            for fname in filenames:
                if fname == "port.mk":
                    continue
                src_path = Path(root) / fname
                if should_skip(src_path):
                    continue
                rel_path = src_path.relative_to(mod_source).as_posix()
                files_map[rel_path] = src_path

    # Add maroFfbCommon files
    if COMMON_DIR.is_dir():
        for root, _, filenames in os.walk(COMMON_DIR):
            root_path = Path(root)
            if should_skip(root_path):
                continue
            for fname in filenames:
                src_path = Path(root) / fname
                if should_skip(src_path):
                    continue
                rel_path = src_path.relative_to(COMMON_DIR).as_posix()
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
        "scripts/MaroChatEvent.lua",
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


def build_python_package() -> int:
    """Build the Python application package using PyInstaller."""
    from ffbOs.connect.version import APP_NAME, APP_VERSION

    out_dir = BUILD_DIR / "release"
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    sys_name = platform.system()
    sep = ";" if sys_name == "Windows" else ":"
    pyinstaller_ok = subprocess.run(
        [sys.executable, "-m", "PyInstaller", "--version"],
        capture_output=True,
        text=True,
    ).returncode == 0

    if not pyinstaller_ok:
        print("[INFO] PyInstaller not installed - skipping binary build")
        return 1

    # Build data files to include
    data_dirs = [
        ("build", "build"),
        ("gameMods", "gameMods"),
        ("gui", "gui"),
        ("ffbEngine", "ffbEngine"),
        ("ffbOs", "ffbOs"),
        ("radioEngine", "radioEngine"),
    ]

    add_data_args = []
    for src, dst in data_dirs:
        src_path = ROOT_DIR / src
        if src_path.exists():
            add_data_args.extend(["--add-data", f"{src_path}{sep}{dst}"])

    hidden_imports = [
        "--hidden-import", "ffbEngine.core",
        "--hidden-import", "ffbEngine.terrain",
        "--hidden-import", "ffbEngine.config",
        "--hidden-import", "ffbEngine.physics",
        "--hidden-import", "ffbEngine.effects",
        "--hidden-import", "ffbEngine.filters",
        "--hidden-import", "ffbOs.windows",
        "--hidden-import", "ffbOs.linux",
        "--hidden-import", "ffbOs.game.telemetry",
        "--hidden-import", "ffbOs.connect.auto_updater",
        "--hidden-import", "ffbOs.connect.discovery",
        "--hidden-import", "ffbOs.connect.installer",
        "--hidden-import", "ffbOs.connect.protocol",
        "--hidden-import", "ffbOs.connect.version",
        "--hidden-import", "radioEngine.engine",
        "--hidden-import", "radioEngine.broadcaster",
        "--hidden-import", "radioEngine.sync",
        "--hidden-import", "radioEngine.ad_guard",
        "--hidden-import", "radioEngine.audio_manager",
        "--hidden-import", "radioEngine.js_injector",
        "--hidden-import", "radioEngine.presets",
        "--hidden-import", "radioEngine.models",
        "--hidden-import", "gui.app",
    ]

    if sys_name == "Windows":
        cmd = [
            sys.executable, "-m", "PyInstaller",
            "--noconfirm", "--onefile", "--windowed",
            "--name", "MaroFFB_Studio_Windows",
            "--distpath", str(out_dir),
            "--workpath", str(BUILD_DIR / "pyinstaller_work"),
            "--specpath", str(BUILD_DIR),
            *add_data_args,
            *hidden_imports,
            "ffbGui.py",
        ]
    else:
        cmd = [
            sys.executable, "-m", "PyInstaller",
            "--noconfirm", "--onefile",
            "--name", "MaroFFB_Studio_Linux",
            "--distpath", str(out_dir),
            "--workpath", str(BUILD_DIR / "pyinstaller_work"),
            "--specpath", str(BUILD_DIR),
            *add_data_args,
            *hidden_imports,
            "ffbGui.py",
        ]

    res = subprocess.run(cmd, cwd=str(ROOT_DIR))
    if res.returncode != 0:
        print("[WARN] PyInstaller build failed.")
        return 1

    return 0


def build_release() -> int:
    """Build all release artifacts."""
    from ffbOs.connect.version import APP_NAME, APP_VERSION

    out_dir = BUILD_DIR / "release"
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Build & validate FS22 / FS25 mods
    for tgt in ("fs22", "fs25"):
        zip_path = build_mod(tgt)
        if not validate_mod(tgt):
            return 1
        shutil.copy2(zip_path, out_dir / zip_path.name)

    # 2. Build desktop binary via PyInstaller
    if build_python_package() != 0:
        print("[WARN] Binary build failed, continuing with mods only")

    # Copy built binary to release
    sys_name = platform.system()
    if sys_name == "Windows":
        exe_src = BUILD_DIR / "pyinstaller_work" / "MaroFFB_Studio_Windows.exe"
        if not exe_src.exists():
            exe_src = BUILD_DIR / "MaroFFB_Studio_Windows.exe"
        if exe_src.exists():
            shutil.copy2(exe_src, out_dir / "MaroFFB_Studio_Windows.exe")
    else:
        exe_src = BUILD_DIR / "pyinstaller_work" / "MaroFFB_Studio_Linux"
        if not exe_src.exists():
            exe_src = BUILD_DIR / "MaroFFB_Studio_Linux"
        if exe_src.exists():
            shutil.copy2(exe_src, out_dir / "MaroFFB_Studio_Linux")

    # 3. Copy RELEASE_NOTES.md & generate SBOM
    notes = ROOT_DIR / "RELEASE_NOTES.md"
    if notes.is_file():
        shutil.copy2(notes, out_dir / "RELEASE_NOTES.md")

    bom = {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "version": 1,
        "metadata": {
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "component": {"type": "application", "name": APP_NAME, "version": APP_VERSION},
        },
        "components": [
            {"type": "library", "name": "PySide6", "version": ">=6.5.0"},
            {"type": "library", "name": "PySide6-Addons", "version": ">=6.5.0"},
            {"type": "library", "name": "evdev", "version": ">=1.6.0"},
        ],
    }
    (out_dir / "sbom.cdx.json").write_text(json.dumps(bom, indent=2), encoding="utf-8")

    # 4. Generate SHA256SUMS.txt (excluding itself)
    sums_lines = []
    for item in sorted(out_dir.iterdir()):
        if item.is_file() and item.name != "SHA256SUMS.txt":
            h = hashlib.sha256()
            with open(item, "rb") as f:
                for chunk in iter(lambda: f.read(65536), b""):
                    h.update(chunk)
            sums_lines.append(f"{h.hexdigest()}  {item.name}")
    (out_dir / "SHA256SUMS.txt").write_text("\n".join(sums_lines) + "\n", encoding="utf-8")

    print(f"\n[RELEASE READY] Output directory: {out_dir}")
    for item in sorted(out_dir.iterdir()):
        if item.is_file():
            print(f"  - {item.name} ({item.stat().st_size} bytes)")
    return 0


def check_syntax() -> bool:
    """Validate Python and XML syntax across the entire project."""
    ignored = {"__pycache__", "build", ".venv", ".git", "pyinstaller_work"}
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
    from ffbOs.connect.discovery import GameDiscovery
    from ffbOs.connect.installer import InstallStatus, ModInstaller

    targets = ["fs22", "fs25"] if target_game is None else [target_game]
    for tgt in targets:
        build_mod(tgt)

    entries = GameDiscovery().scan()
    if target_game is not None:
        want_id = target_game.upper()
        entries = [e for e in entries if e.game_id == want_id]

    if not entries:
        print("No local FS22/FS25 installations found. ZIP packages waiting in build/.")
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
        choices=["all", "fs22", "fs25", "check", "validate", "release", "clean", "install", "install-fs22", "install-fs25", "build-app"],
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
    if args.action == "release":
        return build_release()
    if args.action == "build-app":
        return build_python_package()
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
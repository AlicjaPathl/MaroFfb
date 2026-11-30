"""
Auto-updater system for MaroFFB Studio.
Downloads binary on first run, installs to permanent location,
then auto-updates from GitHub Releases.
"""

import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple
from threading import Thread


@dataclass
class UpdateInfo:
    available: bool
    current_version: str
    latest_version: str
    tag_name: str
    release_notes: str = ""
    html_url: str = ""
    asset_name: str = ""
    asset_url: str = ""
    asset_size: int = 0
    sha256sums_url: str = ""
    expected_sha256: str = ""
    error: str = ""


def parse_version(ver: str) -> Tuple[int, ...]:
    """Convert version string to tuple of ints for comparison."""
    cleaned = (ver or "").strip().lstrip("vV")
    parts: List[int] = []
    for token in cleaned.split("."):
        digits = ""
        for ch in token:
            if ch.isdigit():
                digits += ch
            else:
                break
        parts.append(int(digits) if digits else 0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)


def compute_sha256(file_path: str) -> str:
    """Compute SHA256 checksum of file."""
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def parse_sha256sums(content: str) -> Dict[str, str]:
    """Parse SHA256SUMS.txt content."""
    result: Dict[str, str] = {}
    for line in (content or "").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        if len(parts) == 2:
            digest = parts[0].strip().lower()
            fname = os.path.basename(parts[1].strip().lstrip("*"))
            if len(digest) == 64:
                result[fname] = digest
    return result


def detect_platform_asset() -> str:
    """Detect preferred asset type for current platform."""
    system = platform.system()
    if system == "Windows":
        return "win_exe"
    elif system == "Linux":
        # Check if running as AppImage
        if os.environ.get("APPIMAGE"):
            return "appimage"
        # Check distro
        try:
            with open("/etc/os-release") as f:
                content = f.read().lower()
                if "arch" in content or "cachyos" in content or "manjaro" in content:
                    return "arch"
                elif "debian" in content or "ubuntu" in content or "mint" in content:
                    return "deb"
                elif "fedora" in content or "rhel" in content or "centos" in content:
                    return "rpm"
        except Exception:
            pass
        return "linux_bin"
    return "linux_bin"


def select_best_asset(assets: List[Dict], pref: Optional[str] = None) -> Tuple[str, str, int]:
    """Select best asset from GitHub release for current platform."""
    if not assets:
        return "", "", 0

    pref = pref or detect_platform_asset()

    patterns_by_pref = {
        "win_setup": ["setup.exe", "_setup.exe", "windows.exe", ".exe"],
        "win_exe": ["windows.exe", "setup.exe", ".exe"],
        "appimage": [".appimage", "maroffb_studio_linux", "linux"],
        "deb": [".deb", ".appimage", "linux"],
        "rpm": [".rpm", ".appimage", "linux"],
        "arch": [".pkg.tar.zst", ".pkg.tar.xz", ".appimage", "linux"],
        "linux_bin": ["maroffb_studio_linux", ".appimage", "linux"],
    }
    patterns = patterns_by_pref.get(pref, [".exe", "linux"])

    for pat in patterns:
        for asset in assets:
            name = str(asset.get("name", ""))
            url = str(asset.get("browser_download_url", ""))
            size = int(asset.get("size", 0) or 0)
            if pat in name.lower() and url and not name.lower().endswith(".sha256"):
                return name, url, size

    return "", "", 0


def get_install_dir() -> Path:
    """Get installation directory."""
    if platform.system() == "Windows":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        return Path(base) / "MaroFFB_Studio"
    else:
        return Path.home() / ".local" / "bin"


def get_installed_exe_path() -> Path:
    """Get path to installed executable."""
    install_dir = get_install_dir()
    if platform.system() == "Windows":
        return install_dir / "MaroFFB_Studio.exe"
    return install_dir / "maroffb-studio"


def is_installed() -> bool:
    """Check if app is installed in permanent location."""
    return get_installed_exe_path().is_file()


def is_running_from_install_dir() -> bool:
    """Check if currently running from installed location."""
    if not getattr(sys, "frozen", False):
        return False
    current = Path(sys.executable).resolve()
    target = get_installed_exe_path().resolve()
    return current == target


def create_shortcuts() -> bool:
    """Create desktop shortcuts."""
    if platform.system() == "Windows":
        try:
            import win32com.client
        except ImportError:
            return False
        try:
            shell = win32com.client.Dispatch("WScript.Shell")
            desktop = shell.SpecialFolders("Desktop")
            shortcut = shell.CreateShortCut(str(Path(desktop) / "MaroFFB Studio.lnk"))
            shortcut.Targetpath = str(get_installed_exe_path())
            shortcut.WorkingDirectory = str(get_install_dir())
            shortcut.IconLocation = str(get_installed_exe_path())
            shortcut.save()
            return True
        except Exception:
            return False
    else:
        desktop_dir = Path.home() / ".local" / "share" / "applications"
        desktop_dir.mkdir(parents=True, exist_ok=True)
        desktop_file = desktop_dir / "maroffb-studio.desktop"
        try:
            exe_path = get_installed_exe_path()
            desktop_file.write_text(
                f"""[Desktop Entry]
Type=Application
Name=MaroFFB Studio
Comment=Force Feedback, Shifter & Radio Bridge for Farming Simulator 22 & 25
Exec={exe_path}
Icon={exe_path}
Terminal=false
Categories=Game;Simulation;
StartupWMClass=MaroFFB Studio
""", encoding="utf-8")
            desktop_file.chmod(0o755)
            return True
        except Exception:
            return False


def install_first_run(source_path: str) -> Tuple[bool, str]:
    """Install application on first run to permanent location."""
    target_dir = get_install_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    target_exe = get_installed_exe_path()

    try:
        shutil.copy2(source_path, target_exe)
        target_exe.chmod(0o755)
    except Exception as exc:
        return False, f"Failed to copy binary: {exc}"

    try:
        create_shortcuts()
    except Exception:
        pass

    return True, f"Installed to {target_exe}"


class GitHubUpdater:
    """Checks, verifies (SHA256), downloads and installs updates from GitHub Releases."""

    def __init__(
        self,
        current_version: str,
        repo_owner: str = "AlicjaPathl",
        repo_name: str = "MaroFfb",
        skipped_version: str = "",
        auto_update: bool = False,
    ):
        self.current_version = current_version
        self.repo_owner = repo_owner
        self.repo_name = repo_name
        self.api_url = f"https://api.github.com/repos/{repo_owner}/{repo_name}/releases/latest"
        self.skipped_version = skipped_version
        self.auto_update = auto_update

    def check_for_update(self, timeout: float = 8.0, ignore_skipped: bool = False) -> UpdateInfo:
        """Query GitHub API for latest release."""
        req = urllib.request.Request(
            self.api_url,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": f"MaroFFB-Studio/{self.current_version}",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return UpdateInfo(
                available=False,
                current_version=self.current_version,
                latest_version=self.current_version,
                tag_name="",
                error=f"HTTP {e.code}: {e.reason}",
            )
        except Exception as e:
            return UpdateInfo(
                available=False,
                current_version=self.current_version,
                latest_version=self.current_version,
                tag_name="",
                error=str(e),
            )

        tag_name = str(data.get("tag_name", "")).strip()
        latest_ver = tag_name.lstrip("vV") or self.current_version
        notes = str(data.get("body", "") or "")
        html_url = str(data.get("html_url", "") or "")
        assets = data.get("assets", []) or []

        asset_name, asset_url, asset_size = select_best_asset(assets)
        sha_url = ""
        for a in assets:
            if str(a.get("name", "")).upper() == "SHA256SUMS.TXT":
                sha_url = str(a.get("browser_download_url", ""))
                break

        expected_sha = ""
        if sha_url and asset_name:
            try:
                sha_req = urllib.request.Request(
                    sha_url,
                    headers={"User-Agent": f"MaroFFB-Studio/{self.current_version}"},
                )
                with urllib.request.urlopen(sha_req, timeout=timeout) as sresp:
                    sums_map = parse_sha256sums(sresp.read().decode("utf-8", errors="replace"))
                    expected_sha = sums_map.get(asset_name, "")
            except Exception:
                expected_sha = ""

        is_newer = parse_version(latest_ver) > parse_version(self.current_version)
        if not ignore_skipped and self.skipped_version and latest_ver == self.skipped_version:
            is_newer = False

        return UpdateInfo(
            available=is_newer,
            current_version=self.current_version,
            latest_version=latest_ver,
            tag_name=tag_name,
            release_notes=notes,
            html_url=html_url,
            asset_name=asset_name,
            asset_url=asset_url,
            asset_size=asset_size,
            sha256sums_url=sha_url,
            expected_sha256=expected_sha,
        )

    def download_asset(
        self,
        asset_url: str,
        asset_name: str,
        expected_sha256: str = "",
        progress_cb: Optional[Callable[[int, str], None]] = None,
        timeout: float = 30.0,
    ) -> str:
        """Download asset to temp dir and verify SHA256."""
        if not asset_url:
            raise ValueError("No asset URL provided.")

        update_dir = Path(tempfile.gettempdir()) / "MaroFFB_Update"
        update_dir.mkdir(parents=True, exist_ok=True)
        dest_path = update_dir / (asset_name or "maroffb_update.bin")

        req = urllib.request.Request(
            asset_url,
            headers={"User-Agent": f"MaroFFB-Studio/{self.current_version}"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            total = int(resp.headers.get("Content-Length", "0") or 0)
            downloaded = 0
            chunk_size = 65536
            with open(dest_path, "wb") as f:
                while True:
                    chunk = resp.read(chunk_size)
                    if not chunk:
                        break
                    f.write(chunk)
                    downloaded += len(chunk)
                    if progress_cb and total > 0:
                        pct = min(99, int((downloaded / total) * 100))
                        mb_done = downloaded / (1024 * 1024)
                        mb_tot = total / (1024 * 1024)
                        progress_cb(pct, f"Downloading: {mb_done:.1f} / {mb_tot:.1f} MB ({pct}%)")

        if expected_sha256:
            actual_sha = compute_sha256(str(dest_path))
            if actual_sha != expected_sha256.lower():
                try:
                    dest_path.unlink()
                except OSError:
                    pass
                raise ValueError(
                    f"SHA256 verification failed! Expected {expected_sha256[:16]}..., got {actual_sha[:16]}..."
                )

        if progress_cb:
            sha_note = " (SHA256 OK)" if expected_sha256 else ""
            progress_cb(100, f"Downloaded: {asset_name}{sha_note}")
        return str(dest_path)

    def apply_update(self, downloaded_path: str) -> Tuple[bool, str]:
        """Apply downloaded update."""
        if not os.path.isfile(downloaded_path):
            return False, f"Downloaded file not found: {downloaded_path}"

        lower = downloaded_path.lower()

        if platform.system() == "Windows":
            if "setup" in lower and lower.endswith(".exe"):
                subprocess.Popen(
                    [downloaded_path, "/SILENT", "/CLOSEAPPLICATIONS", "/RESTARTAPPLICATIONS"],
                    creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
                )
                return True, "Windows installer started."

            if lower.endswith(".exe"):
                current_exe = sys.executable if getattr(sys, "frozen", False) else ""
                if current_exe and os.path.isfile(current_exe):
                    bat_path = os.path.join(os.path.dirname(downloaded_path), "apply_update.bat")
                    pid = os.getpid()
                    bat_content = (
                        "@echo off\r\n"
                        f":wait\r\n"
                        f"tasklist /FI \"PID eq {pid}\" 2>NUL | find /I \"{pid}\" >NUL\r\n"
                        "if not errorlevel 1 (timeout /t 1 /nobreak >NUL & goto wait)\r\n"
                        f"copy /Y \"{downloaded_path}\" \"{current_exe}\"\r\n"
                        f"start \"\" \"{current_exe}\"\r\n"
                        "del \"%~f0\"\r\n"
                    )
                    with open(bat_path, "w", encoding="utf-8") as bf:
                        bf.write(bat_content)
                    subprocess.Popen(
                        ["cmd.exe", "/c", bat_path],
                        creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NO_WINDOW,
                    )
                    return True, "Update applied - application will restart."
                os.startfile(downloaded_path)
                return True, "Launched downloaded version."

        elif platform.system() == "Linux":
            os.chmod(downloaded_path, 0o755)

            # System packages - delegate to package manager
            installer_cmd = None
            if lower.endswith(".deb"):
                installer_cmd = ["pkexec", "apt", "install", "-y", downloaded_path]
            elif lower.endswith(".rpm"):
                if shutil.which("dnf"):
                    installer_cmd = ["pkexec", "dnf", "install", "-y", downloaded_path]
                else:
                    installer_cmd = ["pkexec", "rpm", "-Uvh", "--force", downloaded_path]
            elif lower.endswith(".pkg.tar.zst") or lower.endswith(".pkg.tar.xz"):
                installer_cmd = ["pkexec", "pacman", "-U", "--noconfirm", downloaded_path]

            if installer_cmd is not None:
                subprocess.Popen(installer_cmd, start_new_session=True)
                return True, f"Package handed to system manager: {os.path.basename(downloaded_path)}"

            # AppImage update
            appimage_path = os.environ.get("APPIMAGE", "")
            if lower.endswith(".appimage") and appimage_path and os.path.isfile(appimage_path):
                shutil.copy2(downloaded_path, appimage_path + ".new")
                os.replace(appimage_path + ".new", appimage_path)
                os.chmod(appimage_path, 0o755)
                subprocess.Popen([appimage_path], start_new_session=True)
                return True, "AppImage updated - restarting..."

            # Self-contained binary update
            if getattr(sys, "frozen", False) and os.path.isfile(sys.executable):
                target = sys.executable
                shutil.copy2(downloaded_path, target + ".new")
                os.replace(target + ".new", target)
                os.chmod(target, 0o755)
                subprocess.Popen([target], start_new_session=True)
                return True, "Binary updated - restarting..."

        return False, f"Downloaded to: {downloaded_path}"


class AutoUpdater:
    """
    High-level auto-updater that runs in background:
    1. On first run: installs to permanent location
    2. Periodically checks for updates
    3. Downloads and applies updates silently
    4. Restarts application when update ready
    """

    def __init__(
        self,
        current_version: str,
        repo_owner: str = "AlicjaPathl",
        repo_name: str = "MaroFfb",
        check_interval_hours: int = 4,
        on_update_available: Optional[Callable[[UpdateInfo], None]] = None,
        on_update_downloaded: Optional[Callable[[str], None]] = None,
        on_update_applied: Optional[Callable[[bool, str], None]] = None,
        on_error: Optional[Callable[[str], None]] = None,
    ):
        self.updater = GitHubUpdater(current_version, repo_owner, repo_name)
        self.check_interval_hours = check_interval_hours
        self.on_update_available = on_update_available
        self.on_update_downloaded = on_update_downloaded
        self.on_update_applied = on_update_applied
        self.on_error = on_error
        self._running = False
        self._thread: Optional[Thread] = None
        self._last_check = 0

    def start(self):
        """Start background update checking."""
        if self._running:
            return

        # First-run install if needed
        if getattr(sys, "frozen", False) and not is_installed() and not is_running_from_install_dir():
            self._do_first_run_install()

        self._running = True
        self._thread = Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self):
        """Stop background updates."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=5.0)
            self._thread = None

    def _do_first_run_install(self):
        """Install on first run."""
        source = sys.executable
        success, msg = install_first_run(source)
        if not success and self.on_error:
            self.on_error(f"First-run install failed: {msg}")

    def _run_loop(self):
        import time
        while self._running:
            try:
                self._check_and_update()
            except Exception as e:
                if self.on_error:
                    self.on_error(f"Update check failed: {e}")
            # Sleep for check interval
            for _ in range(self.check_interval_hours * 3600):
                if not self._running:
                    break
                time.sleep(1)

    def _check_and_update(self):
        """Check for updates and apply if available."""
        info = self.updater.check_for_update()
        if not info.available:
            return

        if self.on_update_available:
            self.on_update_available(info)

        # Auto-download if enabled
        if self.updater.auto_update and info.asset_url:
            try:
                downloaded = self.updater.download_asset(
                    info.asset_url,
                    info.asset_name,
                    info.expected_sha256,
                )
                if self.on_update_downloaded:
                    self.on_update_downloaded(downloaded)

                success, msg = self.updater.apply_update(downloaded)
                if self.on_update_applied:
                    self.on_update_applied(success, msg)
            except Exception as e:
                if self.on_error:
                    self.on_error(f"Update failed: {e}")

    def check_now(self) -> UpdateInfo:
        """Manual update check."""
        return self.updater.check_for_update()

    def download_and_apply(self, info: UpdateInfo, progress_cb: Optional[Callable[[int, str], None]] = None) -> Tuple[bool, str]:
        """Manually download and apply a specific update."""
        if not info.asset_url:
            return False, "No asset URL available"
        try:
            downloaded = self.updater.download_asset(
                info.asset_url,
                info.asset_name,
                info.expected_sha256,
                progress_cb,
            )
            return self.updater.apply_update(downloaded)
        except Exception as e:
            return False, str(e)


__all__ = [
    "UpdateInfo",
    "GitHubUpdater",
    "AutoUpdater",
    "install_first_run",
    "is_installed",
    "is_running_from_install_dir",
    "get_install_dir",
    "get_installed_exe_path",
    "create_shortcuts",
]
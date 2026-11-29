"""
connectEngine/updater.py — Bezpieczny system aktualizacji z GitHub Releases.

Obsługuje:
  - Sprawdzanie najnowszej wersji z https://github.com/AlicjaPathl/MaroFfb/releases/latest
  - Weryfikację sumy kontrolnej SHA256 na podstawie pliku SHA256SUMS.txt z Release
  - Dobór odpowiedniego formatu dla platformy:
      * Windows: MaroFFB_Studio_Setup.exe lub przenośny MaroFFB_Studio_Windows.exe
      * AppImage: MaroFFB_Studio-x86_64.AppImage (gdy uruchomiono jako AppImage)
      * Debian/Ubuntu: .deb
      * Fedora/RHEL: .rpm
      * Arch Linux / CachyOS (Pacman): .pkg.tar.zst
      * Inny Linux: MaroFFB_Studio_Linux
  - Możliwość pominięcia wybranej wersji
  - Dla pakietów systemowych (.deb/.rpm/.pkg.tar.zst) pobiera pakiet, weryfikuje SHA256
    i przekazuje do systemowego menedżera pakietów (bez własnej podmiany plików systemowych)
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
from typing import Callable, Dict, List, Optional, Tuple

from connectEngine.version import APP_VERSION, GITHUB_API_LATEST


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
    """Konwertuje string wersji (np. 'v2.0.0', '2.1.0-rc1') na krotkę liczb."""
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
    """Oblicza sumę kontrolną SHA256 pliku."""
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def parse_sha256sums(content: str) -> Dict[str, str]:
    """Parsuje zawartość pliku SHA256SUMS.txt do mapy {filename: sha256_hex}."""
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


def detect_package_preference(system_name: Optional[str] = None) -> str:
    """
    Zwraca preferowany typ pakietu aktualizacji dla bieżącego systemu:
      'win_setup', 'win_exe', 'appimage', 'deb', 'rpm', 'arch', 'linux_bin'
    """
    sys_name = system_name or platform.system()
    if sys_name == "Windows":
        if getattr(sys, "frozen", False) and "maroffb_studio_windows" in sys.executable.lower():
            return "win_exe"
        return "win_setup"

    if sys_name == "Linux":
        if os.environ.get("APPIMAGE"):
            return "appimage"
        if os.path.isfile("/etc/arch-release") or shutil.which("pacman"):
            return "arch"
        if os.path.isfile("/etc/fedora-release") or os.path.isfile("/etc/redhat-release") or shutil.which("dnf"):
            return "rpm"
        if os.path.isfile("/etc/debian_version") or shutil.which("dpkg"):
            return "deb"
        return "linux_bin"

    return "linux_bin"


def select_best_asset(
    assets: List[Dict],
    pref: Optional[str] = None,
) -> Tuple[str, str, int]:
    """
    Wybiera najlepszy plik z listy assetów GitHub Release dla danej platformy.
    Zwraca (name, download_url, size).
    """
    if not assets:
        return "", "", 0

    pref = pref or detect_package_preference()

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


class GitHubUpdater:
    """Sprawdza, weryfikuje (SHA256), pobiera i instaluje aktualizacje z GitHub Releases."""

    def __init__(
        self,
        current_version: str = APP_VERSION,
        api_url: str = GITHUB_API_LATEST,
        skipped_version: str = "",
    ):
        self.current_version = current_version
        self.api_url = api_url
        self.skipped_version = skipped_version

    def check_for_update(self, timeout: float = 8.0, ignore_skipped: bool = False) -> UpdateInfo:
        """Odpytuje GitHub API o najnowszy release i porównuje z bieżącą wersją."""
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
        """
        Pobiera plik aktualizacji do katalogu tymczasowego i weryfikuje SHA256
        (jeśli expected_sha256 jest podane).
        """
        if not asset_url:
            raise ValueError("Brak adresu URL pliku aktualizacji.")

        update_dir = os.path.join(tempfile.gettempdir(), "MaroFFB_Update")
        os.makedirs(update_dir, exist_ok=True)
        dest_path = os.path.join(update_dir, asset_name or "maroffb_update.bin")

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
                        progress_cb(pct, f"Pobieranie: {mb_done:.1f} / {mb_tot:.1f} MB ({pct}%)")

        if expected_sha256:
            actual_sha = compute_sha256(dest_path)
            if actual_sha != expected_sha256.lower():
                try:
                    os.remove(dest_path)
                except OSError:
                    pass
                raise ValueError(
                    f"Błąd weryfikacji SHA256! Oczekiwano {expected_sha256[:16]}..., otrzymano {actual_sha[:16]}..."
                )

        if progress_cb:
            sha_note = " (SHA256 OK)" if expected_sha256 else ""
            progress_cb(100, f"Pobrano: {asset_name}{sha_note}")
        return dest_path

    def apply_update(self, downloaded_path: str) -> Tuple[bool, str]:
        """
        Uruchamia pobrany instalator lub aktualizuje AppImage/binarkę i zamyka bieżący proces.
        Zwraca (czy_zamknąć_aplikację, komunikat).
        """
        if not os.path.isfile(downloaded_path):
            return False, f"Nie znaleziono pobranego pliku: {downloaded_path}"

        lower = downloaded_path.lower()

        if platform.system() == "Windows":
            if "setup" in lower and lower.endswith(".exe"):
                subprocess.Popen(
                    [downloaded_path, "/SILENT", "/CLOSEAPPLICATIONS", "/RESTARTAPPLICATIONS"],
                    creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
                )
                return True, "Uruchomiono instalator aktualizacji Windows."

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
                    return True, "Zastosowanie aktualizacji — aplikacja zostanie uruchomiona ponownie."
                os.startfile(downloaded_path)  # type: ignore[attr-defined]
                return True, "Uruchomiono pobraną wersję aplikacji."

        elif platform.system() == "Linux":
            os.chmod(downloaded_path, 0o755)

            # Pakiety systemowe przekazujemy wyłącznie do systemowego menedżera pakietów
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
                return True, f"Przekazano pakiet do menedżera systemu: {os.path.basename(downloaded_path)}"

            # Aktualizacja AppImage
            appimage_path = os.environ.get("APPIMAGE", "")
            if lower.endswith(".appimage") and appimage_path and os.path.isfile(appimage_path):
                shutil.copy2(downloaded_path, appimage_path + ".new")
                os.replace(appimage_path + ".new", appimage_path)
                os.chmod(appimage_path, 0o755)
                subprocess.Popen([appimage_path], start_new_session=True)
                return True, "Zaktualizowano AppImage — ponowne uruchomienie..."

            # Podmiana samodzielnej binarki Linux
            if getattr(sys, "frozen", False) and os.path.isfile(sys.executable):
                target = sys.executable
                shutil.copy2(downloaded_path, target + ".new")
                os.replace(target + ".new", target)
                os.chmod(target, 0o755)
                subprocess.Popen([target], start_new_session=True)
                return True, "Zaktualizowano binarkę Linux — ponowne uruchomienie..."

        return False, f"Pobrano plik do: {downloaded_path}"

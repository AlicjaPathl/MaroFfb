"""
connectEngine/installer.py — Instalacja / deinstalacja moda MaroFFB.

Obsługuje:
  - Wypakowywanie ZIP moda do katalogu mods/ gry
  - Wykrywanie już zainstalowanej wersji
  - Bezpieczne nadpisywanie (kopia backup)
  - Deinstalację (usunięcie ZIPa / folderu)
  - Instalację z pliku .exe (self-extracting ZIP) — szuka w nim ZIPa moda
"""

import os
import shutil
import zipfile
import struct
import time
from dataclasses import dataclass
from enum import Enum, auto
from typing import Optional, Callable

from connectEngine.discovery import GameEntry


class InstallStatus(Enum):
    OK            = auto()   # zainstalowano pomyślnie
    ALREADY_UP    = auto()   # już zainstalowany (ta sama wersja)
    UPDATED       = auto()   # zaktualizowano (nadpisano)
    REMOVED       = auto()   # odinstalowano
    ERROR         = auto()   # błąd
    NOT_FOUND     = auto()   # nie znaleziono źródłowego ZIPa


@dataclass
class InstallResult:
    status: InstallStatus
    message: str
    dest_path: str = ""


class ModInstaller:
    """
    Instaluje mod MaroFFB do wskazanej instalacji gry.

    Użycie:
        installer = ModInstaller(build_dir="build")
        result = installer.install(entry)   # entry: GameEntry
        result = installer.uninstall(entry)
    """

    def __init__(self, build_dir: Optional[str] = None,
                 progress_cb: Optional[Callable[[int, str], None]] = None):
        """
        build_dir  — katalog z gotowymi ZIPami (build/maroffb_fs22/, build/maroffb_fs25/)
                     Jeśli None → szuka względem tego pliku
        progress_cb(percent: int, message: str) — callback postępu dla GUI
        """
        if build_dir is None:
            here = os.path.dirname(os.path.abspath(__file__))
            build_dir = os.path.join(os.path.dirname(here), "build")
        self.build_dir = build_dir
        self.progress_cb = progress_cb

    # ── Publiczne API ─────────────────────────────────────────────────────────

    def get_source_zip(self, game_id: str) -> Optional[str]:
        """Zwraca ścieżkę do lokalnego ZIPa moda; jeśli brak, próbuje go zbudować."""
        sub = "maroffb_fs22" if game_id == "FS22" else "maroffb_fs25"
        name = "FS22_maroFfb.zip" if game_id == "FS22" else "FS25_maroFfb.zip"
        path = os.path.join(self.build_dir, sub, name)
        if os.path.isfile(path):
            return path
        try:
            from build import build_mod
            target = "fs22" if game_id == "FS22" else "fs25"
            built_path = str(build_mod(target))
            if os.path.isfile(built_path):
                return built_path
        except Exception:
            pass
        return None

    def is_installed(self, entry: GameEntry) -> bool:
        """Czy mod jest zainstalowany w danej instalacji gry?"""
        zip_path = os.path.join(entry.mods_dir, entry.mod_zip_name)
        folder_path = os.path.join(entry.mods_dir, entry.mod_zip_name.replace(".zip", ""))
        return os.path.isfile(zip_path) or os.path.isdir(folder_path)

    def get_installed_version(self, entry: GameEntry) -> Optional[str]:
        """
        Próbuje odczytać wersję zainstalowanego moda z modDesc.xml wewnątrz ZIPa.
        Zwraca string wersji lub None.
        """
        zip_path = os.path.join(entry.mods_dir, entry.mod_zip_name)
        if not os.path.isfile(zip_path):
            return None
        try:
            with zipfile.ZipFile(zip_path, "r") as zf:
                if "modDesc.xml" in zf.namelist():
                    with zf.open("modDesc.xml") as f:
                        content = f.read().decode("utf-8", errors="replace")
                    for line in content.splitlines():
                        if "<version>" in line:
                            start = line.find("<version>") + len("<version>")
                            end = line.find("</version>")
                            if start > 0 and end > start:
                                return line[start:end].strip()
        except Exception:
            pass
        return None

    def install(self, entry: GameEntry,
                source_zip: Optional[str] = None) -> InstallResult:
        """
        Instaluje mod do entry.mods_dir.
        source_zip — opcjonalna ścieżka do ZIPa; jeśli None — szuka w build_dir.
        """
        self._progress(0, f"Instalacja moda {entry.mod_zip_name}...")

        if source_zip is None:
            source_zip = self.get_source_zip(entry.game_id)
        if source_zip is None:
            return InstallResult(
                InstallStatus.NOT_FOUND,
                f"Nie znaleziono ZIPa moda dla {entry.game_id}. Uruchom 'make {entry.game_id.lower()}'.",
            )

        # Upewnij się że katalog mods istnieje
        try:
            os.makedirs(entry.mods_dir, exist_ok=True)
        except OSError as e:
            return InstallResult(InstallStatus.ERROR,
                                 f"Nie można utworzyć katalogu mods: {e}")

        dest = os.path.join(entry.mods_dir, entry.mod_zip_name)
        self._progress(10, "Sprawdzanie istniejącej wersji...")

        already_installed = self.is_installed(entry)
        status = InstallStatus.UPDATED if already_installed else InstallStatus.OK

        # Backup jeśli nadpisujemy
        if already_installed and os.path.isfile(dest):
            backup = dest + f".bak_{int(time.time())}"
            try:
                shutil.copy2(dest, backup)
                self._progress(25, f"Backup: {os.path.basename(backup)}")
            except Exception:
                pass

        self._progress(40, "Kopiowanie moda...")
        try:
            shutil.copy2(source_zip, dest)
        except Exception as e:
            return InstallResult(InstallStatus.ERROR, f"Błąd kopiowania: {e}")

        # Weryfikacja: sprawdź czy ZIP jest czytelny
        self._progress(80, "Weryfikacja archiwum...")
        try:
            with zipfile.ZipFile(dest, "r") as zf:
                names = zf.namelist()
            if "modDesc.xml" not in names:
                return InstallResult(InstallStatus.ERROR,
                                     "Nieprawidłowy ZIP moda — brak modDesc.xml")
        except zipfile.BadZipFile:
            return InstallResult(InstallStatus.ERROR, "Uszkodzony plik ZIP moda.")

        self._progress(100, "Zainstalowano!")
        label = "Zaktualizowano" if status == InstallStatus.UPDATED else "Zainstalowano"
        return InstallResult(status, f"{label} mod → {dest}", dest_path=dest)

    def uninstall(self, entry: GameEntry) -> InstallResult:
        """Usuwa mod z katalogu mods/ gry."""
        removed = False
        # Usuń ZIP
        zip_path = os.path.join(entry.mods_dir, entry.mod_zip_name)
        if os.path.isfile(zip_path):
            try:
                os.remove(zip_path)
                removed = True
            except Exception as e:
                return InstallResult(InstallStatus.ERROR, f"Błąd usuwania ZIP: {e}")
        # Usuń folder (jeśli był wypakowany)
        folder_path = os.path.join(entry.mods_dir, entry.mod_zip_name.replace(".zip", ""))
        if os.path.isdir(folder_path):
            try:
                shutil.rmtree(folder_path)
                removed = True
            except Exception as e:
                return InstallResult(InstallStatus.ERROR, f"Błąd usuwania folderu: {e}")
        if removed:
            return InstallResult(InstallStatus.REMOVED,
                                 f"Odinstalowano mod z {entry.mods_dir}")
        return InstallResult(InstallStatus.NOT_FOUND,
                             f"Mod nie był zainstalowany w {entry.mods_dir}")

    def install_from_exe(self, exe_path: str, entry: GameEntry) -> InstallResult:
        """
        Instaluje mod z pliku .exe (self-extracting archive).
        Szuka wewnątrz .exe ZIPa moda (FS22_maroFfb.zip / FS25_maroFfb.zip)
        metodą przeszukiwania sygnatury PK (ZIP header).
        """
        self._progress(0, f"Otwieranie {os.path.basename(exe_path)}...")
        if not os.path.isfile(exe_path):
            return InstallResult(InstallStatus.NOT_FOUND,
                                 f"Nie znaleziono pliku: {exe_path}")

        extracted_zip = self._extract_zip_from_exe(exe_path, entry.game_id)
        if extracted_zip is None:
            return InstallResult(
                InstallStatus.ERROR,
                "Nie znaleziono ZIPa moda wewnątrz pliku .exe. "
                "Upewnij się że wybrałeś właściwy instalator."
            )
        self._progress(60, "Znaleziono ZIP wewnątrz .exe — instalowanie...")
        result = self.install(entry, source_zip=extracted_zip)
        # Usuń tymczasowy plik
        try:
            os.remove(extracted_zip)
        except Exception:
            pass
        return result

    # ── Prywatne ─────────────────────────────────────────────────────────────

    def _extract_zip_from_exe(self, exe_path: str, game_id: str) -> Optional[str]:
        """
        Szuka nagłówka ZIP (PK\x03\x04) w pliku EXE i wypakowuje zagnieżdżony ZIP.
        Zwraca ścieżkę do tymczasowego ZIPa lub None.
        """
        ZIP_SIG = b"PK\x03\x04"
        mod_name = "FS22_maroFfb" if game_id == "FS22" else "FS25_maroFfb"
        tmp_path = f"/tmp/maroffb_extracted_{game_id}_{int(time.time())}.zip"

        try:
            with open(exe_path, "rb") as f:
                data = f.read()

            # Szukaj ZIPa zawierającego 'modDesc.xml' i nazwy moda
            offset = 0
            while True:
                idx = data.find(ZIP_SIG, offset)
                if idx < 0:
                    break
                # Spróbuj otworzyć ZIP od tej pozycji
                try:
                    import io
                    buf = io.BytesIO(data[idx:])
                    with zipfile.ZipFile(buf, "r") as zf:
                        names = zf.namelist()
                        if "modDesc.xml" in names:
                            # To jest nasz mod!
                            with open(tmp_path, "wb") as out:
                                out.write(data[idx:])
                            # Weryfikuj
                            with zipfile.ZipFile(tmp_path, "r") as check:
                                if "modDesc.xml" in check.namelist():
                                    return tmp_path
                except Exception:
                    pass
                offset = idx + 1

        except Exception:
            pass
        return None

    def _progress(self, pct: int, msg: str):
        if self.progress_cb:
            self.progress_cb(pct, msg)

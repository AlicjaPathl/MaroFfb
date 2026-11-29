"""
connectEngine/discovery.py — Wykrywanie zainstalowanych gier FS22/FS25.

Obsługiwane platformy:
  - Steam (Linux natywny + Proton)
  - Heroic Games Launcher (Epic Games przez Wine/Proton)
  - GOG / Legendary CLI (Epic)
  - Windows natywny (Documents/My Games)
  - Ręcznie wskazany katalog przez użytkownika

Dla każdej znalezionej instalacji zwraca GameEntry z:
  - game_id:    "FS22" | "FS25"
  - platform:   GamePlatform enum
  - game_dir:   katalog danych gry (gdzie jest modSettings/)
  - mods_dir:   katalog mods/ (gdzie wkładamy ZIP)
  - label:      czytelna etykieta dla UI
  - found:      True jeśli katalog naprawdę istnieje
"""

import os
import json
import glob
import platform as _platform
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import List, Optional


class GamePlatform(Enum):
    STEAM       = auto()   # Steam (Linux native lub Proton)
    HEROIC      = auto()   # Heroic Games Launcher (Epic)
    EPIC_LEGEND = auto()   # Legendary CLI
    GOG         = auto()   # GOG Galaxy
    WINDOWS_NATIVE = auto()# Natywny Windows / Wine
    MANUAL      = auto()   # Ręcznie dodany przez użytkownika


PLATFORM_LABEL = {
    GamePlatform.STEAM:         "Steam",
    GamePlatform.HEROIC:        "Heroic (Epic)",
    GamePlatform.EPIC_LEGEND:   "Legendary (Epic)",
    GamePlatform.GOG:           "GOG Galaxy",
    GamePlatform.WINDOWS_NATIVE:"Windows / Wine",
    GamePlatform.MANUAL:        "Ręcznie",
}

FS_FOLDER = {
    "FS22": "FarmingSimulator2022",
    "FS25": "FarmingSimulator2025",
}


@dataclass
class GameEntry:
    game_id: str           # "FS22" | "FS25"
    platform: GamePlatform
    game_dir: str          # katalog danych gry
    mods_dir: str          # game_dir/mods
    label: str             # czytelna etykieta
    found: bool            # czy katalog naprawdę istnieje
    extra: dict = field(default_factory=dict)

    @property
    def platform_label(self) -> str:
        return PLATFORM_LABEL.get(self.platform, str(self.platform))

    @property
    def status_text(self) -> str:
        if self.found:
            return f"✓ Znaleziono — {self.mods_dir}"
        return f"✗ Nie znaleziono — {self.game_dir}"

    @property
    def mod_zip_name(self) -> str:
        return f"{'FS22' if self.game_id == 'FS22' else 'FS25'}_maroFfb.zip"


class GameDiscovery:
    """
    Wykrywa wszystkie instalacje FS22/FS25 na bieżącej maszynie.

    Użycie:
        disc = GameDiscovery()
        entries = disc.scan()   # → List[GameEntry]
    """

    def __init__(self):
        self.home = os.path.expanduser("~")
        self.is_windows = _platform.system() == "Windows"

    def scan(self) -> List[GameEntry]:
        """Uruchamia pełne skanowanie. Zwraca listę GameEntry (może być pusta)."""
        results: List[GameEntry] = []
        results += self._scan_steam()
        results += self._scan_heroic()
        results += self._scan_legendary()
        results += self._scan_windows_native()
        # Deduplikuj po game_dir (może być steam + proton w tym samym miejscu)
        seen = set()
        unique = []
        for e in results:
            key = (e.game_id, os.path.normpath(e.game_dir))
            if key not in seen:
                seen.add(key)
                unique.append(e)
        return unique

    # ── Steam ─────────────────────────────────────────────────────────────────

    def _get_steam_roots(self) -> List[str]:
        roots = []
        if self.is_windows:
            candidates = [
                r"C:\Program Files (x86)\Steam",
                r"C:\Program Files\Steam",
                os.path.join(self.home, "Steam"),
            ]
        else:
            candidates = [
                os.path.join(self.home, ".steam", "steam"),
                os.path.join(self.home, ".steam", "root"),
                os.path.join(self.home, ".local", "share", "Steam"),
                os.path.join(self.home, ".var", "app", "com.valvesoftware.Steam", ".local", "share", "Steam"),
                os.path.join(self.home, ".var", "app", "com.valvesoftware.Steam", ".steam", "steam"),
                os.path.join(self.home, ".var", "app", "com.valvesoftware.Steam", ".steam", "root"),
                "/usr/lib/steam",
            ]
        for c in candidates:
            if os.path.isdir(c):
                roots.append(c)
        # Dodatkowe biblioteki z libraryfolders.vdf
        for root in list(roots):
            vdf = os.path.join(root, "steamapps", "libraryfolders.vdf")
            if os.path.isfile(vdf):
                try:
                    with open(vdf, encoding="utf-8", errors="replace") as f:
                        for line in f:
                            line = line.strip()
                            if '"path"' in line.lower():
                                parts = line.split('"')
                                if len(parts) >= 4:
                                    extra_path = parts[3].replace("\\\\", "\\")
                                    if os.path.isdir(extra_path) and extra_path not in roots:
                                        roots.append(extra_path)
                except Exception:
                    pass
        return roots

    def _scan_steam(self) -> List[GameEntry]:
        entries = []
        # AppID map
        app_map = [("FS22", "1248130"), ("FS25", "2300320")]
        for steam_root in self._get_steam_roots():
            for game_id, app_id in app_map:
                folder_name = FS_FOLDER[game_id]
                if self.is_windows:
                    # Windows: Documents/My Games/FarmingSimulatorXXXX
                    docs = os.path.join(self.home, "Documents", "My Games", folder_name)
                    if os.path.isdir(docs):
                        entries.append(self._make_entry(game_id, GamePlatform.STEAM, docs,
                                                        f"Steam — {game_id} (Windows)"))
                else:
                    # Linux: Proton compatdata
                    proton_path = os.path.join(
                        steam_root, "steamapps", "compatdata", app_id,
                        "pfx", "drive_c", "users", "steamuser",
                        "Documents", "My Games", folder_name
                    )
                    if os.path.isdir(proton_path):
                        entries.append(self._make_entry(game_id, GamePlatform.STEAM, proton_path,
                                                        f"Steam (Proton) — {game_id}"))
                    # Natywna instalacja Linux (rzadka)
                    native_path = os.path.join(self.home, "Documents", "My Games", folder_name)
                    if os.path.isdir(native_path):
                        entries.append(self._make_entry(game_id, GamePlatform.STEAM, native_path,
                                                        f"Steam (natywny Linux) — {game_id}"))
        return entries

    # ── Heroic Games Launcher (Epic) ──────────────────────────────────────────

    def _get_heroic_dirs(self) -> List[str]:
        """Zwraca katalogi konfiguracji Heroic."""
        candidates = [
            os.path.join(self.home, ".config", "heroic"),
            os.path.join(self.home, ".var", "app",
                         "com.heroicgameslauncher.hgl", "config", "heroic"),
        ]
        return [c for c in candidates if os.path.isdir(c)]

    def _scan_heroic(self) -> List[GameEntry]:
        """
        Czyta Heroic library.json / installed.json żeby znaleźć FS22/FS25.
        Heroic używa Wine / Proton → szuka pfx/drive_c/.../My Games/...
        """
        entries = []
        keywords = {
            "FS22": ["Farming Simulator 22", "FarmingSimulator22", "FarmingSimulator2022"],
            "FS25": ["Farming Simulator 25", "FarmingSimulator25", "FarmingSimulator2025"],
        }

        for heroic_cfg in self._get_heroic_dirs():
            # Heroic stores per-game config in gog_store / legendary
            for subdir in ["legendary", "gog_store"]:
                lib_file = os.path.join(heroic_cfg, subdir, "library.json")
                inst_file = os.path.join(heroic_cfg, subdir, "installed.json")
                for jpath in [lib_file, inst_file]:
                    if not os.path.isfile(jpath):
                        continue
                    try:
                        with open(jpath, encoding="utf-8") as f:
                            data = json.load(f)
                        # library.json: {"library": [{...}]} or [{...}]
                        games = data if isinstance(data, list) else data.get("library", data.get("installed", []))
                        if isinstance(games, dict):
                            games = list(games.values())
                        for game in games:
                            title = str(game.get("title", "") or game.get("app_name", ""))
                            install_path = str(game.get("install", {}).get("install_path", "")
                                               or game.get("install_path", ""))
                            for game_id, kws in keywords.items():
                                if any(kw.lower() in title.lower() for kw in kws):
                                    # Szukaj pfx wine
                                    pfx = self._find_wine_pfx(install_path, heroic_cfg, title)
                                    if pfx:
                                        folder = FS_FOLDER[game_id]
                                        gdir = os.path.join(pfx, "drive_c", "users", "steamuser",
                                                            "Documents", "My Games", folder)
                                        if not os.path.isdir(gdir):
                                            gdir = os.path.join(pfx, "drive_c", "users", "user",
                                                                "Documents", "My Games", folder)
                                        entries.append(self._make_entry(
                                            game_id, GamePlatform.HEROIC, gdir,
                                            f"Heroic (Epic) — {game_id}: {title}"
                                        ))
                    except Exception:
                        pass
        return entries

    def _find_wine_pfx(self, install_path: str, heroic_cfg: str, title: str) -> Optional[str]:
        """Próbuje znaleźć prefiks Wine dla danej gry Heroic."""
        candidates = []
        # Heroic domyślny pfx w katalogu gry
        if install_path:
            candidates.append(os.path.join(install_path, "pfx"))
        # ~/.local/share/heroic/prefixes/legendary/<app_name>
        pref_dir = os.path.join(self.home, ".local", "share", "heroic", "prefixes")
        if os.path.isdir(pref_dir):
            candidates += glob.glob(os.path.join(pref_dir, "*", "*"))
        for c in candidates:
            if os.path.isdir(os.path.join(c, "drive_c")):
                return c
        return None

    # ── Legendary CLI (Epic) ──────────────────────────────────────────────────

    def _scan_legendary(self) -> List[GameEntry]:
        entries = []
        legendary_cfg = os.path.join(self.home, ".config", "legendary")
        installed_json = os.path.join(legendary_cfg, "installed.json")
        if not os.path.isfile(installed_json):
            # Sprawdź też ~/.cache/legendary
            installed_json = os.path.join(self.home, ".cache", "legendary", "installed.json")
        if not os.path.isfile(installed_json):
            return entries
        try:
            with open(installed_json, encoding="utf-8") as f:
                data = json.load(f)
            kw_map = {
                "FS22": ["Farming Simulator 22", "FarmingSimulator22"],
                "FS25": ["Farming Simulator 25", "FarmingSimulator25"],
            }
            for app_name, info in data.items():
                title = str(info.get("title", app_name))
                for game_id, kws in kw_map.items():
                    if any(kw.lower() in title.lower() for kw in kws) or any(
                        kw.lower() in app_name.lower() for kw in kws
                    ):
                        # Legendary nie ma Wine — szukamy proton prefix
                        wine_root = str(info.get("wine_prefix", ""))
                        folder = FS_FOLDER[game_id]
                        for user in ["steamuser", "user"]:
                            gdir = os.path.join(wine_root, "drive_c", "users", user,
                                                "Documents", "My Games", folder)
                            if os.path.isdir(gdir) or wine_root:
                                entries.append(self._make_entry(
                                    game_id, GamePlatform.EPIC_LEGEND, gdir,
                                    f"Legendary (Epic) — {game_id}: {title}"
                                ))
                                break
        except Exception:
            pass
        return entries

    # ── Windows natywny / dokumenty ──────────────────────────────────────────

    def _scan_windows_native(self) -> List[GameEntry]:
        entries = []
        # Klasyczny Windows: Documents/My Games
        for base in [
            os.path.join(self.home, "Documents", "My Games"),
            os.path.join(self.home, "Dokumenty", "My Games"),
            # Polskie Windows
            os.path.join(self.home, "Dokumenty", "Moje gry"),
        ]:
            for game_id, folder in FS_FOLDER.items():
                gdir = os.path.join(base, folder)
                if os.path.isdir(gdir):
                    entries.append(self._make_entry(
                        game_id, GamePlatform.WINDOWS_NATIVE, gdir,
                        f"Windows — {game_id}"
                    ))
        return entries

    # ── Pomocnicze ────────────────────────────────────────────────────────────

    def _make_entry(self, game_id: str, platform: GamePlatform,
                    game_dir: str, label: str) -> GameEntry:
        mods_dir = os.path.join(game_dir, "mods")
        found = os.path.isdir(game_dir)
        return GameEntry(
            game_id=game_id,
            platform=platform,
            game_dir=game_dir,
            mods_dir=mods_dir,
            label=label,
            found=found,
        )

    def add_manual(self, game_id: str, path: str) -> GameEntry:
        """Dodaje ręcznie wskazany katalog."""
        return self._make_entry(game_id, GamePlatform.MANUAL, path, f"Ręcznie — {game_id}")

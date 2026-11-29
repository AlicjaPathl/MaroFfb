import os
import json
import time
import socket
from typing import Optional, Tuple, Dict, Any, List


class FSBridge:
    """
    Mostek komunikacyjny pomiędzy Farming Simulator (FS22 / FS25) a aplikacją MaroFFB.
    Odpytuje kanały w kolejności:
    1. Linux RAM Shared Memory (/dev/shm)
    2. Proton / Wine Prefix lub natywny folder modSettings
    3. Gniazdo sieciowe UDP (port 49800)
    """

    def __init__(self, udp_port: int = 49800):
        self.udp_port = udp_port
        self.udp_sock: Optional[socket.socket] = None
        self._init_udp()

        self.telemetry_paths = self._discover_paths("modSettings/maroffb_telemetry.json", shm_name="maroffb_telemetry.json")
        self.music_cmd_paths = self._discover_paths("modSettings/maroffb_music_cmd.json", shm_name="maroffb_music_cmd.json")
        self.fs22_mod_paths, self.fs25_mod_paths = self._discover_mod_paths()

        self.last_receipt_time = 0.0
        self.last_data: Optional[Dict[str, Any]] = None
        self.active_game: Optional[str] = None

    @staticmethod
    def _candidate_fs_dirs() -> List[Tuple[str, str]]:
        """Zwraca listę par (wersja_gry, katalog_danych_gry)."""
        home = os.path.expanduser("~")
        candidates: List[Tuple[str, str]] = []

        # Standardowe ścieżki Windows / natywne
        win_docs = os.path.join(home, "Documents", "My Games")
        candidates.append(("FS22", os.path.join(win_docs, "FarmingSimulator2022")))
        candidates.append(("FS25", os.path.join(win_docs, "FarmingSimulator2025")))

        # Popularne lokalizacje Proton / Steam na Linuksie (natywny + Flatpak)
        steam_roots = [
            os.path.join(home, ".steam", "steam"),
            os.path.join(home, ".steam", "root"),
            os.path.join(home, ".local", "share", "Steam"),
            os.path.join(home, ".var", "app", "com.valvesoftware.Steam", ".local", "share", "Steam"),
            os.path.join(home, ".var", "app", "com.valvesoftware.Steam", ".steam", "steam"),
            "/home/neon/dyski/nvme/SteamLibrary",
        ]
        # FS22 AppID = 1248130, FS25 AppID = 2300320
        app_map = [
            ("FS22", "1248130", "FarmingSimulator2022"),
            ("FS25", "2300320", "FarmingSimulator2025"),
        ]
        for root in steam_roots:
            for game, app_id, folder in app_map:
                pfx_dir = os.path.join(
                    root,
                    "steamapps",
                    "compatdata",
                    app_id,
                    "pfx",
                    "drive_c",
                    "users",
                    "steamuser",
                    "Documents",
                    "My Games",
                    folder,
                )
                candidates.append((game, pfx_dir))

        # Użyj GameDiscovery (libraryfolders.vdf, Heroic, Legendary itp.)
        try:
            from connectEngine.discovery import GameDiscovery
            for entry in GameDiscovery().scan():
                if entry.game_dir:
                    candidates.append((entry.game_id, entry.game_dir))
        except Exception:
            pass

        # Deduplikacja z zachowaniem kolejności
        seen = set()
        unique: List[Tuple[str, str]] = []
        for game, path in candidates:
            if path not in seen:
                seen.add(path)
                unique.append((game, path))
        return unique

    def _discover_paths(self, rel_subpath: str, shm_name: str) -> List[str]:
        paths: List[str] = []
        if os.path.isdir("/dev/shm"):
            paths.append(os.path.join("/dev/shm", shm_name))
        for _, base_dir in self._candidate_fs_dirs():
            paths.append(os.path.join(base_dir, rel_subpath))
        return paths

    def _discover_mod_paths(self) -> Tuple[List[str], List[str]]:
        home = os.path.expanduser("~")
        fs22_paths = [
            os.path.join(home, "Desktop", "FS22 Mody", "FS22_maroFfb.zip"),
            os.path.join(home, "Desktop", "FS22 Mody", "FS22_maroFfb"),
            "/home/neon/Desktop/FS22 Mody/FS22_maroFfb.zip",
            "/home/neon/Desktop/FS22 Mody/FS22_maroFfb",
        ]
        fs25_paths = [
            os.path.join(home, "Desktop", "FS25 Mody", "FS25_maroFfb.zip"),
            os.path.join(home, "Desktop", "FS25 Mody", "FS25_maroFfb"),
            "/home/neon/Desktop/FS25 Mody/FS25_maroFfb.zip",
            "/home/neon/Desktop/FS25 Mody/FS25_maroFfb",
        ]

        for game, base_dir in self._candidate_fs_dirs():
            target = fs22_paths if game == "FS22" else fs25_paths
            mod_name = "FS22_maroFfb" if game == "FS22" else "FS25_maroFfb"
            target.append(os.path.join(base_dir, "mods", f"{mod_name}.zip"))
            target.append(os.path.join(base_dir, "mods", mod_name))

        return list(dict.fromkeys(fs22_paths)), list(dict.fromkeys(fs25_paths))

    def register_game_dir(self, game_id: str, game_dir: str):
        """Dodaje ręcznie wskazany katalog gry do ścieżek telemetrii, radia i modów."""
        if not game_dir:
            return
        tel_p = os.path.join(game_dir, "modSettings", "maroffb_telemetry.json")
        cmd_p = os.path.join(game_dir, "modSettings", "maroffb_music_cmd.json")
        if tel_p not in self.telemetry_paths:
            self.telemetry_paths.append(tel_p)
        if cmd_p not in self.music_cmd_paths:
            self.music_cmd_paths.append(cmd_p)
        mod_name = "FS22_maroFfb" if game_id == "FS22" else "FS25_maroFfb"
        target_list = self.fs22_mod_paths if game_id == "FS22" else self.fs25_mod_paths
        for suffix in (f"{mod_name}.zip", mod_name):
            mp = os.path.join(game_dir, "mods", suffix)
            if mp not in target_list:
                target_list.append(mp)

    def _init_udp(self):
        try:
            self.udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.udp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.udp_sock.bind(("127.0.0.1", self.udp_port))
            self.udp_sock.setblocking(False)
        except Exception as e:
            self.udp_sock = None
            print(f"[FSBridge] Port UDP {self.udp_port} niedostępny: {e}")

    def check_installed_mods(self) -> Tuple[bool, bool]:
        """Zwraca krotkę (fs22_installed, fs25_installed)."""
        fs22_ok = any(os.path.exists(p) for p in self.fs22_mod_paths)
        fs25_ok = any(os.path.exists(p) for p in self.fs25_mod_paths)
        return fs22_ok, fs25_ok

    def broadcast_music(
        self,
        track_name: str,
        yt_url: str,
        pos_sec: float,
        is_playing: bool,
        channel: str = "1.00",
        is_host: bool = True,
    ):
        """Wysyła komendę synchronizacji kanału i utworu do gry FS."""
        payload = {
            "channel": channel,
            "track": track_name,
            "url": yt_url,
            "pos": round(float(pos_sec), 2),
            "playing": bool(is_playing),
            "isHost": bool(is_host),
            "timestamp": time.time(),
        }
        json_str = json.dumps(payload, ensure_ascii=False)

        for p in self.music_cmd_paths:
            try:
                parent = os.path.dirname(p)
                # Pomiń nieistniejące prefiksy Protona, zapisuj tylko tam gdzie istnieje katalog gry lub /dev/shm
                if p.startswith("/dev/shm"):
                    pass
                else:
                    game_root = os.path.dirname(parent)
                    if not os.path.isdir(game_root):
                        continue
                    os.makedirs(parent, exist_ok=True)

                tmp_path = f"{p}.tmp"
                with open(tmp_path, "w", encoding="utf-8") as f:
                    f.write(json_str)
                os.replace(tmp_path, p)
            except Exception:
                pass

    def poll_telemetry(self) -> Tuple[bool, Optional[Dict[str, Any]]]:
        now = time.time()
        data: Optional[Dict[str, Any]] = None
        source_path: Optional[str] = None

        # 1. Pamięć współdzielona RAM / pliki
        for p in self.telemetry_paths:
            if os.path.exists(p):
                try:
                    mtime = os.path.getmtime(p)
                    if now - mtime < 2.0:
                        with open(p, "r", encoding="utf-8") as f:
                            content = f.read().strip()
                        if content:
                            data = json.loads(content)
                            source_path = p
                            break
                except Exception:
                    pass

        # 2. UDP jako fallback — opróżnij bufor i weź najnowszy pakiet
        if not data and self.udp_sock:
            latest_pkt = None
            while True:
                try:
                    pkt, _ = self.udp_sock.recvfrom(4096)
                    if pkt:
                        latest_pkt = pkt
                except BlockingIOError:
                    break
                except Exception:
                    break
            if latest_pkt:
                try:
                    data = json.loads(latest_pkt.decode("utf-8"))
                except Exception:
                    data = None

        if isinstance(data, dict):
            self.last_receipt_time = now
            self.last_data = data
            inferred_game = data.get("game")
            if not inferred_game and source_path:
                if "FarmingSimulator2025" in source_path:
                    inferred_game = "FS25"
                elif "FarmingSimulator2022" in source_path:
                    inferred_game = "FS22"
            self.active_game = str(inferred_game or "FS22")
            return True, data

        # Krótka tolerancja na przejściowy zapis pliku (eliminuje migotanie statusu)
        if self.last_data is not None and (now - self.last_receipt_time) <= 1.8:
            return True, self.last_data

        self.active_game = None
        self.last_data = None
        return False, None

    def close(self):
        if self.udp_sock:
            try:
                self.udp_sock.close()
            except Exception:
                pass
            self.udp_sock = None

    # ─── MaroRadio — komendy radiowe do Lua ──────────────────────────────────────

    def _get_radio_cmd_paths(self) -> list:
        paths = []
        if os.path.isdir("/dev/shm"):
            paths.append("/dev/shm/maroffb_radio_cmd.json")
        for _, base_dir in self._candidate_fs_dirs():
            paths.append(os.path.join(base_dir, "modSettings", "maroffb_radio_cmd.json"))
        return paths

    def _get_radio_state_paths(self) -> list:
        paths = []
        if os.path.isdir("/dev/shm"):
            paths.append("/dev/shm/maroffb_radio_state.json")
        for _, base_dir in self._candidate_fs_dirs():
            paths.append(os.path.join(base_dir, "modSettings", "maroffb_radio_state.json"))
        return paths

    def send_radio_command(self, cmd: str, **kwargs):
        """
        Wysyła komendę radiową do Lua moda przez plik JSON.

        cmd może być: 'radio_state', 'ad_start', 'ad_resume'
        """
        payload = {"cmd": cmd, "timestamp": time.time(), **kwargs}
        json_str = json.dumps(payload, ensure_ascii=False)

        for p in self._get_radio_cmd_paths():
            try:
                parent = os.path.dirname(p)
                if not p.startswith("/dev/shm") and not os.path.isdir(os.path.dirname(parent)):
                    continue
                os.makedirs(parent, exist_ok=True)
                tmp = p + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    f.write(json_str)
                os.replace(tmp, p)
            except Exception:
                pass

    def poll_radio_state(self) -> Optional[Dict[str, Any]]:
        """
        Czyta ostatni stan radia wysłany przez Lua (co 1s).
        Zwraca dict lub None jeśli brak danych.
        """
        now = time.time()
        for p in self._get_radio_state_paths():
            if os.path.exists(p):
                try:
                    mtime = os.path.getmtime(p)
                    if now - mtime < 3.0:
                        with open(p, "r", encoding="utf-8") as f:
                            return json.loads(f.read().strip())
                except Exception:
                    pass
        return None

    # ─── Czat grupowy i gospodarstwa ─────────────────────────────────────────

    def _get_chat_paths(self, filename: str) -> list:
        paths = []
        if os.path.isdir("/dev/shm"):
            paths.append(f"/dev/shm/{filename}")
        for _, base_dir in self._candidate_fs_dirs():
            paths.append(os.path.join(base_dir, "modSettings", filename))
        return paths

    def send_chat_message(self, scope: str, text: str) -> None:
        """Wysyła wiadomość czatu ('group' lub 'farm') do moda FS przez plik JSON."""
        clean_text = (text or "").replace('"', "'").replace("\n", " ").strip()
        if not clean_text:
            return
        payload = {"scope": scope if scope in ("group", "farm") else "group", "text": clean_text, "ts": time.time()}
        json_str = json.dumps(payload, ensure_ascii=False)
        for p in self._get_chat_paths("maroffb_chat_out.json"):
            try:
                parent = os.path.dirname(p)
                if not p.startswith("/dev/shm") and not os.path.isdir(os.path.dirname(parent)):
                    continue
                os.makedirs(parent, exist_ok=True)
                tmp = p + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    f.write(json_str)
                os.replace(tmp, p)
            except Exception:
                pass

    def poll_chat_messages(self) -> List[Dict[str, Any]]:
        """Odczytuje listę odebranych wiadomości czatu z moda FS."""
        for p in self._get_chat_paths("maroffb_chat_in.json"):
            if os.path.isfile(p):
                try:
                    with open(p, "r", encoding="utf-8") as f:
                        data = json.loads(f.read().strip() or "[]")
                    if isinstance(data, list):
                        return data
                except Exception:
                    pass
        return []

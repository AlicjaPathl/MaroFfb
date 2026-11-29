import os
import json
import time
import socket
from typing import Optional, Tuple, Dict, Any


class FSBridge:
    """
    Mostek komunikacyjny pomiędzy Farming Simulator (FS22/FS25) a aplikacją MaroFFB.
    Odpytuje kanały w kolejności:
    1. Linux RAM Shared Memory (/dev/shm)
    2. Proton / Wine Prefix (dysk Z: lub modSettings)
    3. Gniazdo sieciowe UDP (port 49800)
    """
    def __init__(self, udp_port: int = 49800):
        self.udp_port = udp_port
        self.udp_sock: Optional[socket.socket] = None
        self._init_udp()

        self.telemetry_paths = [
            "/dev/shm/maroffb_telemetry.json",
            "/home/neon/dyski/nvme/SteamLibrary/steamapps/compatdata/1248130/pfx/drive_c/users/steamuser/Documents/My Games/FarmingSimulator2022/modSettings/maroffb_telemetry.json",
            "/home/neon/.local/share/Steam/steamapps/compatdata/2300320/pfx/drive_c/users/steamuser/Documents/My Games/FarmingSimulator2025/modSettings/maroffb_telemetry.json",
        ]

        self.fs22_mod_paths = [
            "/home/neon/Desktop/FS22 Mody/FS22_maroFfb.zip",
            "/home/neon/Desktop/FS22 Mody/FS22_maroFfb",
            "/home/neon/dyski/nvme/SteamLibrary/steamapps/compatdata/1248130/pfx/drive_c/users/steamuser/Documents/My Games/FarmingSimulator2022/mods/FS22_maroFfb.zip",
        ]

        self.fs25_mod_paths = [
            "/home/neon/Desktop/FS25 Mody/FS25_maroFfb.zip",
            "/home/neon/Desktop/FS25 Mody/FS25_maroFfb",
            "/home/neon/.local/share/Steam/steamapps/compatdata/2300320/pfx/drive_c/users/steamuser/Documents/My Games/FarmingSimulator2025/mods/FS25_maroFfb.zip",
        ]

        self.last_receipt_time = 0.0
        self.active_game = None

        self.music_cmd_paths = [
            "/dev/shm/maroffb_music_cmd.json",
            "/home/neon/dyski/nvme/SteamLibrary/steamapps/compatdata/1248130/pfx/drive_c/users/steamuser/Documents/My Games/FarmingSimulator2022/modSettings/maroffb_music_cmd.json",
            "/home/neon/.local/share/Steam/steamapps/compatdata/2300320/pfx/drive_c/users/steamuser/Documents/My Games/FarmingSimulator2025/modSettings/maroffb_music_cmd.json",
        ]

    def broadcast_music(self, track_name: str, yt_url: str, pos_sec: float, is_playing: bool):
        """Wysyła komendę synchronizacji utworu do gry FS (która zbroadcastuje to do wszystkich graczy)."""
        payload = {
            "track": track_name,
            "url": yt_url,
            "pos": pos_sec,
            "playing": is_playing,
            "timestamp": time.time()
        }
        json_str = json.dumps(payload)
        for p in self.music_cmd_paths:
            try:
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "w", encoding="utf-8") as f:
                    f.write(json_str)
            except Exception:
                pass

    def _init_udp(self):
        try:
            self.udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.udp_sock.bind(("127.0.0.1", self.udp_port))
            self.udp_sock.setblocking(False)
        except Exception as e:
            self.udp_sock = None
            print(f"[FSBridge] Port UDP {self.udp_port} niedostępny: {e}")

    def check_installed_mods(self) -> Tuple[bool, bool]:
        """Zwraca (fs22_zainstalowany, fs25_zainstalowany)."""
        fs22 = any(os.path.exists(p) for p in self.fs22_mod_paths)
        fs25 = any(os.path.exists(p) for p in self.fs25_mod_paths)
        return fs22, fs25

    def poll_telemetry(self) -> Tuple[bool, Optional[Dict[str, Any]]]:
        """
        Pobiera najświeższy pakiet telemetrii z gry.
        Zwraca (czy_połączono, dane).
        """
        now = time.time()
        data = None

        # 1. Sprawdzenie pamięci współdzielonej RAM / plików
        for p in self.telemetry_paths:
            if os.path.exists(p):
                try:
                    mtime = os.path.getmtime(p)
                    if now - mtime < 2.0:
                        with open(p, "r", encoding="utf-8") as f:
                            content = f.read().strip()
                        if content:
                            data = json.loads(content)
                            break
                except Exception:
                    pass

        # 2. Sprawdzenie UDP jako fallback
        if not data and self.udp_sock:
            try:
                pkt, _ = self.udp_sock.recvfrom(2048)
                if pkt:
                    data = json.loads(pkt.decode("utf-8"))
            except (BlockingIOError, Exception):
                pass

        if data:
            self.last_receipt_time = now
            game = data.get("game", "FS25")
            if "FS22" in str(data):
                game = "FS22"
            self.active_game = game
            return True, data

        # Timeout po 1.8s braku danych
        if now - self.last_receipt_time > 1.8:
            self.active_game = None
            return False, None

        return False, None

    def close(self):
        if self.udp_sock:
            try:
                self.udp_sock.close()
            except Exception:
                pass
            self.udp_sock = None

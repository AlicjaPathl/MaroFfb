"""
Common Farming Simulator telemetry and radio/chat bridge for both FS22 and FS25.

Supports file-based communication (modSettings/*.json, *.xml and /dev/shm on Linux/Proton)
used by maroFfb.lua, with UDP socket fallback on port 49800.
"""

from typing import Dict, Any, Optional, Tuple, List
import json
import os
import socket
import threading
import time
from xml.sax.saxutils import quoteattr


class FSTelemetryParser:
    """Parses FS telemetry packets into normalized format for FFB engine."""

    @staticmethod
    def parse_packet(raw_data: bytes) -> Optional[Dict[str, Any]]:
        """Parse raw UDP packet into telemetry dict."""
        try:
            data = json.loads(raw_data.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return None

        if not isinstance(data, dict):
            return None

        return {
            "game": data.get("game", "FS25"),
            "speed": float(data.get("speed", 0.0)),
            "rpm": float(data.get("rpm", 0.0)),
            "gear": int(data.get("gear", 0) or 0),
            "physGear": int(data.get("physGear", 0) or 0),
            "splitter": int(data.get("splitter", 0) or 0),
            "mass": float(data.get("mass", 0.0)),
            "slip": float(data.get("slip", 0.0)),
            "steer": float(data.get("steer", 0.0)),
            "channel": data.get("channel", ""),
            "isHost": data.get("isHost", False),
            "musicTrack": data.get("musicTrack", ""),
            "musicUrl": data.get("musicUrl", ""),
            "musicPos": float(data.get("musicPos", 0.0)),
            "musicPlaying": data.get("musicPlaying", False),
            "musicHost": data.get("musicHost", ""),
            "musicSender": data.get("musicSender", ""),
        }


class FSBridge:
    """
    Bridge between Farming Simulator (FS22 / FS25) Lua mod and MaroFFB Studio.

    Polls telemetry, radio state, and chat inbox from:
    1. Linux RAM Shared Memory (/dev/shm)
    2. Native / Proton / Wine modSettings directories
    3. UDP socket fallback (port 49800)

    Writes radio, music, and chat commands as XML files expected by maroFfb.lua.
    """

    def __init__(self, udp_port: int = 49800, command_port: int = 49801):
        self.udp_port = udp_port
        self.command_port = command_port
        self.udp_sock: Optional[socket.socket] = None
        self._command_socket: Optional[socket.socket] = None
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._latest_telemetry: Optional[Dict[str, Any]] = None
        self._lock = threading.Lock()
        self._callbacks = []

        self._init_udp()

        self.telemetry_paths = self._discover_paths("modSettings/maroffb_telemetry.json", "maroffb_telemetry.json")
        self.music_cmd_paths = self._discover_paths("modSettings/maroffb_music_cmd.xml", "maroffb_music_cmd.xml")
        self.radio_cmd_paths = self._discover_paths("modSettings/maroffb_radio_cmd.xml", "maroffb_radio_cmd.xml")
        self.radio_state_paths = self._discover_paths("modSettings/maroffb_radio_state.json", "maroffb_radio_state.json")
        self.chat_out_paths = self._discover_paths("modSettings/maroffb_chat_out.xml", "maroffb_chat_out.xml")
        self.chat_in_paths = self._discover_paths("modSettings/maroffb_chat_in.json", "maroffb_chat_in.json")
        self.fs22_mod_paths, self.fs25_mod_paths = self._discover_mod_paths()

        self.last_receipt_time = 0.0
        self.last_data: Optional[Dict[str, Any]] = None
        self.active_game: Optional[str] = None

    @staticmethod
    def _candidate_fs_dirs() -> List[Tuple[str, str]]:
        """Return list of (game_id, game_user_data_dir) pairs."""
        home = os.path.expanduser("~")
        candidates: List[Tuple[str, str]] = []

        win_docs = os.path.join(home, "Documents", "My Games")
        candidates.append(("FS22", os.path.join(win_docs, "FarmingSimulator2022")))
        candidates.append(("FS25", os.path.join(win_docs, "FarmingSimulator2025")))

        steam_roots = [
            os.path.join(home, ".steam", "steam"),
            os.path.join(home, ".steam", "root"),
            os.path.join(home, ".local", "share", "Steam"),
            os.path.join(home, ".var", "app", "com.valvesoftware.Steam", ".local", "share", "Steam"),
            os.path.join(home, ".var", "app", "com.valvesoftware.Steam", ".steam", "steam"),
        ]
        app_map = [
            ("FS22", "1248130", "FarmingSimulator2022"),
            ("FS25", "2300320", "FarmingSimulator2025"),
        ]
        for root in steam_roots:
            for game, app_id, folder in app_map:
                pfx_dir = os.path.join(
                    root, "steamapps", "compatdata", app_id, "pfx",
                    "drive_c", "users", "steamuser", "Documents", "My Games", folder,
                )
                candidates.append((game, pfx_dir))

        try:
            from connectEngine.discovery import GameDiscovery
            for entry in GameDiscovery().scan():
                if entry.game_dir:
                    candidates.append((entry.game_id, entry.game_dir))
        except Exception:
            pass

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
        fs22_paths: List[str] = []
        fs25_paths: List[str] = []
        for game, base_dir in self._candidate_fs_dirs():
            target = fs22_paths if game == "FS22" else fs25_paths
            mod_name = "FS22_maroFfb" if game == "FS22" else "FS25_maroFfb"
            target.append(os.path.join(base_dir, "mods", f"{mod_name}.zip"))
            target.append(os.path.join(base_dir, "mods", mod_name))
        return list(dict.fromkeys(fs22_paths)), list(dict.fromkeys(fs25_paths))

    def register_game_dir(self, game_id: str, game_dir: str):
        """Register a manually selected game directory for telemetry, radio, chat, and mods."""
        if not game_dir:
            return
        mapping = [
            (self.telemetry_paths, "maroffb_telemetry.json"),
            (self.music_cmd_paths, "maroffb_music_cmd.xml"),
            (self.radio_cmd_paths, "maroffb_radio_cmd.xml"),
            (self.radio_state_paths, "maroffb_radio_state.json"),
            (self.chat_out_paths, "maroffb_chat_out.xml"),
            (self.chat_in_paths, "maroffb_chat_in.json"),
        ]
        for target_list, fname in mapping:
            p = os.path.join(game_dir, "modSettings", fname)
            if p not in target_list:
                target_list.append(p)

        mod_name = "FS22_maroFfb" if game_id == "FS22" else "FS25_maroFfb"
        mod_list = self.fs22_mod_paths if game_id == "FS22" else self.fs25_mod_paths
        for suffix in (f"{mod_name}.zip", mod_name):
            mp = os.path.join(game_dir, "mods", suffix)
            if mp not in mod_list:
                mod_list.append(mp)

    def _init_udp(self):
        if self.udp_port <= 0:
            return
        try:
            self.udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.udp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.udp_sock.bind(("127.0.0.1", self.udp_port))
            self.udp_sock.setblocking(False)
        except Exception as e:
            self.udp_sock = None
            print(f"[FSBridge] UDP port {self.udp_port} unavailable: {e}")

    def start(self):
        """Start background UDP telemetry listener (optional)."""
        if self._running:
            return
        self._command_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._running = True
        self._thread = threading.Thread(target=self._listen_loop, daemon=True)
        self._thread.start()

    def stop(self):
        """Stop background listener and close sockets."""
        self.close()

    def _listen_loop(self):
        parser = FSTelemetryParser()
        while self._running and self.udp_sock:
            try:
                data, _ = self.udp_sock.recvfrom(65536)
                telemetry = parser.parse_packet(data)
                if telemetry:
                    with self._lock:
                        self._latest_telemetry = telemetry
                    for cb in self._callbacks:
                        try:
                            cb(telemetry)
                        except Exception:
                            pass
            except BlockingIOError:
                time.sleep(0.01)
            except Exception:
                if self._running:
                    time.sleep(0.01)

    def get_latest_telemetry(self) -> Optional[Dict[str, Any]]:
        """Get latest telemetry (non-blocking)."""
        with self._lock:
            return self._latest_telemetry.copy() if self._latest_telemetry else None

    def register_callback(self, callback):
        self._callbacks.append(callback)

    def unregister_callback(self, callback):
        if callback in self._callbacks:
            self._callbacks.remove(callback)

    @staticmethod
    def _write_text_safe(path: str, content: str) -> None:
        """Atomically write text/XML/JSON file, falling back to direct write if locked on Windows."""
        try:
            parent = os.path.dirname(path)
            if not path.startswith("/dev/shm"):
                game_root = os.path.dirname(parent)
                if not os.path.isdir(game_root):
                    return
                os.makedirs(parent, exist_ok=True)

            tmp_path = f"{path}.tmp"
            with open(tmp_path, "w", encoding="utf-8") as f:
                f.write(content)

            for attempt in range(3):
                try:
                    os.replace(tmp_path, path)
                    return
                except OSError:
                    if attempt < 2:
                        time.sleep(0.005)

            try:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(content)
            finally:
                if os.path.exists(tmp_path):
                    try:
                        os.remove(tmp_path)
                    except OSError:
                        pass
        except Exception:
            pass

    @staticmethod
    def _build_xml(root_tag: str, attrs: Dict[str, Any]) -> str:
        """Build a single-element XML document with properly escaped attributes."""
        parts = []
        for k, v in attrs.items():
            if isinstance(v, bool):
                val = "true" if v else "false"
            else:
                val = str(v)
            parts.append(f"{k}={quoteattr(val)}")
        return f'<?xml version="1.0" encoding="utf-8" standalone="no"?>\n<{root_tag} {" ".join(parts)} />\n'

    def _read_fresh_json(self, paths: List[str], max_age: float) -> Optional[Any]:
        now = time.time()
        for p in paths:
            if os.path.exists(p):
                try:
                    if now - os.path.getmtime(p) < max_age:
                        with open(p, "r", encoding="utf-8") as f:
                            content = f.read().strip()
                        if content:
                            return json.loads(content)
                except Exception:
                    pass
        return None

    def send_command(self, command: str, **kwargs):
        """Send command to FS mod via UDP (fallback)."""
        if not self._command_socket:
            return
        packet = {"command": command, **kwargs}
        try:
            self._command_socket.sendto(
                json.dumps(packet).encode("utf-8"),
                ("127.0.0.1", self.command_port),
            )
        except Exception:
            pass

    def broadcast_music(
        self,
        track_name: str,
        yt_url: str,
        pos_sec: float,
        is_playing: bool,
        channel: str = "1.00",
        is_host: bool = True,
    ):
        """Send channel & track sync command to FS mod (maroffb_music_cmd.xml)."""
        xml_str = self._build_xml(
            "maroMusicCmd",
            {
                "timestamp": int(time.time() * 1000),
                "channel": channel,
                "track": track_name,
                "url": yt_url,
                "pos": round(float(pos_sec), 2),
                "playing": bool(is_playing),
                "isHost": bool(is_host),
            },
        )
        for p in self.music_cmd_paths:
            self._write_text_safe(p, xml_str)

    def send_radio_command(self, cmd: str, **kwargs):
        """Send radio command ('radio_state', 'ad_start', 'ad_resume') to FS mod (maroffb_radio_cmd.xml)."""
        attrs: Dict[str, Any] = {
            "timestamp": int(time.time() * 1000),
            "cmd": cmd,
        }
        attrs.update(kwargs)
        xml_str = self._build_xml("maroRadioCmd", attrs)
        for p in self.radio_cmd_paths:
            self._write_text_safe(p, xml_str)

    def poll_radio_state(self) -> Optional[Dict[str, Any]]:
        """Read latest radio state written by maroFfb.lua (maroffb_radio_state.json)."""
        data = self._read_fresh_json(self.radio_state_paths, max_age=3.0)
        return data if isinstance(data, dict) else None

    def send_chat_message(self, scope: str, text: str):
        """Send chat message to FS mod (maroffb_chat_out.xml)."""
        xml_str = self._build_xml(
            "maroChatOut",
            {
                "ts": int(time.time() * 1000),
                "scope": scope,
                "text": text,
            },
        )
        for p in self.chat_out_paths:
            self._write_text_safe(p, xml_str)

    def poll_chat_messages(self) -> List[Dict[str, Any]]:
        """Read incoming chat messages from maroFfb.lua (maroffb_chat_in.json)."""
        data = self._read_fresh_json(self.chat_in_paths, max_age=300.0)
        return data if isinstance(data, list) else []

    def poll_telemetry(self) -> Tuple[bool, Optional[Dict[str, Any]]]:
        """Poll telemetry from file/shm or UDP fallback."""
        now = time.time()
        data: Optional[Dict[str, Any]] = None
        source_path: Optional[str] = None

        for p in self.telemetry_paths:
            if os.path.exists(p):
                try:
                    mtime = os.path.getmtime(p)
                    if now - mtime < 2.0:
                        with open(p, "r", encoding="utf-8") as f:
                            content = f.read().strip()
                        if content:
                            parsed = json.loads(content)
                            if isinstance(parsed, dict):
                                data = parsed
                                source_path = p
                                break
                except Exception:
                    pass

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
                    parsed = json.loads(latest_pkt.decode("utf-8"))
                    if isinstance(parsed, dict):
                        data = parsed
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

        if self.last_data is not None and (now - self.last_receipt_time) <= 1.8:
            return True, self.last_data

        self.active_game = None
        self.last_data = None
        return False, None

    def check_connection(self) -> str:
        """Check connection state."""
        ok, _ = self.poll_telemetry()
        return "connected" if ok else "waiting"

    def check_installed_mods(self) -> Tuple[bool, bool]:
        """Check if FS22 and FS25 mods are installed."""
        fs22_ok = any(os.path.exists(p) for p in self.fs22_mod_paths)
        fs25_ok = any(os.path.exists(p) for p in self.fs25_mod_paths)
        if fs22_ok or fs25_ok:
            return fs22_ok, fs25_ok

        try:
            from connectEngine.discovery import GameDiscovery
            for entry in GameDiscovery().scan():
                mod_path = os.path.join(entry.mods_dir, entry.mod_zip_name)
                if entry.game_id == "FS22" and os.path.exists(mod_path):
                    fs22_ok = True
                elif entry.game_id == "FS25" and os.path.exists(mod_path):
                    fs25_ok = True
        except Exception:
            pass
        return fs22_ok, fs25_ok

    def close(self):
        """Close open UDP sockets and stop background thread."""
        self._running = False
        if self.udp_sock:
            try:
                self.udp_sock.close()
            except Exception:
                pass
            self.udp_sock = None
        if self._command_socket:
            try:
                self._command_socket.close()
            except Exception:
                pass
            self._command_socket = None


__all__ = ["FSTelemetryParser", "FSBridge"]

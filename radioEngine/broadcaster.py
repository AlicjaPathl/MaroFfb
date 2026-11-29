"""
RadioBroadcaster — odpowiada za cykliczne wysyłanie stanu muzyki z hosta do FS.

Sprawdza połączenie z modem FS, pobiera stan odtwarzania z RadioSlot
i wysyła dane do FSBridge.broadcast_music().
"""
from typing import Optional, Callable

from radioEngine.engine import RadioSlot


class RadioBroadcaster:
    """
    Broadcaster łączy RadioSlot (przeglądarkę YT) z FSBridge.
    Wywoływany cyklicznie przez timer w GUI (co ~1s).
    """

    # Stany połączenia
    STATE_DISCONNECTED = "disconnected"
    STATE_NO_MOD = "no_mod"
    STATE_WAITING = "waiting"
    STATE_CONNECTED = "connected"
    STATE_BROADCASTING = "broadcasting"

    def __init__(self, fs_bridge):
        self.fs_bridge = fs_bridge
        self.connection_state: str = self.STATE_DISCONNECTED
        self.last_track: str = ""
        self.last_url: str = ""
        self.last_pos: float = 0.0
        self.last_playing: bool = False

    def check_connection(self) -> str:
        """
        Sprawdza stan połączenia z modem FS.
        Zwraca jeden z STATE_* stałych.
        """
        fs22_ok, fs25_ok = self.fs_bridge.check_installed_mods()
        if not (fs22_ok or fs25_ok):
            self.connection_state = self.STATE_NO_MOD
            return self.connection_state

        connected, data = self.fs_bridge.poll_telemetry()
        if connected and data:
            self.connection_state = self.STATE_CONNECTED
        else:
            self.connection_state = self.STATE_WAITING
        return self.connection_state

    def broadcast_tick(self, slot: Optional[RadioSlot], channel: str,
                       on_status: Optional[Callable] = None):
        """
        Wykonuje jeden cykl broadcastu:
        1. Sprawdza połączenie z FS
        2. Pobiera stan odtwarzania z przeglądarki
        3. Wysyła dane do FS

        on_status(state_str, track, pos, playing) — callback do aktualizacji UI
        """
        if slot is None or not slot.is_hosting:
            return

        conn = self.check_connection()
        if conn == self.STATE_NO_MOD:
            if on_status:
                on_status(conn, "", 0.0, False)
            return

        def _on_playback(state: dict):
            title = str(state.get("title", ""))
            url = str(state.get("url", ""))
            pos = float(state.get("pos", 0.0))
            playing = bool(state.get("playing", False))

            self.last_track = title
            self.last_url = url
            self.last_pos = pos
            self.last_playing = playing

            if url.startswith("http"):
                self.fs_bridge.broadcast_music(
                    title, url, pos, playing,
                    channel=channel, is_host=True
                )
                self.connection_state = self.STATE_BROADCASTING
            else:
                self.connection_state = conn

            if on_status:
                on_status(self.connection_state, title, pos, playing)

        slot.get_playback_state(_on_playback)

    def send_channel_announce(self, channel: str, is_host: bool):
        """Wysyła ogłoszenie kanału (zmiana kanału / roli)."""
        self.fs_bridge.broadcast_music(
            "", "", 0, False, channel=channel, is_host=is_host
        )

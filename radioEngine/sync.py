"""
radioEngine/sync.py
Protokół synchronizacji P2P MaroRadio.

Odpowiada za:
- Stan radia (URL, pozycja w ms, playing, kanał, host)
- Obliczanie offsetu czasowego na podstawie ping
- Pauzy reklamowe — koordynacja RESUME z dokładnym timestampem
- Enkodowanie/dekodowanie pakietów JSON do UDP port 49801
"""
import time
import json
import threading
import socket
from typing import Optional, Callable, Dict, Any


# ─── Typy pakietów ─────────────────────────────────────────────────────────────
PKT_RADIO_STATE   = "radio_state"    # host→Lua: stan odtwarzania (URL, pos_ms, playing)
PKT_RADIO_SYNC    = "radio_sync"     # Lua→ffbGui (klient): zsynchronizowany stan od hosta
PKT_AD_START      = "ad_start"       # klient→Lua: reklama się zaczęła
PKT_AD_PAUSE      = "ad_pause"       # Lua→wszyscy: pauzujcie (reklama u gracza X)
PKT_AD_RESUME     = "ad_resume"      # host→Lua: wznowienie po reklamie (z ms timestampem)
PKT_PING_REQ      = "ping_req"       # ffbGui→Lua: pomiar opóźnienia
PKT_PING_ACK      = "ping_ack"       # Lua→ffbGui: odpowiedź pingu z g_time (ms)
PKT_HOST_QUERY    = "host_query"     # klient pyta: czy ktoś hostuje na kanale X?
PKT_HOST_ANNOUNCE = "host_announce"  # host odpowiada: tak, hostuje, oto URL i pos


RADIO_UDP_PORT = 49801          # osobny port od telemetrii (49800)
RADIO_CMD_PORT = 49801          # Lua czyta komendy z GUI na tym samym porcie
MAX_PKT_SIZE   = 65535


class RadioPacket:
    """Pomocnicza klasa do tworzenia i parsowania pakietów JSON."""

    @staticmethod
    def encode(pkt_type: str, **kwargs) -> bytes:
        payload = {"type": pkt_type, "ts": time.time(), **kwargs}
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

    @staticmethod
    def decode(raw: bytes) -> Optional[Dict[str, Any]]:
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:
            return None


class RadioSyncState:
    """
    Lokalny stan synchronizacji radia (na każdym komputerze).
    Przechowuje ostatni znany stan odtwarzania i oblicza bieżącą pozycję.
    """

    def __init__(self):
        self.channel: str = "1.00"
        self.url: str = ""
        self.track_name: str = ""
        self.host_name: str = ""

        self.pos_ms: float = 0.0           # pozycja w momencie ostatniego sync
        self.sync_wall_time: float = 0.0   # czas systemowy (time.time()) ostatniego sync
        self.is_playing: bool = False

        # Reklama
        self.ad_active: bool = False
        self.ad_by: str = ""
        self.ad_resume_at: float = 0.0     # time.time() kiedy wznawiamy

        # Ping offset (ms) — ile ms dodać do pos_ms żeby wyrównać opóźnienie sieci
        self.ping_offset_ms: float = 0.0

        self._lock = threading.Lock()

    def update_from_sync(self, url: str, track_name: str, pos_ms: float,
                         is_playing: bool, host_name: str, channel: str):
        with self._lock:
            self.url = url
            self.track_name = track_name
            self.pos_ms = pos_ms + self.ping_offset_ms
            self.sync_wall_time = time.time()
            self.is_playing = is_playing
            self.host_name = host_name
            self.channel = channel

    def get_current_pos_ms(self) -> float:
        """Szacuje bieżącą pozycję uwzględniając czas od ostatniego sync."""
        with self._lock:
            if not self.is_playing or self.sync_wall_time == 0:
                return self.pos_ms
            elapsed = (time.time() - self.sync_wall_time) * 1000.0
            return self.pos_ms + elapsed

    def apply_ad_pause(self, by: str, resume_at_wall: float):
        with self._lock:
            self.ad_active = True
            self.ad_by = by
            self.ad_resume_at = resume_at_wall
            self.is_playing = False

    def apply_ad_resume(self, resume_pos_ms: float, resume_wall_time: float):
        with self._lock:
            self.ad_active = False
            self.pos_ms = resume_pos_ms
            self.sync_wall_time = resume_wall_time
            self.is_playing = True


class RadioUDPServer:
    """
    Serwer UDP nasłuchujący na porcie 49801.
    ffbGui.py używa tego do odbierania synchronizacji i komend z Lua moda.

    Każdy pakiet to JSON z polem 'type'.
    """

    def __init__(self, state: RadioSyncState, port: int = RADIO_UDP_PORT):
        self.state = state
        self.port = port
        self._sock: Optional[socket.socket] = None
        self._running = False
        self._thread: Optional[threading.Thread] = None

        # Callbacki wywoływane na głównym wątku przez kolejkę
        self._callbacks: Dict[str, Callable] = {}

    def on(self, pkt_type: str, callback: Callable):
        """Rejestruje callback dla danego typu pakietu."""
        self._callbacks[pkt_type] = callback

    def start(self):
        try:
            self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._sock.bind(("127.0.0.1", self.port))
            self._sock.settimeout(0.5)
            self._running = True
            self._thread = threading.Thread(target=self._loop, daemon=True, name="MaroRadioUDP")
            self._thread.start()
        except Exception as e:
            print(f"[RadioUDP] Błąd startu na porcie {self.port}: {e}")

    def stop(self):
        self._running = False
        if self._sock:
            try:
                self._sock.close()
            except Exception:
                pass

    def send(self, pkt_type: str, host: str = "127.0.0.1", **kwargs):
        """Wysyła pakiet UDP do moda FS (lub do localhost jeśli Lua czyta z tego portu)."""
        if self._sock is None:
            return
        try:
            data = RadioPacket.encode(pkt_type, **kwargs)
            self._sock.sendto(data, (host, self.port))
        except Exception as e:
            print(f"[RadioUDP] Błąd wysyłania {pkt_type}: {e}")

    def _loop(self):
        while self._running:
            try:
                raw, addr = self._sock.recvfrom(MAX_PKT_SIZE)
                pkt = RadioPacket.decode(raw)
                if pkt is None:
                    continue
                self._dispatch(pkt, addr)
            except socket.timeout:
                continue
            except Exception:
                continue

    def _dispatch(self, pkt: Dict[str, Any], addr):
        pkt_type = pkt.get("type", "")

        # Automatyczna aktualizacja stanu
        if pkt_type == PKT_RADIO_SYNC:
            self.state.update_from_sync(
                url=pkt.get("url", ""),
                track_name=pkt.get("track", ""),
                pos_ms=float(pkt.get("pos_ms", 0.0)),
                is_playing=bool(pkt.get("playing", False)),
                host_name=pkt.get("host", ""),
                channel=pkt.get("channel", "1.00"),
            )
        elif pkt_type == PKT_AD_PAUSE:
            resume_in_ms = float(pkt.get("duration_ms", 30000))
            resume_at = time.time() + resume_in_ms / 1000.0
            self.state.apply_ad_pause(pkt.get("by", "?"), resume_at)
        elif pkt_type == PKT_AD_RESUME:
            self.state.apply_ad_resume(
                resume_pos_ms=float(pkt.get("pos_ms", 0.0)),
                resume_wall_time=time.time(),
            )
        elif pkt_type == PKT_PING_ACK:
            # Oblicz ping i zapisz offset
            sent_ts = float(pkt.get("sent_ts", 0.0))
            if sent_ts > 0:
                rtt_ms = (time.time() - sent_ts) * 1000.0
                self.state.ping_offset_ms = rtt_ms / 2.0

        # Wywołaj zarejestrowany callback
        cb = self._callbacks.get(pkt_type)
        if cb:
            try:
                cb(pkt, addr)
            except Exception as e:
                print(f"[RadioUDP] Callback error dla {pkt_type}: {e}")


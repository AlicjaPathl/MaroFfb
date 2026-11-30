"""
connectEngine/protocol.py — Jednolity standard komunikacji MaroFFB v2.

Definiuje:
  - Wersję protokołu (PROTOCOL_VERSION)
  - Strukturę pakietu telemetrii (TelemetryPacket)
  - Strukturę pakietu komendy muzyki (MusicCmdPacket)
  - MaroProtocol — walidacja i (de)serializacja obu typów

Zasady standardu:
  * JSON UTF-8, jeden obiekt na plik / pakiet UDP
  * Każdy pakiet ma pole "proto": PROTOCOL_VERSION
  * Każdy pakiet ma pole "type": "telemetry" | "music_cmd"
  * Każdy pakiet ma pole "ts": float (Unix timestamp)
  * Nieznane pola są ignorowane (forward-compatible)
  * Brakujące opcjonalne pola → wartości domyślne poniżej
"""

import json
import time
from dataclasses import dataclass, asdict, field
from typing import Optional, Dict, Any

# ── Wersja protokołu ─────────────────────────────────────────────────────────
PROTOCOL_VERSION = 2


# ── Struktury pakietów ────────────────────────────────────────────────────────

@dataclass
class TelemetryPacket:
    """Pakiet telemetrii wysyłany przez mod FS → aplikację."""
    # Wymagane meta
    proto: int = PROTOCOL_VERSION
    type: str = "telemetry"
    ts: float = field(default_factory=time.time)

    # Dane pojazdu
    game: str = "FS25"          # "FS22" | "FS25"
    speed: float = 0.0          # km/h
    rpm: float = 0.0
    gear: int = 0               # bieg wyświetlany (z reverserem)
    physGear: int = 0           # fizyczna pozycja skrzyni
    splitter: int = 0           # zakres splittera
    mass: float = 0.0           # tony
    slip: float = 0.0           # 0.0–1.0
    steer: float = 0.0          # -1.0 … +1.0

    # Radio / muzyka (opcjonalne)
    channel: str = ""
    isHost: bool = False
    musicTrack: str = ""
    musicUrl: str = ""
    musicPos: float = 0.0
    musicPlaying: bool = False
    musicHost: str = ""
    musicSender: str = ""

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "TelemetryPacket":
        known = {f for f in cls.__dataclass_fields__}
        filtered = {k: v for k, v in d.items() if k in known}
        return cls(**filtered)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False)


@dataclass
class MusicCmdPacket:
    """Pakiet komendy muzyki wysyłany przez aplikację → mod FS."""
    # Wymagane meta
    proto: int = PROTOCOL_VERSION
    type: str = "music_cmd"
    ts: float = field(default_factory=time.time)

    # Kanał
    channel: str = "1.00"
    isHost: bool = True

    # Utwór
    track: str = ""
    url: str = ""
    pos: float = 0.0
    playing: bool = False

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "MusicCmdPacket":
        known = {f for f in cls.__dataclass_fields__}
        filtered = {k: v for k, v in d.items() if k in known}
        return cls(**filtered)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False)


# ── Walidator / fabryka ───────────────────────────────────────────────────────

class MaroProtocol:
    """
    Centralny punkt serializacji i walidacji pakietów MaroFFB.

    Użycie:
        proto = MaroProtocol()
        pkt = proto.parse(json_str)   # → TelemetryPacket | MusicCmdPacket | None
        json_str = proto.encode(pkt)  # → str
    """

    VERSION = PROTOCOL_VERSION

    def parse(self, raw: str) -> Optional[object]:
        """
        Deserializuje JSON → TelemetryPacket lub MusicCmdPacket.
        Zwraca None przy błędzie lub nieznanym typie.
        """
        try:
            d = json.loads(raw)
        except (json.JSONDecodeError, ValueError):
            return None

        if not isinstance(d, dict):
            return None

        ptype = d.get("type", "")
        if ptype == "telemetry":
            return TelemetryPacket.from_dict(d)
        if ptype == "music_cmd":
            return MusicCmdPacket.from_dict(d)
        # Legackie pakiety (proto v1) bez pola "type" — próbuj jako telemetria
        if "speed" in d or "rpm" in d:
            d["type"] = "telemetry"
            d.setdefault("proto", 1)
            return TelemetryPacket.from_dict(d)
        return None

    def encode(self, pkt) -> str:
        """Serializuje pakiet → JSON string."""
        if hasattr(pkt, "to_json"):
            return pkt.to_json()
        return json.dumps(pkt, ensure_ascii=False)

    def make_telemetry(self, **kwargs) -> TelemetryPacket:
        return TelemetryPacket(**kwargs)

    def make_music_cmd(self, **kwargs) -> MusicCmdPacket:
        return MusicCmdPacket(**kwargs)

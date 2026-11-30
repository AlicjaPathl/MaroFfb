"""BeamNG.drive OutGauge and OutSim UDP Telemetry Adapter."""

from __future__ import annotations

import struct
from typing import Optional, List, Dict, Any
from .base import AbstractGameAdapter, GameTelemetryFrame


class BeamNGAdapter(AbstractGameAdapter):
    """Telemetry adapter foundation for BeamNG.drive OutGauge/OutSim protocols."""

    # OutGauge packet struct format: 4s I f f f f f f f I I I I 16s 16s i
    OUTGAUGE_FORMAT = "I4sfffffffIIII16s16si"

    def __init__(self, game_id: str = "beamng"):
        super().__init__(game_id=game_id, display_name="BeamNG.drive (Soft-Body Physics)")
        self._last_frame: Optional[GameTelemetryFrame] = None

    def connect(self) -> bool:
        self.is_connected = True
        return True

    def disconnect(self) -> None:
        self.is_connected = False

    def ingest_outgauge_bytes(self, raw_bytes: bytes) -> Optional[GameTelemetryFrame]:
        """Unpacks binary OutGauge UDP packet from BeamNG."""
        if len(raw_bytes) < 64:
            return None
        try:
            # Unpack first parameters: time, car, flags, gear, speed, rpm, turbo, engTemp, fuel, oilPressure, oilTemp, dashLights, showLights, throttle, brake, clutch
            time_ms, car, flags, gear, speed_ms, rpm, turbo, eng_temp, fuel, oil_press, oil_temp, dash_lights, show_lights, throttle, brake, clutch = struct.unpack_from(
                "I4sfffffffIIIIfff", raw_bytes
            )
            speed_kmh = speed_ms * 3.6
            frame = GameTelemetryFrame(
                speed_kmh=speed_kmh,
                engine_rpm=rpm,
                gear=int(gear),
                throttle_pedal=throttle,
                brake_pedal=brake,
                clutch_pedal=clutch,
                surface_id="dirt_trail",
                raw_extra={"turbo_boost": turbo, "damage_flags": flags},
            )
            self._last_frame = frame
            return frame
        except Exception:
            return None

    def poll_telemetry(self) -> Optional[GameTelemetryFrame]:
        return self._last_frame

    def get_supported_effects(self) -> List[str]:
        return [
            "soft_body_chassis_flex",
            "tie_rod_damage_pull",
            "differential_lock_binding",
            "extreme_terrain_rut_climb",
            "tire_blowout_violent_shake",
            "engine_stall_judder",
        ]

"""Farming Simulator 22 & 25 Telemetry Bridge Adapter."""

from __future__ import annotations

from typing import Optional, List, Dict, Any
from .base import AbstractGameAdapter, GameTelemetryFrame


class FarmingSimulatorAdapter(AbstractGameAdapter):
    """Adapter for FS22 & FS25 Lua bridge over UDP/TCP."""

    def __init__(self, game_id: str = "fs22"):
        super().__init__(game_id=game_id, display_name=f"Farming Simulator ({game_id.upper()})")
        self._last_frame: Optional[GameTelemetryFrame] = None

    def connect(self) -> bool:
        self.is_connected = True
        return True

    def disconnect(self) -> None:
        self.is_connected = False

    def ingest_raw_packet(self, data: Dict[str, Any]) -> GameTelemetryFrame:
        """Translates raw UDP dictionary from FS Lua bridge into standardized GameTelemetryFrame."""
        speed = float(data.get("speed", data.get("speedKmh", 0.0)))
        rpm = float(data.get("rpm", data.get("motorRpm", 800.0)))
        gear = int(data.get("gear", 1))
        steer = float(data.get("steer", data.get("steering", 0.0)))

        slip_fl = float(data.get("slip_fl", data.get("slip", 0.0)))
        slip_fr = float(data.get("slip_fr", data.get("slip", 0.0)))
        slip_rl = float(data.get("slip_rl", 0.0))
        slip_rr = float(data.get("slip_rr", 0.0))

        surface = str(data.get("surface", data.get("groundType", "asphalt")))

        frame = GameTelemetryFrame(
            speed_kmh=speed,
            engine_rpm=rpm,
            gear=gear,
            steer_norm=steer,
            steer_angle_deg=steer * 450.0,
            accel_longitudinal_g=float(data.get("accel", 0.0)) / 9.81,
            accel_lateral_g=float(data.get("accel_lat", 0.0)) / 9.81,
            yaw_rate_rad_s=float(data.get("yaw_rate", 0.0)),
            wheel_slip_ratios=(slip_fl, slip_fr, slip_rl, slip_rr),
            surface_id=surface,
            collision_impulse_n=float(data.get("collision", 0.0)),
            raw_extra=data,
        )
        self._last_frame = frame
        return frame

    def poll_telemetry(self) -> Optional[GameTelemetryFrame]:
        return self._last_frame

    def get_supported_effects(self) -> List[str]:
        return [
            "engine_vibration",
            "ground_surface_bump",
            "soil_viscous_drag",
            "wheel_slip_loss",
            "gear_shift_kick",
            "implement_load_drag",
            "pto_whirl",
        ]

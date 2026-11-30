"""Euro Truck Simulator 2 and American Truck Simulator Telemetry Adapter."""

from __future__ import annotations

from typing import Optional, List, Dict, Any
from .base import AbstractGameAdapter, GameTelemetryFrame


class EuroTruckSimulatorAdapter(AbstractGameAdapter):
    """Telemetry adapter foundation for SCS Software games (ETS2 / ATS)."""

    def __init__(self, game_id: str = "ets2"):
        super().__init__(game_id=game_id, display_name="Euro Truck Simulator 2 / ATS")
        self._last_frame: Optional[GameTelemetryFrame] = None

    def connect(self) -> bool:
        # Foundation ready for SCS SDK shared memory / Telemetry Server DLL
        self.is_connected = True
        return True

    def disconnect(self) -> None:
        self.is_connected = False

    def ingest_scs_packet(self, scs_data: Dict[str, Any]) -> GameTelemetryFrame:
        """Parses SCS Telemetry SDK payload."""
        speed_ms = float(scs_data.get("truckSpeed", 0.0))
        speed_kmh = speed_ms * 3.6
        rpm = float(scs_data.get("engineRpm", 650.0))
        gear = int(scs_data.get("gear", 1))
        steer = float(scs_data.get("steering", 0.0))

        # Air brake pressure and retarder
        retarder_level = int(scs_data.get("retarderStep", 0))
        retarder_rumble = 0.25 * retarder_level

        frame = GameTelemetryFrame(
            speed_kmh=speed_kmh,
            engine_rpm=rpm,
            gear=gear,
            steer_norm=steer,
            steer_angle_deg=steer * 900.0,
            accel_lateral_g=float(scs_data.get("accelerationX", 0.0)) / 9.81,
            accel_longitudinal_g=float(scs_data.get("accelerationZ", 0.0)) / 9.81,
            surface_id="asphalt_highway",
            raw_extra={
                "retarder_rumble": retarder_rumble,
                "trailer_mass": float(scs_data.get("trailerMass", 0.0)),
                "air_pressure": float(scs_data.get("airPressure", 10.0)),
            },
        )
        self._last_frame = frame
        return frame

    def poll_telemetry(self) -> Optional[GameTelemetryFrame]:
        return self._last_frame

    def get_supported_effects(self) -> List[str]:
        return [
            "heavy_truck_caster_centering",
            "pneumatic_trail_falloff",
            "retarder_powertrain_rumble",
            "air_shifter_kick_impulse",
            "trailer_fifth_wheel_articulation",
            "rumble_strip_highway",
        ]

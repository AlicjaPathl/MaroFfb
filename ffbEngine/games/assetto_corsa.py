"""Assetto Corsa and Assetto Corsa Competizione Telemetry Adapter."""

from __future__ import annotations

from typing import Optional, List, Dict, Any
from .base import AbstractGameAdapter, GameTelemetryFrame


class AssettoCorsaAdapter(AbstractGameAdapter):
    """Telemetry adapter foundation for Kunos Simulazioni Assetto Corsa / ACC."""

    def __init__(self, game_id: str = "ac"):
        super().__init__(game_id=game_id, display_name="Assetto Corsa / ACC")
        self._last_frame: Optional[GameTelemetryFrame] = None

    def connect(self) -> bool:
        # Foundation ready for acpmf_physics memory mapped file
        self.is_connected = True
        return True

    def disconnect(self) -> None:
        self.is_connected = False

    def ingest_acpmf_physics(self, phys_data: Dict[str, Any]) -> GameTelemetryFrame:
        """Parses Assetto Corsa Physics telemetry packet."""
        speed_kmh = float(phys_data.get("speed_kmh", 0.0))
        rpm = float(phys_data.get("rpm", 1000.0))
        gear = int(phys_data.get("gear", 1)) - 1  # In AC, 0 is reverse, 1 is neutral, 2 is gear 1
        steer = float(phys_data.get("steer_angle", 0.0))

        slip_fl = float(phys_data.get("wheel_slip_0", 0.0))
        slip_fr = float(phys_data.get("wheel_slip_1", 0.0))
        slip_rl = float(phys_data.get("wheel_slip_2", 0.0))
        slip_rr = float(phys_data.get("wheel_slip_3", 0.0))

        frame = GameTelemetryFrame(
            speed_kmh=speed_kmh,
            engine_rpm=rpm,
            gear=max(0, gear),
            steer_norm=steer,
            steer_angle_deg=steer * 450.0,
            accel_lateral_g=float(phys_data.get("acc_g_x", 0.0)),
            accel_longitudinal_g=float(phys_data.get("acc_g_z", 0.0)),
            accel_vertical_g=float(phys_data.get("acc_g_y", 1.0)),
            wheel_slip_ratios=(slip_fl, slip_fr, slip_rl, slip_rr),
            surface_id="asphalt_circuit",
            raw_extra={
                "downforce_n": float(phys_data.get("aero_downforce", 0.0)),
                "kerb_vibration": float(phys_data.get("kerb_vibration", 0.0)),
                "abs_active": bool(phys_data.get("abs_active", False)),
            },
        )
        self._last_frame = frame
        return frame

    def poll_telemetry(self) -> Optional[GameTelemetryFrame]:
        return self._last_frame

    def get_supported_effects(self) -> List[str]:
        return [
            "pacejka_slip_angle_mz",
            "aerodynamic_downforce_stiffening",
            "curb_kerb_high_frequency_pulse",
            "abs_brake_chatter",
            "tire_flat_spot_resonance",
            "suspension_bottoming_bumpstop",
        ]

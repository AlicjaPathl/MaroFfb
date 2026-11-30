"""Configuration dataclasses for Force Feedback physics synthesis."""

from dataclasses import dataclass, field
from typing import Dict, Any


@dataclass
class FFBConfig:
    """User-configurable parameters and gains for FFB force synthesis."""
    overall_gain: float = 1.0
    engine_vibration_gain: float = 1.0
    centering_gain: float = 1.0
    damper_gain: float = 1.0
    terrain_gain: float = 1.0

    # Deadzone & minimum force compensation
    deadzone: float = 0.025
    min_force: float = 0.0

    # Steering limits (degrees, 0 = disabled)
    max_angle_deg: float = 900.0
    soft_lock_enabled: bool = False

    # Max clamp
    max_force: int = 32767

    # 1.6 - 1.8 Nm steering wheel optimization profile
    wheel_peak_torque_nm: float = 1.8
    low_torque_boost_enabled: bool = True
    low_torque_boost_factor: float = 1.45
    min_force_boost: float = 1400.0  # Wzmocnienie małych sił dla kierownic 1.6–1.8 Nm

    # Active .ql surface and vehicle
    active_ql_surface: str = "asphalt_highway"
    active_ql_vehicle: str = "fendt_724_vario"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "overall_gain": self.overall_gain,
            "engine_vibration_gain": self.engine_vibration_gain,
            "centering_gain": self.centering_gain,
            "damper_gain": self.damper_gain,
            "terrain_gain": self.terrain_gain,
            "deadzone": self.deadzone,
            "min_force": self.min_force,
            "max_angle_deg": self.max_angle_deg,
            "soft_lock_enabled": self.soft_lock_enabled,
            "max_force": self.max_force,
            "wheel_peak_torque_nm": self.wheel_peak_torque_nm,
            "low_torque_boost_enabled": self.low_torque_boost_enabled,
            "low_torque_boost_factor": self.low_torque_boost_factor,
            "min_force_boost": self.min_force_boost,
            "active_ql_surface": self.active_ql_surface,
            "active_ql_vehicle": self.active_ql_vehicle,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "FFBConfig":
        return cls(
            overall_gain=float(data.get("overall_gain", 1.0)),
            engine_vibration_gain=float(data.get("engine_vibration_gain", 1.0)),
            centering_gain=float(data.get("centering_gain", 1.0)),
            damper_gain=float(data.get("damper_gain", 1.0)),
            terrain_gain=float(data.get("terrain_gain", 1.0)),
            deadzone=float(data.get("deadzone", 0.025)),
            min_force=float(data.get("min_force", 0.0)),
            max_angle_deg=float(data.get("max_angle_deg", 900.0)),
            soft_lock_enabled=bool(data.get("soft_lock_enabled", False)),
            max_force=int(data.get("max_force", 32767)),
            wheel_peak_torque_nm=float(data.get("wheel_peak_torque_nm", 1.8)),
            low_torque_boost_enabled=bool(data.get("low_torque_boost_enabled", True)),
            low_torque_boost_factor=float(data.get("low_torque_boost_factor", 1.45)),
            min_force_boost=float(data.get("min_force_boost", 1400.0)),
            active_ql_surface=str(data.get("active_ql_surface", "asphalt_highway")),
            active_ql_vehicle=str(data.get("active_ql_vehicle", "fendt_724_vario")),
        )

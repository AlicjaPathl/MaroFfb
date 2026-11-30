"""Abstract game adapter and unified telemetry frame definitions."""

from __future__ import annotations

import abc
from dataclasses import dataclass, field
from typing import Dict, Any, Optional, List, Tuple


@dataclass
class GameTelemetryFrame:
    """Standardized, normalized telemetry packet passed to ffbEngine.compute()."""
    # Core kinematics
    speed_kmh: float = 0.0
    engine_rpm: float = 800.0
    gear: int = 1
    steer_norm: float = 0.0  # -1.0 (full left) to +1.0 (full right)
    steer_angle_deg: float = 0.0

    # Accelerations & G-forces
    accel_lateral_g: float = 0.0
    accel_longitudinal_g: float = 0.0
    accel_vertical_g: float = 1.0
    yaw_rate_rad_s: float = 0.0

    # Wheels & traction (FL, FR, RL, RR)
    wheel_slip_ratios: Tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
    wheel_angular_vel_rad_s: Tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
    suspension_deflection_m: Tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
    tire_load_n: Tuple[float, float, float, float] = (5000.0, 5000.0, 5000.0, 5000.0)

    # Surface & environment
    surface_id: str = "asphalt"
    water_or_mud_depth_m: float = 0.0

    # Powertrain & collisions
    is_engine_running: bool = True
    clutch_pedal: float = 0.0
    throttle_pedal: float = 0.0
    brake_pedal: float = 0.0
    handbrake: bool = False
    collision_impulse_n: float = 0.0

    # Raw game-specific extension dictionary
    raw_extra: Dict[str, Any] = field(default_factory=dict)

    @property
    def avg_front_slip(self) -> float:
        return (self.wheel_slip_ratios[0] + self.wheel_slip_ratios[1]) * 0.5

    @property
    def avg_rear_slip(self) -> float:
        return (self.wheel_slip_ratios[2] + self.wheel_slip_ratios[3]) * 0.5

    def to_physics_dict(self) -> Dict[str, Any]:
        """Converts to backward-compatible dictionary for physics engine."""
        return {
            "speed": self.speed_kmh,
            "rpm": self.engine_rpm,
            "gear": self.gear,
            "steer": self.steer_norm,
            "slip": self.avg_front_slip,
            "slip_fl": self.wheel_slip_ratios[0],
            "slip_fr": self.wheel_slip_ratios[1],
            "slip_rl": self.wheel_slip_ratios[2],
            "slip_rr": self.wheel_slip_ratios[3],
            "accel": self.accel_longitudinal_g * 9.81,
            "accel_lat": self.accel_lateral_g * 9.81,
            "yaw_rate": self.yaw_rate_rad_s,
            "surface_id": self.surface_id,
            "collision": self.collision_impulse_n,
            "is_engine_running": self.is_engine_running,
        }


class AbstractGameAdapter(abc.ABC):
    """Base class for game telemetry ingestion and FFB feature negotiation."""

    def __init__(self, game_id: str, display_name: str):
        self.game_id = game_id
        self.display_name = display_name
        self.is_connected = False

    @abc.abstractmethod
    def connect(self) -> bool:
        """Establishes connection to the game (socket, pipe, shared memory)."""
        pass

    @abc.abstractmethod
    def disconnect(self) -> None:
        """Closes telemetry channels."""
        pass

    @abc.abstractmethod
    def poll_telemetry(self) -> Optional[GameTelemetryFrame]:
        """Polls the latest telemetry frame from the game."""
        pass

    @abc.abstractmethod
    def get_supported_effects(self) -> List[str]:
        """Returns list of native or synthetic effects supported for this game."""
        pass

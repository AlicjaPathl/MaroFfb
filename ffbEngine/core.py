"""Game-independent Force Feedback physics engine.

Works with any game (FS22, FS25, ETS2, ATS, etc.) and any OS (Windows DirectInput8, Linux evdev).
Modular architecture composed of:
  - physics: kinematics, steering geometry, tire model
  - effects: engine vibration, centering, damper, gear shift, slip, collision
  - terrain: surface registry (asphalt, field, grass, gravel, mud)
  - filters: low-pass smoothing, deadzone, soft-lock
"""

import math
from typing import Dict, Any, Optional

from .terrain import TerrainRegistry
from .config import FFBConfig
from .physics.kinematics import VehicleKinematics
from .physics.tire_model import TireModel
from .effects.engine import EngineVibrationEffect
from .effects.damper import DamperEffect
from .effects.centering import CenteringEffect
from .effects.shift import GearShiftEffect
from .effects.slip import WheelSlipEffect
from .effects.collision import CollisionImpactEffect
from .filters.low_pass import LowPassFilter
from .filters.soft_lock import SoftLockFilter


class FFBPhysicsEngine:
    """Game-independent Force Feedback physics synthesis engine."""

    def __init__(self, config: Optional[FFBConfig] = None):
        self.config = config or FFBConfig()
        self.terrain_registry = TerrainRegistry()
        self.active_terrain_key = "asphalt"
        self.sim_step = 0.0

        # Subsystems
        self.kinematics = VehicleKinematics()
        self.tire_model = TireModel()
        self.engine_effect = EngineVibrationEffect(gain=self.config.engine_vibration_gain)
        self.damper_effect = DamperEffect(gain=self.config.damper_gain)
        self.centering_effect = CenteringEffect(gain=self.config.centering_gain, deadzone=self.config.deadzone)
        self.shift_effect = GearShiftEffect(gain=1.0)
        self.slip_effect = WheelSlipEffect(gain=1.0)
        self.collision_effect = CollisionImpactEffect(gain=1.0)

        self.low_pass = LowPassFilter(time_constant=0.035)
        self.soft_lock = SoftLockFilter(
            max_angle_deg=self.config.max_angle_deg,
            enabled=self.config.soft_lock_enabled
        )

        self._last_breakdown: Dict[str, int] = {
            "terrain": 0,
            "engine": 0,
            "centering": 0,
            "damper": 0,
            "shift": 0,
            "total": 0,
        }

    # Backward-compatible gain properties
    @property
    def overall_gain(self) -> float:
        return self.config.overall_gain

    @overall_gain.setter
    def overall_gain(self, val: float):
        self.config.overall_gain = float(val)

    @property
    def engine_vibration_gain(self) -> float:
        return self.config.engine_vibration_gain

    @engine_vibration_gain.setter
    def engine_vibration_gain(self, val: float):
        self.config.engine_vibration_gain = float(val)
        self.engine_effect.gain = float(val)

    @property
    def centering_gain(self) -> float:
        return self.config.centering_gain

    @centering_gain.setter
    def centering_gain(self, val: float):
        self.config.centering_gain = float(val)
        self.centering_effect.gain = float(val)

    @property
    def damper_gain(self) -> float:
        return self.config.damper_gain

    @damper_gain.setter
    def damper_gain(self, val: float):
        self.config.damper_gain = float(val)
        self.damper_effect.gain = float(val)

    def set_terrain(self, terrain_key: str):
        if terrain_key in self.terrain_registry.terrains:
            self.active_terrain_key = terrain_key

    @property
    def active_terrain(self):
        """Backward compatibility property - returns active terrain object."""
        return self.terrain_registry.get(self.active_terrain_key)

    @property
    def terrains(self):
        """Backward compatibility property - returns terrain registry dict."""
        return self.terrain_registry.terrains

    def get_available_terrains(self) -> list:
        return list(self.terrain_registry.terrains.keys())

    def reset_state(self):
        self.kinematics.reset()
        self.shift_effect.reset()
        self.collision_effect.reset()
        self.low_pass.reset()
        self.sim_step = 0.0

    @staticmethod
    def normalize_telemetry(telemetry: Dict[str, Any]) -> Dict[str, Any]:
        """Normalize input data from any game (FS22 / FS25 / ETS2 / ATS / Generic)."""
        game = str(telemetry.get("game", "GENERIC")).upper()
        speed = max(0.0, float(telemetry.get("speed", 0.0)))
        rpm = max(0.0, float(telemetry.get("rpm", 0.0)))
        slip = max(0.0, min(1.0, float(telemetry.get("slip", 0.0))))
        mass = max(0.5, min(45.0, float(telemetry.get("mass", 3.0))))
        raw_steer = float(telemetry.get("steer", 0.0))
        steer = max(-1.0, min(1.0, math.tanh(raw_steer * 1.15) if abs(raw_steer) > 1.0 else raw_steer))
        gear = int(telemetry.get("gear", 0) or 0)
        return {
            "game": game,
            "speed": speed,
            "rpm": rpm,
            "slip": slip,
            "mass": mass,
            "steer": steer,
            "gear": gear,
        }

    def get_last_breakdown(self) -> Dict[str, int]:
        return dict(self._last_breakdown)

    def compute(self, telemetry: dict, dt: float = 0.02) -> int:
        """Main calculation loop converting telemetry to FFB force (-32767 .. 32767)."""
        dt = max(0.004, min(0.1, float(dt)))
        norm = self.normalize_telemetry(telemetry)
        speed = norm["speed"]
        rpm = norm["rpm"]
        slip = norm["slip"]
        mass = norm["mass"]
        steer = norm["steer"]
        gear = norm["gear"]

        # 1. Advance simulation time step scaled by vehicle speed
        speed_factor = max(0.15, min(4.0, speed / 28.0))
        self.sim_step += dt * 10.0 * speed_factor

        # 2. Kinematics (acceleration & steering angular velocity)
        accel, steer_vel = self.kinematics.update(speed, steer, dt)
        mass_norm, brake_load = VehicleKinematics.calculate_weight_transfer(mass, accel)
        grip_factor = TireModel.calculate_grip_factor(slip)

        # 3. Gear change detection
        self.shift_effect.update_gear(gear, speed)
        self.collision_effect.check_impact(accel)

        # 4. Surface resistance & tire slip rumble
        terrain_force = 0.0
        if speed > 0.2:
            terrain_obj = self.terrain_registry.get(self.active_terrain_key)
            terrain_force = float(terrain_obj.calculate_force(self.sim_step, speed, slip, mass))
            terrain_force += self.slip_effect.calculate(self.sim_step, slip)

        # 5. Engine vibration
        engine_vibe = self.engine_effect.calculate(self.sim_step, rpm, speed, gear)

        # 6. Self-centering (aligning torque)
        centering = self.centering_effect.calculate(
            steer=steer,
            speed=speed,
            mass_norm=mass_norm,
            brake_load=brake_load,
            grip_factor=grip_factor,
        )

        # 7. Damping and static tire scrub
        damper_force = self.damper_effect.calculate(speed, steer_vel, mass_norm)

        # 8. Shift kick impulse & collision
        shift_force = self.shift_effect.calculate(dt) + self.collision_effect.calculate(dt)

        # 9. Soft-lock barrier (if active)
        soft_lock_force = self.soft_lock.calculate_barrier_force(steer)

        # 10. Overall gain, low-pass filter and clamping
        raw_total = (terrain_force + engine_vibe + centering + damper_force + shift_force + soft_lock_force) * self.overall_gain
        smoothed = self.low_pass.apply(raw_total, dt)

        clamped = max(-self.config.max_force, min(self.config.max_force, int(smoothed)))

        self._last_breakdown = {
            "terrain": int(terrain_force * self.overall_gain),
            "engine": int(engine_vibe * self.overall_gain),
            "centering": int(centering * self.overall_gain),
            "damper": int(damper_force * self.overall_gain),
            "shift": int(shift_force * self.overall_gain),
            "total": clamped,
        }
        return clamped

    def apply_to_device(self, device_manager: Any, telemetry: dict, dt: float = 0.02) -> int:
        """Sends synthesized force to hardware device manager."""
        force = self.compute(telemetry, dt=dt)
        if device_manager is not None and hasattr(device_manager, "send_constant_force"):
            device_manager.send_constant_force(force)
        return force

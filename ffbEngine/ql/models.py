"""Data models for .ql (Quantum Layout) physics definition files."""

from dataclasses import dataclass, asdict
from typing import Dict, Any, Optional


@dataclass
class QLSurfaceModel:
    """Surface friction and bump physics parameters defined in a .ql file."""
    id: str
    name: str
    category: str = "general"

    # Friction & resistance
    friction_static: float = 1.0
    friction_kinetic: float = 0.85
    drag_factor: float = 1.0  # Rolling resistance & sink factor

    # Vibrations & texture
    roughness_freq: float = 12.0
    roughness_amp: float = 120.0
    bump_freq: float = 3.2
    bump_amp: float = 350.0

    # Slip & traction loss
    slip_loss_threshold: float = 0.18
    slip_rumble_amp: float = 6500.0
    slip_rumble_freq: float = 4.7

    # Special boost for 1.6 - 1.8 Nm steering wheels
    low_torque_boost: float = 1.35

    def calculate_force(self, sim_step: float, speed: float, slip: float, mass: float) -> float:
        """Computes raw force contribution for this surface."""
        import math
        mass_scale = min(2.0, max(0.65, math.sqrt(max(0.5, mass) / 4.5)))
        speed_norm = (1.0 + min(3.0, speed * 0.03))

        base_bump = math.sin(sim_step * self.bump_freq) * self.bump_amp * speed_norm * mass_scale
        micro_tex = math.sin(sim_step * self.roughness_freq) * self.roughness_amp * (1.0 + slip * 2.0)
        total = (base_bump + micro_tex) * self.drag_factor * self.low_torque_boost
        return float(total)

    def to_ql_string(self) -> str:
        lines = [
            f"# MaroFFB .ql Surface Definition: {self.name}",
            f"id = {self.id}",
            f"name = {self.name}",
            f"category = {self.category}",
            f"friction_static = {self.friction_static:.3f}",
            f"friction_kinetic = {self.friction_kinetic:.3f}",
            f"drag_factor = {self.drag_factor:.3f}",
            f"roughness_freq = {self.roughness_freq:.2f}",
            f"roughness_amp = {self.roughness_amp:.1f}",
            f"bump_freq = {self.bump_freq:.2f}",
            f"bump_amp = {self.bump_amp:.1f}",
            f"slip_loss_threshold = {self.slip_loss_threshold:.3f}",
            f"slip_rumble_amp = {self.slip_rumble_amp:.1f}",
            f"slip_rumble_freq = {self.slip_rumble_freq:.2f}",
            f"low_torque_boost = {self.low_torque_boost:.2f}",
        ]
        return "\n".join(lines) + "\n"

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "QLSurfaceModel":
        return cls(
            id=str(data.get("id", "custom")),
            name=str(data.get("name", "Custom Surface")),
            category=str(data.get("category", "general")),
            friction_static=float(data.get("friction_static", 1.0)),
            friction_kinetic=float(data.get("friction_kinetic", 0.85)),
            drag_factor=float(data.get("drag_factor", 1.0)),
            roughness_freq=float(data.get("roughness_freq", 12.0)),
            roughness_amp=float(data.get("roughness_amp", 120.0)),
            bump_freq=float(data.get("bump_freq", 3.2)),
            bump_amp=float(data.get("bump_amp", 350.0)),
            slip_loss_threshold=float(data.get("slip_loss_threshold", 0.18)),
            slip_rumble_amp=float(data.get("slip_rumble_amp", 6500.0)),
            slip_rumble_freq=float(data.get("slip_rumble_freq", 4.7)),
            low_torque_boost=float(data.get("low_torque_boost", 1.35)),
        )


@dataclass
class QLVehicleModel:
    """Vehicle steering geometry and drivetrain physics defined in a .ql file."""
    id: str
    name: str
    category: str = "tractor"

    mass_tonnes: float = 6.0
    wheelbase_m: float = 2.8
    caster_angle_deg: float = 6.5
    power_steering_boost: float = 0.85  # 0.0 = no assist (heavy!), 1.0 = modern hydrostatic
    steering_lock_deg: int = 900

    # Engine harmonics
    engine_cylinders: int = 6
    engine_idle_rpm: float = 850.0
    engine_vibration_scale: float = 1.0
    gear_shift_kick_intensity: float = 1.0

    # Low torque booster for 1.6-1.8 Nm wheels
    torque_scale_low_nm: float = 1.40

    def to_ql_string(self) -> str:
        lines = [
            f"# MaroFFB .ql Vehicle Definition: {self.name}",
            f"id = {self.id}",
            f"name = {self.name}",
            f"category = {self.category}",
            f"mass_tonnes = {self.mass_tonnes:.2f}",
            f"wheelbase_m = {self.wheelbase_m:.2f}",
            f"caster_angle_deg = {self.caster_angle_deg:.2f}",
            f"power_steering_boost = {self.power_steering_boost:.2f}",
            f"steering_lock_deg = {self.steering_lock_deg}",
            f"engine_cylinders = {self.engine_cylinders}",
            f"engine_idle_rpm = {self.engine_idle_rpm:.1f}",
            f"engine_vibration_scale = {self.engine_vibration_scale:.2f}",
            f"gear_shift_kick_intensity = {self.gear_shift_kick_intensity:.2f}",
            f"torque_scale_low_nm = {self.torque_scale_low_nm:.2f}",
        ]
        return "\n".join(lines) + "\n"

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "QLVehicleModel":
        return cls(
            id=str(data.get("id", "custom_vehicle")),
            name=str(data.get("name", "Custom Vehicle")),
            category=str(data.get("category", "tractor")),
            mass_tonnes=float(data.get("mass_tonnes", 6.0)),
            wheelbase_m=float(data.get("wheelbase_m", 2.8)),
            caster_angle_deg=float(data.get("caster_angle_deg", 6.5)),
            power_steering_boost=float(data.get("power_steering_boost", 0.85)),
            steering_lock_deg=int(data.get("steering_lock_deg", 900)),
            engine_cylinders=int(data.get("engine_cylinders", 6)),
            engine_idle_rpm=float(data.get("engine_idle_rpm", 850.0)),
            engine_vibration_scale=float(data.get("engine_vibration_scale", 1.0)),
            gear_shift_kick_intensity=float(data.get("gear_shift_kick_intensity", 1.0)),
            torque_scale_low_nm=float(data.get("torque_scale_low_nm", 1.40)),
        )

"""Data models for .ql (Quantum Layout) physics definition files.

Supports both flat configurations and advanced multi-section v3.0 schemas:
- Multi-layer terrain structures (soil strata, moisture, depth, rut dynamics)
- Full steering geometry (caster, kingpin, scrub radius, mechanical & pneumatic trail)
- Suspension kinematics & progressive bump-stops
- Drivetrain & combustion harmonics (firing order, clutch bite, shift kick)
- Spline lookup curves (Pacejka Magic Formula, hydraulic assist, harmonic spectra)
- Multi-game telemetry adapter configurations (FS22, FS25, ETS2, AC, BeamNG)
- 1.6 - 1.8 Nm Low-Torque Booster tuning
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, Any, List, Optional, Tuple


def linear_interpolate_curve(points: List[Tuple[float, float]], x: float) -> float:
    """Fast linear interpolation with clamping for 2D curve points [(x0, y0), (x1, y1), ...]."""
    if not points:
        return 0.0
    if len(points) == 1:
        return points[0][1]

    # Out of bounds clamping
    if x <= points[0][0]:
        return points[0][1]
    if x >= points[-1][0]:
        return points[-1][1]

    # Binary search or scan
    low = 0
    high = len(points) - 1
    while low <= high:
        mid = (low + high) // 2
        if points[mid][0] <= x:
            low = mid + 1
        else:
            high = mid - 1

    idx0 = max(0, high)
    idx1 = min(len(points) - 1, idx0 + 1)
    x0, y0 = points[idx0]
    x1, y1 = points[idx1]

    dx = x1 - x0
    if abs(dx) < 1e-9:
        return y0
    t = (x - x0) / dx
    return y0 + t * (y1 - y0)


@dataclass
class QLMultiLayerData:
    """Soil and terrain stratigraphy layers."""
    top_layer_type: str = "loam"
    top_layer_thickness_cm: float = 5.0
    base_layer_type: str = "clay"
    base_layer_depth_cm: float = 25.0
    moisture_saturation: float = 0.45
    rut_forming_resistance: float = 1.0
    suction_drag_coefficient: float = 1.0


@dataclass
class QLSteeringGeometryData:
    """Ackermann, caster, KPI and hydraulic steering rack physics."""
    caster_angle_deg: float = 6.5
    kingpin_angle_deg: float = 7.0
    scrub_radius_mm: float = 40.0
    mechanical_trail_mm: float = 35.0
    pneumatic_trail_nominal_mm: float = 28.0
    ackermann_percentage: float = 85.0
    power_steering_assist_ratio: float = 0.75
    hydraulic_damping: float = 0.40
    hydraulic_relief_pressure_bar: float = 150.0


@dataclass
class QLSuspensionData:
    """Suspension stiffness, damping rates, and travel limiters."""
    front_spring_rate_kn_per_m: float = 140.0
    rear_spring_rate_kn_per_m: float = 200.0
    front_bump_damping_kns_per_m: float = 18.0
    front_rebound_damping_kns_per_m: float = 25.0
    rear_bump_damping_kns_per_m: float = 22.0
    rear_rebound_damping_kns_per_m: float = 32.0
    bump_stop_travel_positive_m: float = 0.15
    bump_stop_travel_negative_m: float = 0.12


@dataclass
class QLDrivetrainHarmonicsData:
    """Combustion harmonics, transmission gear rattle, and shift kick."""
    engine_cylinders: int = 6
    engine_idle_rpm: float = 800.0
    engine_max_rpm: float = 2400.0
    engine_vibration_scale: float = 1.2
    gear_shift_kick_intensity: float = 1.25
    clutch_bite_judder: float = 1.15
    driveshaft_twist_damping: float = 0.30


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

    # Multi-section v3.0 extensions
    multi_layer: Optional[QLMultiLayerData] = None
    curves: Dict[str, List[Tuple[float, float]]] = field(default_factory=dict)
    game_adapters: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    low_torque_optimization: Dict[str, Any] = field(default_factory=dict)
    shader_vm: Optional[Any] = None
    shader_vm: Optional[Any] = None

    def calculate_force(self, sim_step: float, speed: float, slip: float, mass: float) -> float:
        """Computes raw force contribution for this surface."""
        if self.shader_vm is not None:
            try:
                self.shader_vm.load_telemetry({
                    "speed": speed,
                    "slip": slip,
                    "mass": mass,
                }, dt=0.02, sim_time=sim_step)
                force = self.shader_vm.execute_main()
                if abs(force) > 0.001:
                    return float(force)
            except Exception:
                pass

        mass_scale = min(2.0, max(0.65, math.sqrt(max(0.5, mass) / 4.5)))
        speed_norm = (1.0 + min(3.0, speed * 0.03))

        base_bump = math.sin(sim_step * self.bump_freq) * self.bump_amp * speed_norm * mass_scale
        micro_tex = math.sin(sim_step * self.roughness_freq) * self.roughness_amp * (1.0 + slip * 2.0)
        total = (base_bump + micro_tex) * self.drag_factor * self.low_torque_boost
        return float(total)

    def sample_curve(self, curve_name: str, x: float, default: float = 0.0) -> float:
        """Samples a named 2D spline curve from the surface definition."""
        if curve_name in self.curves:
            return linear_interpolate_curve(self.curves[curve_name], x)
        return default

    def to_ql_string(self) -> str:
        lines = [
            f"# MaroFFB .ql Surface Definition: {self.name}",
            f"[meta]",
            f"id = {self.id}",
            f"name = {self.name}",
            f"category = {self.category}",
            f"version = 3.0.0\n",
            f"[surface]",
            f"friction_static = {self.friction_static:.3f}",
            f"friction_kinetic = {self.friction_kinetic:.3f}",
            f"drag_factor = {self.drag_factor:.3f}",
            f"roughness_freq = {self.roughness_freq:.2f}",
            f"roughness_amp = {self.roughness_amp:.1f}",
            f"bump_freq = {self.bump_freq:.2f}",
            f"bump_amp = {self.bump_amp:.1f}",
            f"slip_loss_threshold = {self.slip_loss_threshold:.3f}",
            f"slip_rumble_amp = {self.slip_rumble_amp:.1f}",
            f"slip_rumble_freq = {self.slip_rumble_freq:.2f}\n",
            f"[low_torque_optimization]",
            f"low_torque_boost = {self.low_torque_boost:.2f}",
        ]
        return "\n".join(lines) + "\n"

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "QLSurfaceModel":
        # Handle both flat and nested keys
        surf_data = data.get("surface", {})
        if isinstance(surf_data, dict) and surf_data:
            merged = {**data, **surf_data}
        else:
            merged = dict(data)

        lt_data = data.get("low_torque_optimization", {})
        if isinstance(lt_data, dict):
            for k, v in lt_data.items():
                if k not in merged:
                    merged[k] = v

        ml_obj = None
        ml_raw = data.get("multi_layer")
        if isinstance(ml_raw, dict):
            ml_obj = QLMultiLayerData(
                top_layer_type=str(ml_raw.get("top_layer_type", "loam")),
                top_layer_thickness_cm=float(ml_raw.get("top_layer_thickness_cm", 5.0)),
                base_layer_type=str(ml_raw.get("base_layer_type", "clay")),
                base_layer_depth_cm=float(ml_raw.get("base_layer_depth_cm", 25.0)),
                moisture_saturation=float(ml_raw.get("moisture_saturation", 0.45)),
                rut_forming_resistance=float(ml_raw.get("rut_forming_resistance", 1.0)),
                suction_drag_coefficient=float(ml_raw.get("suction_drag_coefficient", 1.0)),
            )

        curves_dict = {}
        for k, v in data.items():
            if k.startswith("curve:") and isinstance(v, dict) and "points" in v:
                c_name = k.split(":", 1)[1]
                curves_dict[c_name] = v["points"]
            elif isinstance(v, list) and k.startswith("curve_"):
                curves_dict[k] = v

        return cls(
            id=str(merged.get("id", "custom")),
            name=str(merged.get("name", "Custom Surface")),
            category=str(merged.get("category", "general")),
            friction_static=float(merged.get("friction_static", 1.0)),
            friction_kinetic=float(merged.get("friction_kinetic", 0.85)),
            drag_factor=float(merged.get("drag_factor", 1.0)),
            roughness_freq=float(merged.get("roughness_freq", merged.get("roughness_frequency_hz", 12.0))),
            roughness_amp=float(merged.get("roughness_amp", merged.get("roughness_amplitude", 120.0))),
            bump_freq=float(merged.get("bump_freq", merged.get("bump_frequency_hz", 3.2))),
            bump_amp=float(merged.get("bump_amp", merged.get("bump_amplitude", 350.0))),
            slip_loss_threshold=float(merged.get("slip_loss_threshold", merged.get("slip_threshold", 0.18))),
            slip_rumble_amp=float(merged.get("slip_rumble_amp", 6500.0)),
            slip_rumble_freq=float(merged.get("slip_rumble_freq", 4.7)),
            low_torque_boost=float(merged.get("low_torque_boost", 1.35)),
            multi_layer=ml_obj,
            curves=curves_dict,
            game_adapters={k.split(":", 1)[1]: v for k, v in data.items() if k.startswith("game_adapter:")},
            low_torque_optimization=lt_data if isinstance(lt_data, dict) else {},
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

    # Multi-section v3.0 extensions
    steering_geometry: Optional[QLSteeringGeometryData] = None
    suspension: Optional[QLSuspensionData] = None
    drivetrain: Optional[QLDrivetrainHarmonicsData] = None
    curves: Dict[str, List[Tuple[float, float]]] = field(default_factory=dict)
    game_adapters: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    low_torque_optimization: Dict[str, Any] = field(default_factory=dict)
    shader_vm: Optional[Any] = None

    def sample_curve(self, curve_name: str, x: float, default: float = 0.0) -> float:
        """Samples a named 2D spline curve from the vehicle definition."""
        if curve_name in self.curves:
            return linear_interpolate_curve(self.curves[curve_name], x)
        return default

    def to_ql_string(self) -> str:
        lines = [
            f"# MaroFFB .ql Vehicle Definition: {self.name}",
            f"[meta]",
            f"id = {self.id}",
            f"name = {self.name}",
            f"category = {self.category}",
            f"version = 3.0.0\n",
            f"[vehicle]",
            f"mass_tonnes = {self.mass_tonnes:.2f}",
            f"wheelbase_m = {self.wheelbase_m:.2f}\n",
            f"[steering_geometry]",
            f"caster_angle_deg = {self.caster_angle_deg:.2f}",
            f"power_steering_boost = {self.power_steering_boost:.2f}",
            f"steering_lock_deg = {self.steering_lock_deg}\n",
            f"[drivetrain_harmonics]",
            f"engine_cylinders = {self.engine_cylinders}",
            f"engine_idle_rpm = {self.engine_idle_rpm:.1f}",
            f"engine_vibration_scale = {self.engine_vibration_scale:.2f}",
            f"gear_shift_kick_intensity = {self.gear_shift_kick_intensity:.2f}\n",
            f"[low_torque_optimization]",
            f"torque_scale_low_nm = {self.torque_scale_low_nm:.2f}",
        ]
        return "\n".join(lines) + "\n"

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "QLVehicleModel":
        veh_data = data.get("vehicle", {})
        if isinstance(veh_data, dict) and veh_data:
            merged = {**data, **veh_data}
        else:
            merged = dict(data)

        sg_raw = data.get("steering_geometry", {})
        if isinstance(sg_raw, dict) and sg_raw:
            merged = {**merged, **sg_raw}

        dh_raw = data.get("drivetrain_harmonics", {})
        if isinstance(dh_raw, dict) and dh_raw:
            merged = {**merged, **dh_raw}

        lt_raw = data.get("low_torque_optimization", {})
        if isinstance(lt_raw, dict) and lt_raw:
            merged = {**merged, **lt_raw}

        # Build nested structures if available
        sg_obj = None
        if isinstance(sg_raw, dict) and sg_raw:
            sg_obj = QLSteeringGeometryData(
                caster_angle_deg=float(sg_raw.get("caster_angle_deg", 6.5)),
                kingpin_angle_deg=float(sg_raw.get("kingpin_angle_deg", 7.0)),
                scrub_radius_mm=float(sg_raw.get("scrub_radius_mm", 40.0)),
                mechanical_trail_mm=float(sg_raw.get("mechanical_trail_mm", 35.0)),
                pneumatic_trail_nominal_mm=float(sg_raw.get("pneumatic_trail_nominal_mm", 28.0)),
                ackermann_percentage=float(sg_raw.get("ackermann_percentage", 85.0)),
                power_steering_assist_ratio=float(sg_raw.get("power_steering_assist_ratio", 0.75)),
                hydraulic_damping=float(sg_raw.get("hydraulic_damping", 0.40)),
                hydraulic_relief_pressure_bar=float(sg_raw.get("hydraulic_relief_pressure_bar", 150.0)),
            )

        susp_raw = data.get("suspension_kinematics", data.get("suspension", {}))
        susp_obj = None
        if isinstance(susp_raw, dict) and susp_raw:
            susp_obj = QLSuspensionData(
                front_spring_rate_kn_per_m=float(susp_raw.get("front_spring_rate_kn_per_m", 140.0)),
                rear_spring_rate_kn_per_m=float(susp_raw.get("rear_spring_rate_kn_per_m", 200.0)),
                front_bump_damping_kns_per_m=float(susp_raw.get("front_bump_damping_kns_per_m", 18.0)),
                front_rebound_damping_kns_per_m=float(susp_raw.get("front_rebound_damping_kns_per_m", 25.0)),
                rear_bump_damping_kns_per_m=float(susp_raw.get("rear_bump_damping_kns_per_m", 22.0)),
                rear_rebound_damping_kns_per_m=float(susp_raw.get("rear_rebound_damping_kns_per_m", 32.0)),
                bump_stop_travel_positive_m=float(susp_raw.get("bump_stop_travel_positive_m", 0.15)),
                bump_stop_travel_negative_m=float(susp_raw.get("bump_stop_travel_negative_m", 0.12)),
            )

        dh_obj = None
        if isinstance(dh_raw, dict) and dh_raw:
            dh_obj = QLDrivetrainHarmonicsData(
                engine_cylinders=int(dh_raw.get("engine_cylinders", 6)),
                engine_idle_rpm=float(dh_raw.get("engine_idle_rpm", 800.0)),
                engine_max_rpm=float(dh_raw.get("engine_max_rpm", 2400.0)),
                engine_vibration_scale=float(dh_raw.get("engine_vibration_scale", 1.2)),
                gear_shift_kick_intensity=float(dh_raw.get("gear_shift_kick_intensity", 1.25)),
                clutch_bite_judder=float(dh_raw.get("clutch_bite_judder", 1.15)),
                driveshaft_twist_damping=float(dh_raw.get("driveshaft_twist_damping", 0.30)),
            )

        curves_dict = {}
        for k, v in data.items():
            if k.startswith("curve:") and isinstance(v, dict) and "points" in v:
                c_name = k.split(":", 1)[1]
                curves_dict[c_name] = v["points"]
            elif isinstance(v, list) and k.startswith("curve_"):
                curves_dict[k] = v

        return cls(
            id=str(merged.get("id", "custom_vehicle")),
            name=str(merged.get("name", "Custom Vehicle")),
            category=str(merged.get("category", "tractor")),
            mass_tonnes=float(merged.get("mass_tonnes", 6.0)),
            wheelbase_m=float(merged.get("wheelbase_m", 2.8)),
            caster_angle_deg=float(merged.get("caster_angle_deg", 6.5)),
            power_steering_boost=float(merged.get("power_steering_boost", merged.get("power_steering_assist_ratio", 0.85))),
            steering_lock_deg=int(merged.get("steering_lock_deg", 900)),
            engine_cylinders=int(merged.get("engine_cylinders", 6)),
            engine_idle_rpm=float(merged.get("engine_idle_rpm", 850.0)),
            engine_vibration_scale=float(merged.get("engine_vibration_scale", 1.0)),
            gear_shift_kick_intensity=float(merged.get("gear_shift_kick_intensity", 1.0)),
            torque_scale_low_nm=float(merged.get("torque_scale_low_nm", 1.40)),
            steering_geometry=sg_obj,
            suspension=susp_obj,
            drivetrain=dh_obj,
            curves=curves_dict,
            game_adapters={k.split(":", 1)[1]: v for k, v in data.items() if k.startswith("game_adapter:")},
            low_torque_optimization=lt_raw if isinstance(lt_raw, dict) else {},
        )

"""QLCompiler — Compiles .ql AST structures into zero-allocation 1000 Hz runtime nodes."""

from __future__ import annotations

import math
from typing import Dict, Any, Optional, List, Tuple
from .models import QLSurfaceModel, QLVehicleModel, linear_interpolate_curve


class CompiledQLRuntime:
    """Precomputed, zero-allocation runtime representation of active QL vehicle & surface."""

    def __init__(self, surface: QLSurfaceModel, vehicle: QLVehicleModel):
        self.surface = surface
        self.vehicle = vehicle

        # Precompute Pacejka table if present
        self.fy_points: List[Tuple[float, float]] = vehicle.curves.get("pacejka_lateral_fy", [])
        self.mz_points: List[Tuple[float, float]] = vehicle.curves.get("aligning_moment_mz", [])
        self.hyd_assist_points: List[Tuple[float, float]] = vehicle.curves.get("hydraulic_assist_map", [])

        # Precompute constants
        self.caster_rad = math.radians(vehicle.caster_angle_deg)
        self.cos_caster = math.cos(self.caster_rad)
        self.sin_caster = math.sin(self.caster_rad)
        self.mass_kg = vehicle.mass_tonnes * 1000.0
        self.lock_deg = vehicle.steering_lock_deg

        # Low torque multipliers
        self.surface_boost = surface.low_torque_boost
        self.vehicle_boost = vehicle.torque_scale_low_nm

    def evaluate_lateral_force(self, slip_angle_rad: float, vertical_load_n: float) -> float:
        """Evaluates lateral tire force Fy using spline table or analytical Magic Formula."""
        slip_deg = abs(math.degrees(slip_angle_rad))
        sign = 1.0 if slip_angle_rad >= 0.0 else -1.0

        if self.fy_points:
            norm_fy = linear_interpolate_curve(self.fy_points, abs(slip_angle_rad))
            return float(sign * norm_fy * vertical_load_n)

        # Analytical fallback
        bx = 10.0 * abs(slip_angle_rad)
        return float(sign * math.sin(1.3 * math.atan(bx)) * vertical_load_n)

    def evaluate_aligning_moment(self, slip_angle_rad: float, vertical_load_n: float) -> float:
        """Evaluates self-aligning torque Mz."""
        sign = 1.0 if slip_angle_rad >= 0.0 else -1.0
        if self.mz_points:
            norm_mz = linear_interpolate_curve(self.mz_points, abs(slip_angle_rad))
            return float(sign * norm_mz * vertical_load_n * 0.15)

        # Analytical fallback with pneumatic trail decay
        trail = math.exp(-abs(slip_angle_rad) * 7.5) * 0.035
        return float(sign * math.sin(1.2 * math.atan(8.0 * abs(slip_angle_rad))) * vertical_load_n * trail)


class QLCompiler:
    """Compiles QL Surface and Vehicle models into a CompiledQLRuntime."""

    @staticmethod
    def compile(surface: QLSurfaceModel, vehicle: QLVehicleModel) -> CompiledQLRuntime:
        return CompiledQLRuntime(surface=surface, vehicle=vehicle)

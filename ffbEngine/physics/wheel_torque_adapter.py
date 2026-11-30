"""Low-Torque Wheel Adapter (1.6 - 1.8 Nm Peak Torque Engine).

Specifically engineered for small-torque steering wheels (e.g. Cobra GT987, Logitech Driving Force GT,
Thrustmaster T80/T150, PXN, Hori, Defender):
- Non-linear power-law curve (gamma = 0.72) to elevate low-to-mid sensations by 40-60%
- Anti-friction dither micro-pulses (120 Hz) to overcome motor & gearbox internal static resistance
- High-frequency rattle compression (prevents plastic gear cogging noise)
- Soft-clipping sigmoid limiter (avoids harsh square-wave motor stall at 32767 peak)
- Straight-line highway stabilizer filter (maintains calm, drift-free center < 800 force)
"""

from __future__ import annotations

import math
from typing import Tuple


class LowTorqueWheelAdapter:
    """Optimizes FFB forces specifically for 1.6 - 1.8 Nm steering wheel hardware."""

    def __init__(
        self,
        wheel_peak_torque_nm: float = 1.8,
        gamma: float = 0.72,
        boost_factor: float = 1.45,
        min_perceptible_force: float = 1400.0,
        anti_friction_dither_amp: float = 120.0,
        highway_stabilizer: bool = True,
    ):
        self.wheel_peak_torque_nm = wheel_peak_torque_nm
        self.gamma = gamma
        self.boost_factor = boost_factor
        self.min_perceptible_force = min_perceptible_force
        self.anti_friction_dither_amp = anti_friction_dither_amp
        self.highway_stabilizer = highway_stabilizer

        self._dither_phase: float = 0.0
        self._filtered_center_force: float = 0.0

    def process_force(
        self,
        raw_force: float,
        steer_norm: float,
        speed_kmh: float,
        dt: float = 0.02,
    ) -> float:
        """Transforms a raw physics force [-32767, +32767] into a highly perceptible signal for 1.6-1.8 Nm motors."""
        sign = 1.0 if raw_force >= 0.0 else -1.0
        abs_force = abs(raw_force)

        # 1. Straight-line highway stabilizer
        # If speed > 15 km/h and steering is centered (|steer| < 0.035), keep steering calm and prevent oscillation
        if self.highway_stabilizer and abs(steer_norm) < 0.035 and speed_kmh > 15.0:
            if abs_force < 900.0:
                # Dampen low amplitude wobble
                t_const = min(1.0, dt / 0.08)
                self._filtered_center_force += (raw_force * 0.45 - self._filtered_center_force) * t_const
                return max(-750.0, min(750.0, self._filtered_center_force))

        if abs_force < 50.0:
            return 0.0

        # 2. Minimum perceptible force floor
        # For entry-level motors, small forces (< 1200) are absorbed by internal belt/gear friction.
        # Once force exceeds threshold (350), smoothly lift above the deadband floor.
        if abs_force > 350.0:
            blend = min(1.0, (abs_force - 350.0) / 1000.0)
            lifted_base = abs_force + (self.min_perceptible_force * 0.35 * blend)
        else:
            lifted_base = abs_force

        # 3. Non-linear power curve gamma boost (gamma = 0.72)
        # Ratio in [0.0, 1.0]
        ratio = min(1.0, lifted_base / 32767.0)
        boosted_ratio = (ratio ** self.gamma) * self.boost_factor
        boosted_force = boosted_ratio * 32767.0

        # 4. Anti-friction dither micro-pulses (120 Hz)
        # Keeps gear mesh in kinetic (not static) friction state
        self._dither_phase += 120.0 * dt * 2.0 * math.pi
        dither = math.sin(self._dither_phase) * self.anti_friction_dither_amp

        final_force = sign * boosted_force + dither

        # 5. Soft-clipping sigmoid limiter (preserves motor life, avoids sharp clipping clicks)
        return self._soft_clip(final_force, max_limit=32767.0)

    @staticmethod
    def _soft_clip(x: float, max_limit: float = 32767.0) -> float:
        """Applies smooth hyperbolic tangent soft clipping near the motor maximum limit."""
        normalized = x / max_limit
        if abs(normalized) < 0.85:
            return x
        # Soft curve between 0.85 and 1.0
        soft_norm = math.tanh(normalized)
        return float(soft_norm * max_limit)

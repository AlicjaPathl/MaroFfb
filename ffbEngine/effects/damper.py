"""Viscous damping and static tire scrub resistance."""

import math
from .base import BaseEffect


class DamperEffect(BaseEffect):
    """Calculates viscous steering damping and static scrub friction at standstill."""

    def reset(self):
        pass

    def calculate(self, speed: float, steer_vel: float, mass_norm: float) -> float:
        # Static scrub resistance when wheels turn while stopped
        static_scrub = 0.0
        if speed < 2.0 and abs(steer_vel) > 0.02:
            static_scrub = -math.copysign(min(2800.0, abs(steer_vel) * 1200.0 * mass_norm), steer_vel)

        # Dynamic viscous fluid damping
        viscous_damper = -max(-5000.0, min(5000.0, steer_vel * (1100.0 + speed * 25.0) * mass_norm))

        return (static_scrub + viscous_damper) * self.gain

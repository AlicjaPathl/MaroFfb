"""Wheel slip and loss of traction vibration."""

import math
from .base import BaseEffect


class WheelSlipEffect(BaseEffect):
    """Produces rumble and resistance loss when tires slip or spin."""

    def reset(self):
        pass

    def calculate(self, sim_step: float, slip: float) -> float:
        if slip <= 0.18:
            return 0.0

        slip_jolt = math.sin(sim_step * 4.7) * ((slip - 0.18) * 6500.0)
        return slip_jolt * self.gain

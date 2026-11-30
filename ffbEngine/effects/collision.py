"""Collision and sudden impact kick generator."""

import math
from .base import BaseEffect


class CollisionImpactEffect(BaseEffect):
    """Produces physical impulse kick upon sudden deceleration / impact."""

    def __init__(self, gain: float = 1.0, threshold: float = 85.0):
        super().__init__(gain=gain)
        self.threshold = threshold
        self.impulse_timer: float = 0.0
        self.impulse_force: float = 0.0

    def reset(self):
        self.impulse_timer = 0.0
        self.impulse_force = 0.0

    def check_impact(self, accel: float):
        """Negative acceleration (rapid deceleration) beyond threshold indicates impact."""
        if accel < -self.threshold:
            self.impulse_timer = 0.20
            self.impulse_force = -math.copysign(min(25000.0, abs(accel) * 220.0), accel)

    def calculate(self, dt: float) -> float:
        if self.impulse_timer <= 0.0:
            return 0.0

        self.impulse_timer = max(0.0, self.impulse_timer - dt)
        envelope = self.impulse_timer / 0.20
        return self.impulse_force * envelope * self.gain

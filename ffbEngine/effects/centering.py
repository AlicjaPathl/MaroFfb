"""Self-centering steering rack resistance."""

from .base import BaseEffect
from ..physics.steering import SteeringGeometry


class CenteringEffect(BaseEffect):
    """Self-centering force returning steering wheel to neutral center."""

    def __init__(self, gain: float = 1.0, deadzone: float = 0.025):
        super().__init__(gain=gain)
        self.deadzone = deadzone

    def reset(self):
        pass

    def calculate(
        self,
        steer: float,
        speed: float,
        mass_norm: float,
        brake_load: float,
        grip_factor: float,
    ) -> float:
        sat = SteeringGeometry.calculate_sat(
            steer=steer,
            speed=speed,
            mass_norm=mass_norm,
            brake_load=brake_load,
            grip_factor=grip_factor,
            deadzone=self.deadzone,
            base_force=3200.0,
        )
        return sat * self.gain

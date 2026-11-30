"""Vehicle kinematics and motion derivatives."""

import math
from typing import Tuple


class VehicleKinematics:
    """Tracks speed, longitudinal/lateral acceleration, and steering velocity."""

    def __init__(self):
        self.prev_speed: float = 0.0
        self.prev_steer: float = 0.0
        self.accel: float = 0.0
        self.steer_vel: float = 0.0

    def reset(self):
        self.prev_speed = 0.0
        self.prev_steer = 0.0
        self.accel = 0.0
        self.steer_vel = 0.0

    def update(self, speed: float, steer: float, dt: float) -> Tuple[float, float]:
        """Updates internal state and returns (longitudinal_accel, steer_angular_velocity)."""
        dt = max(0.001, dt)
        self.accel = (speed - self.prev_speed) / dt
        self.steer_vel = (steer - self.prev_steer) / dt
        self.prev_speed = speed
        self.prev_steer = steer
        return self.accel, self.steer_vel

    @staticmethod
    def calculate_weight_transfer(mass: float, accel: float) -> Tuple[float, float]:
        """Calculates front/rear axle weight transfer factor under acceleration/braking."""
        mass_norm = min(1.8, max(0.7, math.sqrt(max(0.5, mass) / 4.0)))
        brake_load = max(0.75, min(1.35, 1.0 - (accel / 45.0)))
        return mass_norm, brake_load

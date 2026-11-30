"""Steering geometry and self-aligning torque (SAT) synthesis."""

import math


class SteeringGeometry:
    """Calculates self-aligning torque returning the wheel to center based on caster and speed."""

    @staticmethod
    def calculate_sat(
        steer: float,
        speed: float,
        mass_norm: float,
        brake_load: float,
        grip_factor: float,
        deadzone: float = 0.025,
        base_force: float = 3200.0,
    ) -> float:
        """Calculates self-aligning torque centering force."""
        speed_norm = min(1.2, speed / 50.0)

        if abs(steer) < deadzone:
            effective_steer = 0.0
        else:
            effective_steer = math.copysign(abs(steer) - deadzone, steer)

        centering = -effective_steer * speed_norm * base_force * mass_norm * brake_load * grip_factor
        return centering

"""Tire friction, slip angle, and grip estimation."""

import math


class TireModel:
    """Tire grip and pneumatic trail model."""

    @staticmethod
    def calculate_grip_factor(slip: float) -> float:
        """Grip drops as tire slip ratio exceeds the optimal threshold."""
        return max(0.35, 1.0 - slip * 0.65)

    @staticmethod
    def estimate_slip_angle(steer: float, speed: float, steer_vel: float) -> float:
        """Approximates front tire slip angle in radians."""
        if speed < 1.0:
            return 0.0
        # Simple kinematic yaw vs steer approximation
        estimated_yaw_rate = (speed / 3.0) * math.sin(steer * 0.6)
        return steer * 0.5 - (estimated_yaw_rate / max(1.0, speed))

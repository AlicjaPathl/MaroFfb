"""Virtual soft-lock steering limit barrier."""

import math


class SoftLockFilter:
    """Creates a progressive spring resistance when wheel exceeds configured lock angle."""

    def __init__(self, max_angle_deg: float = 900.0, enabled: bool = False):
        self.max_angle_deg = max_angle_deg
        self.enabled = enabled

    def calculate_barrier_force(self, current_angle_norm: float) -> float:
        """current_angle_norm: normalized angle where 1.0 = max steering lock."""
        if not self.enabled or abs(current_angle_norm) <= 1.0:
            return 0.0

        excess = abs(current_angle_norm) - 1.0
        # Progressive spring barrier
        barrier = math.copysign(min(32767.0, excess * 45000.0 + (excess ** 2) * 20000.0), -current_angle_norm)
        return barrier

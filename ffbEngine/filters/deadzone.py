"""Deadzone and minimum force processors."""

import math


class DeadzoneFilter:
    """Center deadzone filter with smooth transition."""

    @staticmethod
    def apply_deadzone(value: float, deadzone: float) -> float:
        """Returns 0 if within deadzone, otherwise rescales smoothly."""
        if deadzone <= 0.0:
            return value
        abs_val = abs(value)
        if abs_val <= deadzone:
            return 0.0
        return math.copysign(abs_val - deadzone, value)

    @staticmethod
    def apply_min_force(force: float, min_force: float, threshold: float = 100.0) -> float:
        """Boost forces above zero to overcome mechanical wheel motor friction."""
        if min_force <= 0.0 or abs(force) < threshold:
            return force
        return math.copysign(abs(force) + min_force, force)

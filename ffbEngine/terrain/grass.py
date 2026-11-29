import math
import random
from .base import BaseTerrain


class GrassTerrain(BaseTerrain):
    """
    Trawa / Łąka:
    - Miękki opór, drobne wibracje od kęp trawy i darni.
    """
    def __init__(self):
        super().__init__(name="Trawa / Łąka", resistance=1.0, bumpiness=0.5, frequency=3.6)

    def calculate_force(self, step: float, speed_kmh: float, slip: float, mass_t: float) -> int:
        if speed_kmh <= 0.2:
            return 0

        speed_factor = min(2.0, speed_kmh / 30.0)
        mass_factor = min(1.8, max(0.7, math.sqrt(mass_t / 3.5)))

        grass_wave = math.sin(step * self.frequency * speed_factor) * 0.45
        grass_texture = (random.random() - 0.5) * 0.5 * self.bumpiness

        bump_torque = (grass_wave + grass_texture) * 1800.0 * speed_factor * mass_factor
        slip_torque = math.sin(step * 6.0) * min(2500.0, max(0.0, slip - 0.12) * 4500.0)

        total = int(bump_torque + slip_torque)
        return max(-32767, min(32767, total))

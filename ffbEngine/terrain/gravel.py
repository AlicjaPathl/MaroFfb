import math
import random
from .base import BaseTerrain


class GravelTerrain(BaseTerrain):
    """
    Żwir / Szuter / Piasek:
    - Średnia i wysoka częstotliwość drobnych kamieni.
    """
    def __init__(self):
        super().__init__(name="Szuter / Żwir", resistance=1.2, bumpiness=0.7, frequency=3.2)

    def calculate_force(self, step: float, speed_kmh: float, slip: float, mass_t: float) -> int:
        if speed_kmh <= 0.2:
            return 0

        speed_factor = min(2.0, speed_kmh / 40.0)

        rattle = (random.random() - 0.5) * self.bumpiness * 1800.0 * speed_factor
        gravel_wave = math.sin(step * self.frequency * speed_factor) * 1100.0
        slip_torque = math.sin(step * 6.5) * min(3000.0, max(0.0, slip - 0.12) * 5000.0)

        total = int(gravel_wave + rattle + slip_torque)
        return max(-32767, min(32767, total))

import math
import random
from .base import BaseTerrain


class GravelTerrain(BaseTerrain):
    """
    Żwir / Szuter / Piasek:
    - Średnia i wysoka częstotliwość drobnych kamieni.
    - Chwilowa utrata przyczepności i uślizgi.
    """
    def __init__(self):
        super().__init__(name="Szuter / Żwir", resistance=1.3, bumpiness=0.8, frequency=3.2)

    def calculate_force(self, step: float, speed_kmh: float, slip: float, mass_t: float) -> int:
        if speed_kmh <= 0.1:
            return 0

        speed_factor = min(2.5, speed_kmh / 40.0)

        rattle = (random.random() - 0.5) * self.bumpiness * 4500 * speed_factor
        gravel_wave = math.sin(step * self.frequency * speed_factor) * 2200

        total = int(gravel_wave + rattle + (slip * 9500))
        return max(-32767, min(32767, total))

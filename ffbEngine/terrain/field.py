import math
import random
from .base import BaseTerrain


class FieldTerrain(BaseTerrain):
    """
    Zaorane pole / Bruzdy:
    - Wyraźne wyboje od bruzd i większy opór toczenia.
    - Kontrolowana amplituda, żeby ciężkie ciągniki nie wybijały skali FFB.
    """
    def __init__(self):
        super().__init__(name="Zaorane pole (Bruzdy)", resistance=1.8, bumpiness=1.6, frequency=1.6)

    def calculate_force(self, step: float, speed_kmh: float, slip: float, mass_t: float) -> int:
        if speed_kmh <= 0.2:
            return 0

        speed_factor = min(1.8, speed_kmh / 20.0)
        mass_factor = min(2.0, max(0.7, math.sqrt(mass_t / 3.5)))

        furrow_wave = math.sin(step * self.frequency * speed_factor)
        clods = math.sin(step * self.frequency * 2.7) * 0.4 + (random.random() - 0.5) * 0.3

        total_bump = (furrow_wave + clods) * self.bumpiness * 2400.0 * mass_factor
        resistance_force = furrow_wave * self.resistance * 1200.0
        slip_force = math.sin(step * 5.2) * min(3500.0, max(0.0, slip - 0.1) * 6000.0)

        total = int(total_bump + resistance_force + slip_force)
        return max(-32767, min(32767, total))

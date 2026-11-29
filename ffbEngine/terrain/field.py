import math
import random
from .base import BaseTerrain


class FieldTerrain(BaseTerrain):
    """
    Zaorane pole / Bruzdy:
    - Bardzo duże, głębokie i wolne wyboje wzdłużne/poprzeczne.
    - Wysoki opór toczenia i mocne szarpanie kierownicą.
    """
    def __init__(self):
        super().__init__(name="Zaorane pole (Bruzdy)", resistance=2.2, bumpiness=2.3, frequency=1.6)

    def calculate_force(self, step: float, speed_kmh: float, slip: float, mass_t: float) -> int:
        if speed_kmh <= 0.1:
            return 0

        speed_factor = min(2.0, speed_kmh / 20.0)

        # Głębokie bruzdy ziemi (silna sinusoida)
        furrow_wave = math.sin(step * self.frequency * speed_factor)
        # Nierówności brył ziemi
        clods = math.sin(step * self.frequency * 2.7) * 0.45 + (random.random() - 0.5) * 0.4

        mass_factor = mass_t / 2.5
        total_bump = (furrow_wave + clods) * self.bumpiness * 6500 * mass_factor
        resistance_force = furrow_wave * self.resistance * 3500

        total = int(total_bump + resistance_force + (slip * 12000))
        return max(-32767, min(32767, total))

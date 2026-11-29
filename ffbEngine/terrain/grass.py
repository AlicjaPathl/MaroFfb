import math
import random
from .base import BaseTerrain


class GrassTerrain(BaseTerrain):
    """
    Trawa / Łąka:
    - Miękki opór, gęste, drobne wibracje od kęp trawy i darni.
    - Wzrost oporu przy wilgoci / uślizgu.
    """
    def __init__(self):
        super().__init__(name="Trawa / Łąka", resistance=1.1, bumpiness=0.6, frequency=3.8)

    def calculate_force(self, step: float, speed_kmh: float, slip: float, mass_t: float) -> int:
        if speed_kmh <= 0.1:
            return 0

        speed_factor = min(2.5, speed_kmh / 30.0)

        # Delikatna fala darni + drobna trawiasta tekstura (szum wysokiej częstotliwości)
        grass_wave = math.sin(step * self.frequency * speed_factor) * 0.4
        grass_texture = (random.random() - 0.5) * 0.6 * self.bumpiness

        # Opór gruntu
        base_torque = self.resistance * (mass_t / 3.0) * 1800
        bump_torque = (grass_wave + grass_texture) * 4000 * speed_factor
        slip_torque = slip * 8000

        total = int(base_torque * grass_wave + bump_torque + slip_torque)
        return max(-32767, min(32767, total))

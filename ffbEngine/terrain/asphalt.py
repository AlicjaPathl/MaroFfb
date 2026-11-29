import math
import random
from .base import BaseTerrain


class AsphaltTerrain(BaseTerrain):
    """
    Gładki asfalt / Autostrada:
    - Minimalne, delikatne mikro-drgania nawierzchni przy pełnej prędkości.
    - Brak bujania kierownicą na boki (stabilne prowadzenie).
    """
    def __init__(self):
        super().__init__(name="Asfalt / Autostrada", resistance=0.4, bumpiness=0.1, frequency=1.0)

    def calculate_force(self, step: float, speed_kmh: float, slip: float, mass_t: float) -> int:
        if speed_kmh <= 0.2:
            return 0

        speed_factor = min(1.6, speed_kmh / 50.0)

        # Minimalna mikro-faktura asfaltu i delikatne drganie toczenia opon
        road_noise = (random.random() - 0.5) * 140.0 * self.bumpiness * 2.0
        tire_hum = math.sin(step * 4.5 * speed_factor) * 160.0 * speed_factor
        slip_rumble = math.sin(step * 7.0) * min(1800.0, max(0.0, slip - 0.15) * 3500.0)

        total = int(road_noise + tire_hum + slip_rumble)
        return max(-32767, min(32767, total))

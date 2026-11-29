import math
import random
from .base import BaseTerrain


class AsphaltTerrain(BaseTerrain):
    """
    Gładki asfalt / Droga utwardzona:
    - Minimalne nierówności.
    - Wysoka siła samocentrowania (self-aligning torque) rosnąca z prędkością.
    """
    def __init__(self):
        super().__init__(name="Asfalt / Droga", resistance=0.5, bumpiness=0.1, frequency=1.0)

    def calculate_force(self, step: float, speed_kmh: float, slip: float, mass_t: float) -> int:
        if speed_kmh <= 0.1:
            return 0

        speed_factor = min(3.0, speed_kmh / 50.0)

        # Mikro-faktura asfaltu
        road_noise = (random.random() - 0.5) * 0.15 * self.bumpiness * 1500
        # Wibracje przy wyższej prędkości
        vibration = math.sin(step * 5.0 * speed_factor) * 300

        centering = (speed_kmh / 60.0) * 4000 * (mass_t / 3.0)
        total = int(centering * math.sin(step * 0.5) + road_noise + vibration + (slip * 6000))
        return max(-32767, min(32767, total))

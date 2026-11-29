import math
from typing import Dict
from .terrain import BaseTerrain, GrassTerrain, FieldTerrain, AsphaltTerrain, GravelTerrain


class FFBPhysicsEngine:
    """
    Główny silnik obliczeniowy FFB.
    Łączy fizykę podłoża (trawa, pole, szuter, asfalt) z obrotami silnika (RPM),
    masą zestawu, prędkością oraz stanem zawieszenia/poślizgu.
    """
    def __init__(self):
        self.terrains: Dict[str, BaseTerrain] = {
            "grass": GrassTerrain(),
            "field": FieldTerrain(),
            "asphalt": AsphaltTerrain(),
            "gravel": GravelTerrain()
        }
        self.active_terrain: BaseTerrain = self.terrains["field"]
        self.sim_step = 0.0

        # Parametry skalowania użytkownika (0.0 - 2.0)
        self.overall_gain = 1.0
        self.engine_vibration_gain = 1.0
        self.centering_gain = 1.0

    def set_terrain(self, terrain_key: str):
        if terrain_key in self.terrains:
            self.active_terrain = self.terrains[terrain_key]

    def compute(self, telemetry: dict, dt: float = 0.02) -> int:
        """
        Główna metoda przeliczająca telemetrię z FS na całkowitą siłę FFB (-32767 do 32767).
        """
        speed = float(telemetry.get("speed", 0.0))
        rpm = float(telemetry.get("rpm", 0.0))
        slip = float(telemetry.get("slip", 0.0))
        mass = float(telemetry.get("mass", 3.0))

        # 1. Krok czasu zależny od prędkości
        speed_factor = max(0.1, speed / 30.0)
        self.sim_step += dt * 10.0 * speed_factor

        # 2. Siła z nawierzchni
        terrain_force = self.active_terrain.calculate_force(self.sim_step, speed, slip, mass)

        # 3. Drgania silnika (RPM)
        engine_vibe = 0
        if rpm > 450:
            # Rezonans silnika (np. 4 lub 6 cylindrów ciągnika/ciężarówki)
            engine_vibe = math.sin(self.sim_step * (rpm / 250.0)) * 750 * self.engine_vibration_gain

        # 4. Samocentrowanie oparte na prędkości i masie
        centering = (speed / 50.0) * 3500 * self.centering_gain * (mass / 3.0)

        # Suma sił
        total_force = int((terrain_force + engine_vibe + centering) * self.overall_gain)
        return max(-32767, min(32767, total_force))

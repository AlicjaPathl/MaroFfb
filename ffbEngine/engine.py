import math
from typing import Dict
from .terrain import BaseTerrain, GrassTerrain, FieldTerrain, AsphaltTerrain, GravelTerrain


class FFBPhysicsEngine:
    """
    Główny silnik obliczeniowy FFB.
    Łączy fizykę podłoża (trawa, pole, szuter, asfalt) z obrotami silnika (RPM),
    masą zestawu, kątem skrętu, prędkością oraz stanem zawieszenia/poślizgu.
    """

    def __init__(self):
        self.terrains: Dict[str, BaseTerrain] = {
            "grass": GrassTerrain(),
            "field": FieldTerrain(),
            "asphalt": AsphaltTerrain(),
            "gravel": GravelTerrain(),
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
        speed = max(0.0, float(telemetry.get("speed", 0.0)))
        rpm = max(0.0, float(telemetry.get("rpm", 0.0)))
        slip = max(0.0, min(1.0, float(telemetry.get("slip", 0.0))))
        mass = max(0.5, min(35.0, float(telemetry.get("mass", 3.0))))
        steer = max(-1.0, min(1.0, float(telemetry.get("steer", 0.0))))

        # 1. Krok czasu zależny od prędkości (lub jałowy przy postoju)
        speed_factor = max(0.15, min(4.0, speed / 30.0))
        self.sim_step += dt * 10.0 * speed_factor

        # 2. Siła z nawierzchni (aktywna podczas jazdy)
        terrain_force = 0.0
        if speed > 0.2:
            terrain_force = float(self.active_terrain.calculate_force(self.sim_step, speed, slip, mass))

        # 3. Drgania silnika (RPM) — delikatny rezonans na postoju i podczas pracy
        engine_vibe = 0.0
        if rpm > 450:
            idle_scale = 0.45 if speed <= 0.2 else 1.0
            engine_vibe = math.sin(self.sim_step * (rpm / 250.0)) * 750.0 * idle_scale * self.engine_vibration_gain

        # 4. Samocentrowanie oparte na kącie skrętu, prędkości i masie (brak stałego ściągania w jedną stronę)
        speed_norm = min(1.5, speed / 50.0)
        mass_norm = min(3.0, mass / 3.0)
        centering = -steer * speed_norm * 5500.0 * self.centering_gain * mass_norm

        # Suma sił
        total_force = int((terrain_force + engine_vibe + centering) * self.overall_gain)
        return max(-32767, min(32767, total_force))

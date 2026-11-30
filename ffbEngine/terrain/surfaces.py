"""Concrete surface implementations for asphalt, grass, gravel, field, mud."""

import math
from .base import BaseTerrain


class AsphaltTerrain(BaseTerrain):
    def calculate_force(self, sim_step: float, speed: float, slip: float, mass: float) -> float:
        mass_scale = min(1.4, max(0.7, math.sqrt(max(0.5, mass) / 6.0)))
        base = math.sin(sim_step * 1.8) * 90.0 * (1.0 + speed * 0.005) * mass_scale
        roughness = math.sin(sim_step * 7.3) * 45.0 * (1.0 + slip * 2.0)
        return base + roughness


class GrassTerrain(BaseTerrain):
    def calculate_force(self, sim_step: float, speed: float, slip: float, mass: float) -> float:
        mass_scale = min(1.8, max(0.7, math.sqrt(max(0.5, mass) / 4.0)))
        base = math.sin(sim_step * 2.2) * 320.0 * (1.0 + speed * 0.03) * mass_scale
        bump = math.sin(sim_step * 5.1) * 180.0 * (1.0 + slip * 1.5)
        return base + bump


class GravelTerrain(BaseTerrain):
    def calculate_force(self, sim_step: float, speed: float, slip: float, mass: float) -> float:
        mass_scale = min(1.8, max(0.7, math.sqrt(max(0.5, mass) / 4.0)))
        base = math.sin(sim_step * 2.8) * 450.0 * (1.0 + speed * 0.04) * mass_scale
        stones = math.sin(sim_step * 11.0) * 350.0 * (1.0 + slip * 2.5)
        return base + stones


class FieldTerrain(BaseTerrain):
    def calculate_force(self, sim_step: float, speed: float, slip: float, mass: float) -> float:
        mass_scale = min(1.8, max(0.7, math.sqrt(max(0.5, mass) / 4.0)))
        base = math.sin(sim_step * 1.5) * 280.0 * (1.0 + speed * 0.025) * mass_scale
        furrows = math.sin(sim_step * 4.2) * 220.0 * (1.0 + slip * 1.8)
        return base + furrows


class MudTerrain(BaseTerrain):
    def calculate_force(self, sim_step: float, speed: float, slip: float, mass: float) -> float:
        mass_scale = min(2.0, max(0.8, math.sqrt(max(0.5, mass) / 3.5)))
        base = math.sin(sim_step * 1.1) * 380.0 * (1.0 + speed * 0.02) * mass_scale
        drag = math.sin(sim_step * 3.4) * 290.0 * (1.0 + slip * 2.2)
        return base + drag

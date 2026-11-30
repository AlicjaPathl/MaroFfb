import math
from abc import ABC, abstractmethod
from typing import Dict


class BaseTerrain(ABC):
    """Base class for terrain force calculation."""

    @abstractmethod
    def calculate_force(self, sim_step: float, speed: float, slip: float, mass: float) -> float:
        """Calculate terrain force component."""
        pass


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


class TerrainRegistry:
    """Registry for terrain types - allows easy extension for new surfaces."""

    def __init__(self):
        self.terrains: Dict[str, BaseTerrain] = {
            "asphalt": AsphaltTerrain(),
            "grass": GrassTerrain(),
            "gravel": GravelTerrain(),
            "field": FieldTerrain(),
        }

    def register(self, key: str, terrain: BaseTerrain):
        """Register a new terrain type."""
        self.terrains[key] = terrain

    def get(self, key: str) -> BaseTerrain:
        """Get terrain by key, fallback to asphalt."""
        return self.terrains.get(key, self.terrains["asphalt"])

    def get_available(self) -> list:
        return list(self.terrains.keys())
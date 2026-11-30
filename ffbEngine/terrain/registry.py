"""Registry for surface types."""

from typing import Dict, List
from .base import BaseTerrain
from .surfaces import AsphaltTerrain, GrassTerrain, GravelTerrain, FieldTerrain, MudTerrain


class TerrainRegistry:
    """Registry for terrain types - allows easy extension for new surfaces."""

    def __init__(self):
        self.terrains: Dict[str, BaseTerrain] = {
            "asphalt": AsphaltTerrain(),
            "grass": GrassTerrain(),
            "gravel": GravelTerrain(),
            "field": FieldTerrain(),
            "mud": MudTerrain(),
        }

    def register(self, key: str, terrain: BaseTerrain):
        """Register a new terrain type."""
        self.terrains[key] = terrain

    def get(self, key: str) -> BaseTerrain:
        """Get terrain by key, fallback to asphalt."""
        return self.terrains.get(key, self.terrains["asphalt"])

    def get_available(self) -> List[str]:
        return list(self.terrains.keys())

"""Registry for surface types, integrating legacy and 100+ .ql surface files."""

from typing import Dict, List, Optional
from .base import BaseTerrain
from .surfaces import AsphaltTerrain, GrassTerrain, GravelTerrain, FieldTerrain, MudTerrain
from ..ql.manager import QLManager
from ..ql.models import QLSurfaceModel


class QLSurfaceTerrainAdapter(BaseTerrain):
    """Adapts a .ql surface model into a BaseTerrain calculator."""

    def __init__(self, ql_model: QLSurfaceModel):
        self.ql_model = ql_model

    def calculate_force(self, sim_step: float, speed: float, slip: float, mass: float) -> float:
        return self.ql_model.calculate_force(sim_step, speed, slip, mass)


class TerrainRegistry:
    """Registry for terrain types - supports built-ins and 100+ dynamic .ql surfaces."""

    def __init__(self, ql_manager: Optional[QLManager] = None):
        self.ql_manager = ql_manager or QLManager()

        self.terrains: Dict[str, BaseTerrain] = {
            "asphalt": AsphaltTerrain(),
            "grass": GrassTerrain(),
            "gravel": GravelTerrain(),
            "field": FieldTerrain(),
            "mud": MudTerrain(),
        }

        # Populate all 100 .ql surfaces from QLManager
        for sid, smodel in self.ql_manager.surfaces.items():
            self.terrains[sid] = QLSurfaceTerrainAdapter(smodel)

    def register(self, key: str, terrain: BaseTerrain):
        """Register a new terrain type."""
        self.terrains[key] = terrain

    def get(self, key: str) -> BaseTerrain:
        """Get terrain by key, fallback to asphalt."""
        if key in self.terrains:
            return self.terrains[key]
        # Partial match if key begins with category, e.g. 'mud' -> 'mud_deep_rut'
        for k in self.terrains:
            if k.startswith(f"{key}_"):
                return self.terrains[k]
        return self.terrains["asphalt"]

    def get_available(self) -> List[str]:
        return list(self.terrains.keys())

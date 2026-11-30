"""Backward compatibility re-exports for terrain classes."""

from .terrain.base import BaseTerrain
from .terrain.surfaces import AsphaltTerrain, GrassTerrain, GravelTerrain, FieldTerrain, MudTerrain
from .terrain.registry import TerrainRegistry

__all__ = [
    "BaseTerrain",
    "AsphaltTerrain",
    "GrassTerrain",
    "GravelTerrain",
    "FieldTerrain",
    "MudTerrain",
    "TerrainRegistry",
]

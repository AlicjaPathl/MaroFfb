"""MaroFFB Engine: Game-independent Force Feedback physics synthesis.

Submodules:
  - core: FFBPhysicsEngine coordinator
  - config: FFBConfig and gain settings
  - effects: Engine vibration, damper, self-centering, gear shift, slip, collision
  - physics: Kinematics, steering geometry, tire model
  - terrain: Surface registry and models (asphalt, grass, gravel, field, mud)
  - filters: Low-pass filter, deadzone, soft-lock limiter
"""

from .core import FFBPhysicsEngine
from .config import FFBConfig
from .terrain import (
    BaseTerrain,
    AsphaltTerrain,
    GrassTerrain,
    GravelTerrain,
    FieldTerrain,
    MudTerrain,
    TerrainRegistry,
)
from .filters import LowPassFilter, DeadzoneFilter, SoftLockFilter
from .physics import VehicleKinematics, SteeringGeometry, TireModel
from .effects import (
    EngineVibrationEffect,
    DamperEffect,
    CenteringEffect,
    GearShiftEffect,
    WheelSlipEffect,
    CollisionImpactEffect,
)
from .ql import QLSurfaceModel, QLVehicleModel, QLParser, QLManager

__all__ = [
    "FFBPhysicsEngine",
    "FFBConfig",
    "QLSurfaceModel",
    "QLVehicleModel",
    "QLParser",
    "QLManager",
    "BaseTerrain",
    "AsphaltTerrain",
    "GrassTerrain",
    "GravelTerrain",
    "FieldTerrain",
    "MudTerrain",
    "TerrainRegistry",
    "LowPassFilter",
    "DeadzoneFilter",
    "SoftLockFilter",
    "VehicleKinematics",
    "SteeringGeometry",
    "TireModel",
    "EngineVibrationEffect",
    "DamperEffect",
    "CenteringEffect",
    "GearShiftEffect",
    "WheelSlipEffect",
    "CollisionImpactEffect",
]

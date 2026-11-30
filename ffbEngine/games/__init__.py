"""ffbEngine.games — Multi-game telemetry adapters and physics layers.

Provides unified telemetry ingestion for:
- Farming Simulator 22 & 25 (FS22/FS25 Lua Bridge)
- Euro Truck Simulator 2 & American Truck Simulator (ETS2/ATS Telemetry SDK)
- Assetto Corsa & Assetto Corsa Competizione (AC Shared Memory)
- BeamNG.drive (OutGauge/OutSim UDP)
"""

from typing import Dict, Type, Optional
from .base import AbstractGameAdapter, GameTelemetryFrame
from .fs22_fs25 import FarmingSimulatorAdapter
from .ets2_ats import EuroTruckSimulatorAdapter
from .assetto_corsa import AssettoCorsaAdapter
from .beamng import BeamNGAdapter

GAME_ADAPTERS: Dict[str, Type[AbstractGameAdapter]] = {
    "fs22": FarmingSimulatorAdapter,
    "fs25": FarmingSimulatorAdapter,
    "ets2": EuroTruckSimulatorAdapter,
    "ats": EuroTruckSimulatorAdapter,
    "ac": AssettoCorsaAdapter,
    "acc": AssettoCorsaAdapter,
    "beamng": BeamNGAdapter,
}


def get_game_adapter(game_id: str) -> AbstractGameAdapter:
    """Returns an instantiated game adapter for the specified game ID."""
    gid = game_id.lower().strip()
    cls = GAME_ADAPTERS.get(gid, FarmingSimulatorAdapter)
    return cls(game_id=gid)


__all__ = [
    "AbstractGameAdapter",
    "GameTelemetryFrame",
    "FarmingSimulatorAdapter",
    "EuroTruckSimulatorAdapter",
    "AssettoCorsaAdapter",
    "BeamNGAdapter",
    "get_game_adapter",
    "GAME_ADAPTERS",
]

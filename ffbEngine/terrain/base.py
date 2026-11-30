"""Base class for terrain force calculations."""

from abc import ABC, abstractmethod


class BaseTerrain(ABC):
    """Base class for terrain force calculation."""

    @abstractmethod
    def calculate_force(self, sim_step: float, speed: float, slip: float, mass: float) -> float:
        """Calculate terrain force component."""
        pass

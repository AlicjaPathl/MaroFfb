"""Base class for all FFB synthesized force effects."""

from abc import ABC, abstractmethod


class BaseEffect(ABC):
    """Abstract base effect."""

    def __init__(self, gain: float = 1.0):
        self.gain = gain

    @abstractmethod
    def reset(self):
        """Reset effect internal state."""
        pass

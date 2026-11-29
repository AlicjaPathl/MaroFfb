"""
Bazowa klasa dla generatorów efektów nawierzchni.
"""
from abc import ABC, abstractmethod


class BaseTerrain(ABC):
    def __init__(self, name: str, resistance: float = 1.0, bumpiness: float = 0.5, frequency: float = 2.0):
        self.name = name
        self.resistance = resistance
        self.bumpiness = bumpiness
        self.frequency = frequency

    @abstractmethod
    def calculate_force(self, step: float, speed_kmh: float, slip: float, mass_t: float) -> int:
        """
        Zwraca wartość siły FFB (zakres -32767 do 32767) w zależności od kroków symulacji,
        prędkości, poślizgu kół i masy maszyny.
        """
        pass

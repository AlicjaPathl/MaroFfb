"""Internal combustion / diesel engine vibration harmonic synthesis."""

import math
from .base import BaseEffect


class EngineVibrationEffect(BaseEffect):
    """Synthesizes diesel engine rumble and vibrations based on RPM and load."""

    def reset(self):
        pass

    def calculate(self, sim_step: float, rpm: float, speed: float, gear: int) -> float:
        if rpm <= 420:
            return 0.0

        idle_scale = 0.35 if speed <= 0.2 else 0.55
        gear_load = 1.25 if (0 < gear <= 4 and speed > 0.5) else 1.0
        freq = rpm / 240.0

        # Fundamental engine harmonic + secondary vibration harmonic
        fundamental = math.sin(sim_step * freq)
        harmonic = 0.30 * math.sin(sim_step * freq * 2.0)

        force = (fundamental + harmonic) * 420.0 * idle_scale * gear_load * self.gain
        return force

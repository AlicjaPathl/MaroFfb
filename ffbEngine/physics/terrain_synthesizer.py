"""Multi-layer terrain texture and soil dynamics synthesizer.

Simulates:
- Multi-octave fractal noise for gravel, asphalt and cobble road textures
- Viscous mud suction and shear displacement drag
- Rut wall climbing resistance (wheel climbing out of a furrow)
- Cobble and stone impact impulses
"""

from __future__ import annotations

import math
from typing import Optional, Dict, Any


class TerrainSynthesizer:
    """Synthesizes high-frequency road textures and deep soil fluidics."""

    def __init__(self):
        self._sim_time: float = 0.0

    def synthesize_texture(
        self,
        speed_kmh: float,
        roughness_freq_hz: float,
        roughness_amp: float,
        bump_freq_hz: float,
        bump_amp: float,
        dt: float = 0.02,
    ) -> float:
        """Generates continuous multi-octave synthesized road vibration."""
        self._sim_time += dt
        speed_factor = max(0.1, speed_kmh / 30.0)

        # Octave 1: Fundamental macroscopic bumps
        f1 = bump_freq_hz * speed_factor
        wave1 = math.sin(self._sim_time * f1 * 2.0 * math.pi) * bump_amp

        # Octave 2: Harmonic secondary undulations
        f2 = bump_freq_hz * 2.3 * speed_factor
        wave2 = math.sin(self._sim_time * f2 * 2.0 * math.pi + 1.2) * (bump_amp * 0.45)

        # Octave 3: Microscopic roughness texture
        f3 = roughness_freq_hz * speed_factor
        wave3 = math.sin(self._sim_time * f3 * 2.0 * math.pi) * roughness_amp

        # Octave 4: Ultra-high frequency granular noise
        f4 = roughness_freq_hz * 3.7 * speed_factor
        wave4 = math.sin(self._sim_time * f4 * 2.0 * math.pi + 2.5) * (roughness_amp * 0.25)

        return float(wave1 + wave2 + wave3 + wave4)

    def calculate_mud_suction_and_rut(
        self,
        steer_norm: float,
        speed_kmh: float,
        slip_ratio: float,
        moisture_saturation: float = 0.75,
        rut_depth_cm: float = 8.0,
        dt: float = 0.02,
    ) -> float:
        """Calculates viscous mud suction, drag, and rut wall resistance.
        
        When wheels are inside a rut, turning the wheel out of the rut faces steep resistance.
        """
        # Viscous drag that resists turning when wheels are deep in mud
        depth_factor = min(3.0, rut_depth_cm / 5.0)
        viscosity = moisture_saturation * depth_factor

        # Resistance increases with speed and steer angle (pushing mud sideways)
        push_resistance = math.copysign(1.0, steer_norm) * (abs(steer_norm) ** 1.35) * viscosity * 1800.0

        # High slip causes wheel churn / cavitation, dropping resistance suddenly
        cavitation = max(0.2, 1.0 - (slip_ratio * 1.8))
        effective_drag = push_resistance * cavitation

        # Rut lip catch: sharp centering pull when wheels fall back into rut centerline
        rut_centering = -math.sin(steer_norm * math.pi) * (rut_depth_cm * 85.0)

        return float(effective_drag + rut_centering)

"""Internal combustion engine and powertrain harmonics synthesizer.

Simulates:
- Engine firing orders and primary/secondary combustion orders
- Idle rumble and high RPM power pulses
- Clutch bite judder during tractor launch under heavy implement load
- Transmission gear mesh vibration
- Turbocharger spool gyroscopic precession
"""

from __future__ import annotations

import math
from typing import Optional


class DrivetrainHarmonics:
    """Synthesizes realistic powertrain vibrations."""

    def __init__(self):
        self._phase: float = 0.0

    def calculate_combustion_vibration(
        self,
        rpm: float,
        cylinders: int = 4,
        vibration_scale: float = 1.0,
        throttle_load: float = 0.5,
        dt: float = 0.02,
    ) -> float:
        """Calculates multi-order engine vibration based on cylinder count."""
        if rpm < 100.0:
            return 0.0

        # Fundamental engine rotational frequency (Hz)
        f_engine = rpm / 60.0
        self._phase += f_engine * dt * 2.0 * math.pi
        if self._phase > 2000000.0 * math.pi:
            self._phase %= (2.0 * math.pi)

        # 4-stroke engine fires every 2 revolutions: order = cylinders / 2
        primary_order = max(0.5, cylinders / 2.0)
        load_boost = 1.0 + throttle_load * 0.85

        # Primary combustion wave
        wave_primary = math.sin(self._phase * primary_order) * 450.0

        # Secondary half-order vibration (typical for 2-cyl and 3-cyl engines like Ursus C-330 / C-360)
        if cylinders <= 3:
            wave_sub = math.sin(self._phase * 0.5) * 650.0 * (1200.0 / max(600.0, rpm))
        else:
            wave_sub = 0.0

        # 2nd harmonic (double firing order)
        wave_harmonic2 = math.sin(self._phase * primary_order * 2.0) * 180.0

        total_vibe = (wave_primary + wave_sub + wave_harmonic2) * vibration_scale * load_boost
        return float(total_vibe)

    def calculate_clutch_judder(
        self,
        clutch_slip: float,
        implement_mass_tonnes: float = 5.0,
        dt: float = 0.02,
    ) -> float:
        """Simulates heavy clutch bite judder when pulling heavy equipment from standstill."""
        if clutch_slip <= 0.02 or clutch_slip >= 0.90:
            return 0.0

        # Resonance peak around 0.3 - 0.5 slip
        slip_window = math.sin(clutch_slip * math.pi)
        judder_freq = 18.5  # Hz
        judder_amp = 1200.0 * min(2.5, implement_mass_tonnes / 3.0)
        return float(math.sin(self._phase * judder_freq) * judder_amp * slip_window)

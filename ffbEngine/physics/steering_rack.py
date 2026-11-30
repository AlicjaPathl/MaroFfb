"""Steering rack force equilibrium, geometry and hydraulic power assist simulation.

Simulates:
- Mechanical trail (caster angle * tire rolling radius)
- Pneumatic trail (contact patch slip angle deformation)
- Scrub radius torque from asymmetric braking / traction
- Kingpin inclination angle (weight jacking centering)
- Hydraulic power steering pressure relief curves
- Rack friction and tie-rod elastokinematic compliance
"""

from __future__ import annotations

import math
from typing import Optional, Tuple


class SteeringRackPhysics:
    """Calculates physical torque transmitted through the steering column to the steering wheel."""

    def __init__(
        self,
        caster_angle_deg: float = 6.5,
        kingpin_angle_deg: float = 7.0,
        scrub_radius_mm: float = 40.0,
        mechanical_trail_mm: float = 35.0,
        pneumatic_trail_nominal_mm: float = 28.0,
        power_assist_ratio: float = 0.75,
        hydraulic_damping: float = 0.40,
    ):
        self.caster_angle_deg = caster_angle_deg
        self.kingpin_angle_deg = kingpin_angle_deg
        self.scrub_radius_mm = scrub_radius_mm
        self.mechanical_trail_mm = mechanical_trail_mm
        self.pneumatic_trail_nominal_mm = pneumatic_trail_nominal_mm
        self.power_assist_ratio = power_assist_ratio
        self.hydraulic_damping = hydraulic_damping

        self._prev_steer_angle_rad: float = 0.0

    def calculate_rack_torque(
        self,
        steer_angle_norm: float,
        speed_kmh: float,
        lateral_force_n: float,
        longitudinal_force_n: float,
        slip_angle_rad: float,
        vertical_load_n: float = 8000.0,
        dt: float = 0.02,
    ) -> float:
        """Computes total aligning moment (Nm) exerted on the steering rack.
        
        Formula:
        M_align = F_y * (t_m + t_p) + F_x * r_scrub + M_kpi + M_hyd_damping
        """
        dt = max(0.0005, dt)
        steer_angle_rad = steer_angle_norm * (math.pi / 2.0)
        steer_vel_rad_s = (steer_angle_rad - self._prev_steer_angle_rad) / dt
        self._prev_steer_angle_rad = steer_angle_rad

        # 1. Mechanical trail (m)
        t_m = (self.mechanical_trail_mm / 1000.0) * math.cos(math.radians(self.caster_angle_deg))

        # 2. Dynamic pneumatic trail (m) - decays exponentially with high slip angle
        slip_decay = math.exp(-abs(slip_angle_rad) * 6.5)
        t_p = (self.pneumatic_trail_nominal_mm / 1000.0) * slip_decay

        # Aligning moment from lateral tire grip
        m_lateral = lateral_force_n * (t_m + t_p)

        # 3. Scrub radius torque from drive/braking forces
        r_scrub_m = self.scrub_radius_mm / 1000.0
        m_scrub = longitudinal_force_n * r_scrub_m * 0.25

        # 4. Kingpin inclination weight jacking (natural gravity centering when turning wheels)
        # As wheels steer, KPI lifts front axle slightly, producing centering torque
        kpi_rad = math.radians(self.kingpin_angle_deg)
        m_kpi = -vertical_load_n * 0.035 * math.sin(kpi_rad) * math.sin(steer_angle_rad)

        # 5. Hydraulic damping (resists fast steering movements)
        # Speed scaling: higher speeds increase fluid circulation damping
        speed_damping_mult = 1.0 + min(2.5, speed_kmh * 0.025)
        m_damping = -steer_vel_rad_s * self.hydraulic_damping * 8.5 * speed_damping_mult

        # Unassisted raw column torque
        m_unassisted = m_lateral + m_scrub + m_kpi + m_damping

        # 6. Hydraulic power steering assist (non-linear boost that relieves high effort)
        # Low loads have high road feel, high loads are progressively assisted
        load_mag = abs(m_unassisted)
        assist_factor = self.power_assist_ratio * (1.0 - math.exp(-load_mag / 12.0))
        m_assisted = m_unassisted * (1.0 - assist_factor)

        return float(m_assisted)

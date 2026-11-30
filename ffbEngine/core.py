import math
from typing import Dict, Any, Optional
from .terrain import TerrainRegistry


class FFBPhysicsEngine:
    """
    Game-independent Force Feedback physics engine.
    Works with any game (FS22, FS25, ETS2, ATS, etc.) and any OS (Windows DirectInput8, Linux evdev).

    Computes force components:
      - terrain: surface resistance and wheel slip
      - engine: multi-harmonic diesel engine vibrations (RPM + load)
      - centering: progressive self-centering based on speed, mass, and steering angle
      - damper: viscous damping of wheel movement + static tire resistance at standstill
      - shift: gear shift impulse kick
    """

    def __init__(self):
        self.terrain_registry = TerrainRegistry()
        self.active_terrain_key = "asphalt"
        self.sim_step = 0.0

        # User scaling parameters (0.0 - 2.0)
        self.overall_gain = 1.0
        self.engine_vibration_gain = 1.0
        self.centering_gain = 1.0
        self.damper_gain = 1.0

        # Internal state between frames (for damping, acceleration, gear changes)
        self._prev_speed = 0.0
        self._prev_steer = 0.0
        self._prev_gear = 0
        self._shift_kick_timer = 0.0
        self._shift_kick_sign = 1.0
        self._smoothed_force = 0.0
        self._last_breakdown: Dict[str, int] = {
            "terrain": 0,
            "engine": 0,
            "centering": 0,
            "damper": 0,
            "shift": 0,
            "total": 0,
        }

    def set_terrain(self, terrain_key: str):
        if terrain_key in self.terrain_registry.terrains:
            self.active_terrain_key = terrain_key

    @property
    def active_terrain(self):
        """Backward compatibility property - returns the active terrain object."""
        return self.terrain_registry.get(self.active_terrain_key)

    @property
    def terrains(self):
        """Backward compatibility property - returns the terrain registry dict."""
        return self.terrain_registry.terrains

    def get_available_terrains(self) -> list:
        return list(self.terrain_registry.terrains.keys())

    def reset_state(self):
        self._prev_speed = 0.0
        self._prev_steer = 0.0
        self._prev_gear = 0
        self._shift_kick_timer = 0.0
        self._smoothed_force = 0.0

    @staticmethod
    def normalize_telemetry(telemetry: Dict[str, Any]) -> Dict[str, Any]:
        """Normalize input data from any game (FS22 / FS25 / ETS2 / ATS / Generic)."""
        game = str(telemetry.get("game", "GENERIC")).upper()
        speed = max(0.0, float(telemetry.get("speed", 0.0)))
        rpm = max(0.0, float(telemetry.get("rpm", 0.0)))
        slip = max(0.0, min(1.0, float(telemetry.get("slip", 0.0))))
        mass = max(0.5, min(45.0, float(telemetry.get("mass", 3.0))))
        raw_steer = float(telemetry.get("steer", 0.0))
        # In FS22/FS25 rotatedTime can be slightly outside [-1, 1]; soft clamp via tanh
        steer = max(-1.0, min(1.0, math.tanh(raw_steer * 1.15) if abs(raw_steer) > 1.0 else raw_steer))
        gear = int(telemetry.get("gear", 0) or 0)
        return {
            "game": game,
            "speed": speed,
            "rpm": rpm,
            "slip": slip,
            "mass": mass,
            "steer": steer,
            "gear": gear,
        }

    def get_last_breakdown(self) -> Dict[str, int]:
        return dict(self._last_breakdown)

    def compute(self, telemetry: dict, dt: float = 0.02) -> int:
        """
        Main method computing telemetry from any game into FFB force (-32767 .. 32767).
        """
        dt = max(0.004, min(0.1, float(dt)))
        norm = self.normalize_telemetry(telemetry)
        speed = norm["speed"]
        rpm = norm["rpm"]
        slip = norm["slip"]
        mass = norm["mass"]
        steer = norm["steer"]
        gear = norm["gear"]

        # 1. Time step dependent on speed
        speed_factor = max(0.15, min(4.0, speed / 28.0))
        self.sim_step += dt * 10.0 * speed_factor

        # Motion derivatives (longitudinal acceleration and steering angular velocity)
        accel = (speed - self._prev_speed) / dt
        steer_vel = (steer - self._prev_steer) / dt
        self._prev_speed = speed
        self._prev_steer = steer

        # Detect gear change (mechanical drivetrain impulse)
        if gear != self._prev_gear and gear > 0 and self._prev_gear > 0 and speed > 1.5:
            self._shift_kick_timer = 0.14
            self._shift_kick_sign = 1.0 if gear > self._prev_gear else -1.0
        self._prev_gear = gear

        # 2. Surface and wheel slip (active while driving)
        terrain_force = 0.0
        if speed > 0.2:
            terrain_obj = self.terrain_registry.get(self.active_terrain_key)
            terrain_force = float(terrain_obj.calculate_force(self.sim_step, speed, slip, mass))
            if slip > 0.18:
                # Loss of traction on loose ground / mud
                slip_jolt = math.sin(self.sim_step * 4.7) * ((slip - 0.18) * 6500.0)
                terrain_force += slip_jolt

        # 3. Diesel engine vibrations (RPM + load on low gear)
        engine_vibe = 0.0
        if rpm > 420:
            idle_scale = 0.35 if speed <= 0.2 else 0.55
            gear_load = 1.25 if (0 < gear <= 4 and speed > 0.5) else 1.0
            freq = rpm / 240.0
            fundamental = math.sin(self.sim_step * freq)
            harmonic = 0.30 * math.sin(self.sim_step * freq * 2.0)
            engine_vibe = (fundamental + harmonic) * 420.0 * idle_scale * gear_load * self.engine_vibration_gain

        # 4. Self-centering and axis loading (depends on speed, mass, braking)
        # Dead zone in center (0.025) prevents jitter/wobble when driving straight
        speed_norm = min(1.2, speed / 50.0)
        mass_norm = min(1.8, max(0.7, math.sqrt(mass / 4.0)))
        brake_load = max(0.75, min(1.35, 1.0 - (accel / 45.0)))
        grip_factor = max(0.35, 1.0 - slip * 0.65)
        if abs(steer) < 0.025:
            effective_steer = 0.0
        else:
            effective_steer = math.copysign(abs(steer) - 0.025, steer)
        centering = -effective_steer * speed_norm * 3200.0 * self.centering_gain * mass_norm * brake_load * grip_factor

        # 5. Viscous damping (damper) and static tire resistance at standstill
        static_scrub = 0.0
        if speed < 2.0 and abs(steer_vel) > 0.02:
            static_scrub = -math.copysign(min(2800.0, abs(steer_vel) * 1200.0 * mass_norm), steer_vel)
        viscous_damper = -max(-5000.0, min(5000.0, steer_vel * (1100.0 + speed * 25.0) * mass_norm))
        damper_force = (static_scrub + viscous_damper) * self.damper_gain

        # 6. Gear shift impulse
        shift_force = 0.0
        if self._shift_kick_timer > 0.0:
            self._shift_kick_timer = max(0.0, self._shift_kick_timer - dt)
            env = self._shift_kick_timer / 0.14
            shift_force = self._shift_kick_sign * 2200.0 * env

        # Sum and smoothing (low-pass filter preventing sharp jumps)
        raw_total = (terrain_force + engine_vibe + centering + damper_force + shift_force) * self.overall_gain
        alpha = min(1.0, dt / 0.035)
        self._smoothed_force += alpha * (raw_total - self._smoothed_force)

        clamped = max(-32767, min(32767, int(self._smoothed_force)))
        self._last_breakdown = {
            "terrain": int(terrain_force * self.overall_gain),
            "engine": int(engine_vibe * self.overall_gain),
            "centering": int(centering * self.overall_gain),
            "damper": int(damper_force * self.overall_gain),
            "shift": int(shift_force * self.overall_gain),
            "total": clamped,
        }
        return clamped

    def apply_to_device(self, device_manager: Any, telemetry: dict, dt: float = 0.02) -> int:
        """
        Common execution path: computes telemetry and sends result to any
        hardware device manager (Windows DirectInput8, Linux evdev, or wheel-specific).
        """
        force = self.compute(telemetry, dt=dt)
        if device_manager is not None and hasattr(device_manager, "send_constant_force"):
            device_manager.send_constant_force(force)
        return force
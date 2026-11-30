"""Game-independent Force Feedback physics engine.

Works with any game (FS22, FS25, ETS2, ATS, etc.) and any OS (Windows DirectInput8, Linux evdev).
Modular architecture composed of:
  - physics: kinematics, steering geometry, tire model
  - effects: engine vibration, centering, damper, gear shift, slip, collision
  - terrain: surface registry (built-ins + 100 .ql surface profiles)
  - ql: Quantum Layout system (100 surfaces & 100 vehicles database)
  - filters: low-pass smoothing, deadzone, soft-lock
  - low_torque_booster: custom optimization for 1.6 - 1.8 Nm wheels
"""

import math
from typing import Dict, Any, Optional, List

from .terrain.registry import TerrainRegistry
from .config import FFBConfig
from .physics.kinematics import VehicleKinematics
from .physics.tire_model import TireModel
from .effects.engine import EngineVibrationEffect
from .effects.damper import DamperEffect
from .effects.centering import CenteringEffect
from .effects.shift import GearShiftEffect
from .effects.slip import WheelSlipEffect
from .effects.collision import CollisionImpactEffect
from .filters.low_pass import LowPassFilter
from .filters.soft_lock import SoftLockFilter

from .physics.steering_rack import SteeringRackPhysics
from .physics.terrain_synthesizer import TerrainSynthesizer
from .physics.drivetrain_harmonics import DrivetrainHarmonics
from .physics.wheel_torque_adapter import LowTorqueWheelAdapter
from .games import get_game_adapter, AbstractGameAdapter, GameTelemetryFrame
from .ql.vm import QLShaderVM
from .ql.compiler import QLBinaryPackage


class FFBPhysicsEngine:
    """Game-independent Force Feedback physics synthesis engine."""

    def __init__(self, config: Optional[FFBConfig] = None):
        self.config = config or FFBConfig()
        self.terrain_registry = TerrainRegistry()
        self.ql_manager = self.terrain_registry.ql_manager
        self.active_terrain_key = "asphalt"
        self.sim_step = 0.0
        self.active_game_id = "fs22"
        self.game_adapter: AbstractGameAdapter = get_game_adapter("fs22")

        # Subsystems
        self.kinematics = VehicleKinematics()
        self.tire_model = TireModel()
        self.steering_rack = SteeringRackPhysics()
        self.terrain_synthesizer = TerrainSynthesizer()
        self.drivetrain_harmonics = DrivetrainHarmonics()
        self.wheel_adapter = LowTorqueWheelAdapter(
            wheel_peak_torque_nm=self.config.wheel_peak_torque_nm,
            gamma=0.72,
            boost_factor=self.config.low_torque_boost_factor,
            min_perceptible_force=self.config.min_force_boost,
            highway_stabilizer=True,
        )

        self.engine_effect = EngineVibrationEffect(gain=self.config.engine_vibration_gain)
        self.damper_effect = DamperEffect(gain=self.config.damper_gain)
        self.centering_effect = CenteringEffect(gain=self.config.centering_gain, deadzone=self.config.deadzone)
        self.shift_effect = GearShiftEffect(gain=1.0)
        self.slip_effect = WheelSlipEffect(gain=1.0)
        self.collision_effect = CollisionImpactEffect(gain=1.0)

        self.low_pass = LowPassFilter(time_constant=0.035)
        self.soft_lock = SoftLockFilter(
            max_angle_deg=self.config.max_angle_deg,
            enabled=self.config.soft_lock_enabled
        )

        self._last_breakdown: Dict[str, int] = {
            "terrain": 0,
            "engine": 0,
            "centering": 0,
            "damper": 0,
            "shift": 0,
            "total": 0,
        }

        # QL Script VM (optional — loaded via load_ffb_script / load_ql_source)
        self._ql_vm: Optional[QLShaderVM] = None
        self._ql_vm_enabled: bool = False

    def set_game(self, game_id: str) -> None:
        """Selects active simulator (fs22, fs25, ets2, ac, beamng)."""
        self.active_game_id = game_id.lower().strip()
        self.game_adapter = get_game_adapter(self.active_game_id)

    # ---------------------------------------------------------------- QL VM API
    def load_ffb_script(self, path: str) -> bool:
        """Loads a compiled .ffb binary and arms the QL VM.
        When armed, compute() blends QL VM output_channels into the final force.
        Returns True on success."""
        try:
            with open(path, "rb") as fh:
                data = fh.read()
            pkg = QLBinaryPackage.deserialize(data)
            self._ql_vm = QLShaderVM.from_source(pkg.source_code)
            # Inject wheel hardware uniforms from binary header
            self._ql_vm.set_uniform("hw_boost", pkg.target_wheel.boost_factor)
            self._ql_vm.set_uniform("hw_gamma", pkg.target_wheel.gamma)
            self._ql_vm_enabled = True
            return True
        except Exception:
            self._ql_vm_enabled = False
            return False

    def load_ql_source(self, source_code: str) -> bool:
        """Compiles and loads a .ql source string directly (dev/debug mode)."""
        try:
            self._ql_vm = QLShaderVM.from_source(source_code)
            self._ql_vm_enabled = True
            return True
        except Exception:
            self._ql_vm_enabled = False
            return False

    def unload_ql_script(self):
        """Disarms the QL VM; engine falls back to native Python effects."""
        self._ql_vm = None
        self._ql_vm_enabled = False

    def dispatch_ql_event(self, event_name: str, *args):
        """Sends a game event into the active QL VM event handler."""
        if self._ql_vm and self._ql_vm_enabled:
            self._ql_vm.dispatch_event(event_name, *args)

    # Backward-compatible gain properties
    @property
    def overall_gain(self) -> float:
        return self.config.overall_gain

    @overall_gain.setter
    def overall_gain(self, val: float):
        self.config.overall_gain = float(val)

    @property
    def engine_vibration_gain(self) -> float:
        return self.config.engine_vibration_gain

    @engine_vibration_gain.setter
    def engine_vibration_gain(self, val: float):
        self.config.engine_vibration_gain = float(val)
        self.engine_effect.gain = float(val)

    @property
    def centering_gain(self) -> float:
        return self.config.centering_gain

    @centering_gain.setter
    def centering_gain(self, val: float):
        self.config.centering_gain = float(val)
        self.centering_effect.gain = float(val)

    @property
    def damper_gain(self) -> float:
        return self.config.damper_gain

    @damper_gain.setter
    def damper_gain(self, val: float):
        self.config.damper_gain = float(val)
        self.damper_effect.gain = float(val)

    def set_terrain(self, terrain_key: str):
        """Set active surface (supports built-ins and all 100 .ql surface IDs)."""
        if terrain_key in self.terrain_registry.terrains:
            self.active_terrain_key = terrain_key
            self.config.active_ql_surface = terrain_key

    def set_ql_surface(self, surface_id: str):
        """Select one of the 100 .ql surfaces."""
        self.set_terrain(surface_id)

    def set_ql_vehicle(self, vehicle_id: str):
        """Select one of the 100 .ql vehicles."""
        if vehicle_id in self.ql_manager.vehicles:
            self.config.active_ql_vehicle = vehicle_id
            veh = self.ql_manager.get_vehicle(vehicle_id)
            # Adapt lock angle if specified
            if veh.steering_lock_deg > 0:
                self.config.max_angle_deg = float(veh.steering_lock_deg)
                self.soft_lock.max_angle_deg = float(veh.steering_lock_deg)

    def set_vehicle_profile(self, vehicle_id: str):
        """Alias for set_ql_vehicle."""
        self.set_ql_vehicle(vehicle_id)

    @property
    def active_vehicle_profile(self):
        """Returns the active QLVehicleModel instance."""
        return self.ql_manager.get_vehicle(self.config.active_ql_vehicle)

    def get_available_ql_surfaces(self) -> List[str]:
        return self.ql_manager.list_surface_ids()

    def get_available_ql_vehicles(self) -> List[str]:
        return self.ql_manager.list_vehicle_ids()

    @property
    def active_terrain(self):
        """Backward compatibility property - returns active terrain object."""
        return self.terrain_registry.get(self.active_terrain_key)

    @property
    def terrains(self):
        """Backward compatibility property - returns terrain registry dict."""
        return self.terrain_registry.terrains

    def get_available_terrains(self) -> list:
        return list(self.terrain_registry.terrains.keys())

    def reset_state(self):
        self.kinematics.reset()
        self.shift_effect.reset()
        self.collision_effect.reset()
        self.low_pass.reset()
        self.sim_step = 0.0

    @staticmethod
    def normalize_telemetry(telemetry: Dict[str, Any]) -> Dict[str, Any]:
        """Normalize input data from any game (FS22 / FS25 / ETS2 / ATS / Generic)."""
        game = str(telemetry.get("game", "GENERIC")).upper()
        speed = max(0.0, float(telemetry.get("speed", 0.0)))
        rpm = max(0.0, float(telemetry.get("rpm", 0.0)))
        slip = max(0.0, min(1.0, float(telemetry.get("slip", 0.0))))
        mass = max(0.5, min(45.0, float(telemetry.get("mass", 3.0))))
        raw_steer = float(telemetry.get("steer", 0.0))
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
        """Main calculation loop converting telemetry to FFB force (-32767 .. 32767)."""
        dt = max(0.004, min(0.1, float(dt)))
        norm = self.normalize_telemetry(telemetry)
        speed = norm["speed"]
        rpm = norm["rpm"]
        slip = norm["slip"]
        mass = norm["mass"]
        steer = norm["steer"]
        gear = norm["gear"]

        # 1. Fetch active .ql vehicle profile
        veh = self.ql_manager.get_vehicle(self.config.active_ql_vehicle)

        # 2. Advance simulation time step scaled by vehicle speed
        speed_factor = max(0.15, min(4.0, speed / 28.0))
        self.sim_step += dt * 10.0 * speed_factor

        # 3. Kinematics (acceleration & steering angular velocity)
        accel, steer_vel = self.kinematics.update(speed, steer, dt)
        mass_norm, brake_load = VehicleKinematics.calculate_weight_transfer(mass, accel)
        grip_factor = TireModel.calculate_grip_factor(slip)

        # 4. Gear change detection (scaled by vehicle gear shift intensity)
        self.shift_effect.update_gear(gear, speed)
        self.collision_effect.check_impact(accel)

        # 5. Surface resistance & tire slip rumble (.ql surface model)
        terrain_force = 0.0
        if speed > 0.2:
            terrain_obj = self.terrain_registry.get(self.active_terrain_key)
            terrain_force = float(terrain_obj.calculate_force(self.sim_step, speed, slip, mass))
            terrain_force += self.slip_effect.calculate(self.sim_step, slip)

        # 6. Engine vibration (scaled by vehicle cylinder harmonics & vibration scale)
        engine_vibe = self.engine_effect.calculate(self.sim_step, rpm, speed, gear) * veh.engine_vibration_scale

        # 7. Self-centering (aligning torque SAT scaled by power steering boost)
        # Low power steering boost (e.g. C-330) makes wheel heavier, high assist makes it lighter
        assist_factor = max(0.65, 1.45 - (veh.power_steering_boost * 0.45))
        centering = self.centering_effect.calculate(
            steer=steer,
            speed=speed,
            mass_norm=mass_norm,
            brake_load=brake_load,
            grip_factor=grip_factor,
        ) * assist_factor

        # 8. Damping and static tire scrub
        damper_force = self.damper_effect.calculate(speed, steer_vel, mass_norm)

        # 9. Shift kick impulse & collision
        shift_force = (self.shift_effect.calculate(dt) * veh.gear_shift_kick_intensity) + self.collision_effect.calculate(dt)

        # 10. Soft-lock barrier (if active)
        soft_lock_force = self.soft_lock.calculate_barrier_force(steer)

        # 11. Overall gain and low-pass filter
        raw_total = (terrain_force + engine_vibe + centering + damper_force + shift_force + soft_lock_force) * self.overall_gain
        smoothed = self.low_pass.apply(raw_total, dt)

        # 11b. QL VM blend — when a .ffb script is active its output channels
        #      augment (additively) the native Python force pipeline.
        if self._ql_vm and self._ql_vm_enabled:
            self._ql_vm.load_telemetry(norm, dt=dt, sim_time=self.sim_step)
            vm_force = self._ql_vm.execute_update(dt)
            ch = self._ql_vm.output_channels
            # Named channel mixing:
            #   out_force          → replaces raw_total (full override when non-zero)
            #   out_centering      → added to centering (aligning torque trim)
            #   out_engine_vibe    → added to engine vibration channel
            #   out_terrain_rumble → added to terrain channel
            #   out_damper         → added to damper channel
            #   out_event          → transient impulse (bumps, kerbs, shifts)
            if abs(vm_force) > 1.0:
                # Script has an opinion on primary force — blend 60/40 VM/native
                smoothed = smoothed * 0.40 + vm_force * 0.60
            # Additive channels
            smoothed += ch.get("out_centering", 0.0) * self.overall_gain
            smoothed += ch.get("out_engine_vibe", 0.0) * self.overall_gain
            smoothed += ch.get("out_terrain_rumble", 0.0) * self.overall_gain
            smoothed += ch.get("out_damper", 0.0) * self.overall_gain
            smoothed += ch.get("out_event", 0.0) * self.overall_gain

        # 12. Low-Torque Booster for 1.6 - 1.8 Nm steering wheels
        # Elevates subtle road texture, bumps, and resistance while keeping straight-line highway stability
        if self.config.low_torque_boost_enabled and abs(smoothed) > 350.0:
            sign = 1.0 if smoothed >= 0 else -1.0
            excess = abs(smoothed) - 350.0
            norm_val = min(1.0, excess / (self.config.max_force - 350.0))
            # Power curve (gamma 0.72) brings up medium forces by ~40% so sensations are punchy and mega perceptible
            lifted = (norm_val ** 0.72) * (self.config.max_force - 350.0)
            boosted = (350.0 + lifted) * sign * self.config.low_torque_boost_factor
            final_force = boosted
        else:
            final_force = smoothed

        clamped = max(-self.config.max_force, min(self.config.max_force, int(final_force)))

        self._last_breakdown = {
            "terrain": int(terrain_force * self.overall_gain),
            "engine": int(engine_vibe * self.overall_gain),
            "centering": int(centering * self.overall_gain),
            "damper": int(damper_force * self.overall_gain),
            "shift": int(shift_force * self.overall_gain),
            "total": clamped,
        }
        return clamped

    def compute_from_game_frame(self, frame: GameTelemetryFrame, dt: float = 0.02) -> int:
        """Processes a GameTelemetryFrame into a force."""
        if frame.surface_id and frame.surface_id in self.terrain_registry.get_available():
            self.set_terrain(frame.surface_id)
        return self.compute(frame.to_physics_dict(), dt=dt)

    def apply_to_device(self, device_manager: Any, telemetry: dict, dt: float = 0.02) -> int:
        """Sends synthesized force to hardware device manager."""
        force = self.compute(telemetry, dt=dt)
        if device_manager is not None and hasattr(device_manager, "send_constant_force"):
            device_manager.send_constant_force(force)
        return force

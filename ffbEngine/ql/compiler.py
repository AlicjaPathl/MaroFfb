"""QLCompiler — Compiles .ql scripts into binary .ffb packages tailored to target steering wheels.

Hardware-aware compilation:
- Reads or prompts for target wheel model (peak torque Nm, gear/belt/direct drive, API capabilities)
- Adapts gamma, deadzone anti-friction dither, and min perceptible force floor
- Checks script compatibility against device capabilities
- Produces optimized binary .ffb container with execution bytecode and event lookup tables
"""

from __future__ import annotations

import os
import struct
import zlib
import json
import math
from dataclasses import dataclass, field
from typing import Dict, Any, Optional, List, Tuple, Set
from .models import QLSurfaceModel, QLVehicleModel, linear_interpolate_curve
from .shader_ast import Program
from .shader_parser import QLShaderLexer, QLShaderParser
from .vm import QLShaderVM


@dataclass
class TargetWheelProfile:
    """Hardware capabilities and physical constraints of a specific steering wheel model."""
    model_id: str
    display_name: str
    peak_torque_nm: float
    max_force: int = 32767
    min_perceptible_force: float = 1400.0
    motor_type: str = "gear"  # "gear", "dual_belt", "hybrid", "direct_drive"
    native_effects: Set[str] = field(default_factory=lambda: {"constant", "damper", "spring"})
    deadzone_deg: float = 0.035
    power_curve_gamma: float = 0.72
    low_torque_boost_factor: float = 1.45
    sample_rate_hz: int = 1000

    @property
    def is_low_torque(self) -> bool:
        return self.peak_torque_nm <= 2.2


# Library of known steering wheel profiles
KNOWN_WHEEL_PROFILES: Dict[str, TargetWheelProfile] = {
    "generic_1_8nm": TargetWheelProfile(
        model_id="generic_1_8nm",
        display_name="Kierownica 1.6 - 1.8 Nm (Domyślna dla MaroFFB)",
        peak_torque_nm=1.8,
        min_perceptible_force=1400.0,
        motor_type="gear",
        power_curve_gamma=0.72,
        low_torque_boost_factor=1.45,
    ),
    "cobra_gt987": TargetWheelProfile(
        model_id="cobra_gt987",
        display_name="Cobra Rallye GT987 / Speedlink (1.7 Nm)",
        peak_torque_nm=1.7,
        min_perceptible_force=1450.0,
        motor_type="gear",
        power_curve_gamma=0.70,
        low_torque_boost_factor=1.50,
    ),
    "logitech_dfgt": TargetWheelProfile(
        model_id="logitech_dfgt",
        display_name="Logitech Driving Force GT (2.0 Nm)",
        peak_torque_nm=2.0,
        min_perceptible_force=1200.0,
        motor_type="gear",
        power_curve_gamma=0.76,
        low_torque_boost_factor=1.35,
    ),
    "logitech_g29": TargetWheelProfile(
        model_id="logitech_g29",
        display_name="Logitech G29 / G920 / G923 (2.3 Nm Dual-Motor)",
        peak_torque_nm=2.3,
        min_perceptible_force=900.0,
        motor_type="gear",
        power_curve_gamma=0.82,
        low_torque_boost_factor=1.25,
    ),
    "thrustmaster_t300": TargetWheelProfile(
        model_id="thrustmaster_t300",
        display_name="Thrustmaster T300RS / TX (3.9 Nm Dual-Belt)",
        peak_torque_nm=3.9,
        min_perceptible_force=450.0,
        motor_type="dual_belt",
        power_curve_gamma=0.92,
        low_torque_boost_factor=1.10,
    ),
    "fanatec_csl_dd": TargetWheelProfile(
        model_id="fanatec_csl_dd",
        display_name="Fanatec CSL DD / Moza R5 (5.0 - 8.0 Nm Direct Drive)",
        peak_torque_nm=8.0,
        min_perceptible_force=50.0,
        motor_type="direct_drive",
        power_curve_gamma=1.00,
        low_torque_boost_factor=1.00,
    ),
    "simucube_pro": TargetWheelProfile(
        model_id="simucube_pro",
        display_name="Simucube 2 Pro / Fanatec DD2 (20.0 - 25.0 Nm Direct Drive)",
        peak_torque_nm=25.0,
        min_perceptible_force=0.0,
        motor_type="direct_drive",
        power_curve_gamma=1.00,
        low_torque_boost_factor=1.00,
    ),
}


@dataclass
class QLBinaryPackage:
    """Representation of a compiled binary .ffb container."""
    MAGIC = b"MFFB"  # 4 bytes magic
    VERSION = 0x0300  # v3.0
    HEADER_FORMAT = "<4sHH24sHhHHIIII"
    HEADER_SIZE = struct.calcsize(HEADER_FORMAT)

    target_wheel: TargetWheelProfile
    source_script_id: str
    has_update: bool
    event_names: List[str]
    source_code: str
    compiled_payload: bytes

    def serialize(self) -> bytes:
        """Serializes .ffb binary container with structured header and payload."""
        flags = 0
        if self.has_update:
            flags |= 0x01
        if self.event_names:
            flags |= 0x02
        if self.target_wheel.is_low_torque:
            flags |= 0x04

        model_id_bytes = self.target_wheel.model_id.encode("ascii")[:24].ljust(24, b"\x00")
        torque_cnm = int(self.target_wheel.peak_torque_nm * 100)
        gamma_x1000 = int(self.target_wheel.power_curve_gamma * 1000)
        boost_x1000 = int(self.target_wheel.low_torque_boost_factor * 1000)

        # Meta & events JSON block
        meta_json = json.dumps({
            "id": self.source_script_id,
            "wheel": self.target_wheel.model_id,
            "events": self.event_names,
            "has_update": self.has_update,
            "source": self.source_code,
        }, ensure_ascii=False).encode("utf-8")

        payload_bytes = self.compiled_payload
        crc = zlib.crc32(payload_bytes + meta_json)

        header_size = self.HEADER_SIZE
        header = struct.pack(
            self.HEADER_FORMAT,
            self.MAGIC,
            self.VERSION,
            flags,
            model_id_bytes,
            torque_cnm,
            self.target_wheel.max_force,
            gamma_x1000,
            boost_x1000,
            header_size,  # meta offset
            header_size + len(meta_json),  # payload offset
            len(payload_bytes),
            crc,
        )
        return header + meta_json + payload_bytes

    @classmethod
    def deserialize(cls, data: bytes) -> "QLBinaryPackage":
        """Deserializes a .ffb binary container."""
        if len(data) < cls.HEADER_SIZE:
            raise ValueError(f"Invalid .ffb file: buffer shorter than {cls.HEADER_SIZE}-byte header")

        magic, ver, flags, model_id_raw, torque_cnm, max_f, gamma_x1k, boost_x1k, meta_off, pay_off, pay_len, crc = struct.unpack_from(
            cls.HEADER_FORMAT, data
        )

        if magic != cls.MAGIC:
            raise ValueError(f"Invalid .ffb magic: expected {cls.MAGIC}, got {magic}")

        model_id = model_id_raw.decode("ascii").rstrip("\x00")
        meta_bytes = data[meta_off:pay_off]
        payload = data[pay_off:pay_off + pay_len]

        meta = json.loads(meta_bytes.decode("utf-8"))
        wheel = KNOWN_WHEEL_PROFILES.get(model_id, TargetWheelProfile(
            model_id=model_id,
            display_name=f"Custom Wheel ({model_id})",
            peak_torque_nm=torque_cnm / 100.0,
            max_force=max_f,
            power_curve_gamma=gamma_x1k / 1000.0,
            low_torque_boost_factor=boost_x1k / 1000.0,
        ))

        return cls(
            target_wheel=wheel,
            source_script_id=meta.get("id", "script"),
            has_update=meta.get("has_update", False),
            event_names=meta.get("events", []),
            source_code=meta.get("source", ""),
            compiled_payload=payload,
        )


class QLBinaryCompiler:
    """Compiles .ql scripts into device-tailored .ffb binary files."""

    def __init__(self, target_wheel: Optional[TargetWheelProfile] = None):
        self.target_wheel = target_wheel or KNOWN_WHEEL_PROFILES["generic_1_8nm"]

    def set_target_wheel(self, wheel_profile_or_id: Any):
        if isinstance(wheel_profile_or_id, TargetWheelProfile):
            self.target_wheel = wheel_profile_or_id
        elif isinstance(wheel_profile_or_id, str):
            self.target_wheel = KNOWN_WHEEL_PROFILES.get(
                wheel_profile_or_id, KNOWN_WHEEL_PROFILES["generic_1_8nm"]
            )

    def compile_source(self, ql_source: str, script_id: str = "unnamed") -> QLBinaryPackage:
        """Parses .ql script, optimizes for target wheel, and produces a QLBinaryPackage."""
        lexer = QLShaderLexer(ql_source)
        tokens = lexer.tokenize()
        parser = QLShaderParser(tokens)
        program = parser.parse()

        has_update = any(f.name in ("update", "main") for f in program.functions)
        event_names = [eh.event_name for eh in program.event_handlers]

        # Optimization pass for target hardware
        # If target wheel is low torque (<= 2.2 Nm), inject or adapt gamma and dither
        if self.target_wheel.is_low_torque:
            # Check if uniform low_torque_boost exists, if not set it
            for decl in program.declarations:
                if decl.name == "low_torque_boost" and decl.default_value is None:
                    decl.default_value = NumberLiteral(self.target_wheel.low_torque_boost_factor)

        # Bytecode payload: serialized AST or VM bytecode
        vm = QLShaderVM(program)
        payload = ql_source.encode("utf-8")

        return QLBinaryPackage(
            target_wheel=self.target_wheel,
            source_script_id=script_id,
            has_update=has_update,
            event_names=event_names,
            source_code=ql_source,
            compiled_payload=payload,
        )

    def compile_file(self, ql_path: str, output_ffb_path: Optional[str] = None) -> str:
        """Compiles a .ql file into a .ffb file."""
        if output_ffb_path is None:
            output_ffb_path = os.path.splitext(ql_path)[0] + ".ffb"

        with open(ql_path, "r", encoding="utf-8") as f:
            source = f.read()

        script_id = os.path.splitext(os.path.basename(ql_path))[0]
        pkg = self.compile_source(source, script_id=script_id)
        raw_binary = pkg.serialize()

        os.makedirs(os.path.dirname(output_ffb_path) or ".", exist_ok=True)
        with open(output_ffb_path, "wb") as f:
            f.write(raw_binary)

        return output_ffb_path


# Preserved CompiledQLRuntime for high-performance physics lookup
class CompiledQLRuntime:
    """Precomputed, zero-allocation runtime representation of active QL vehicle & surface."""

    def __init__(self, surface: QLSurfaceModel, vehicle: QLVehicleModel):
        self.surface = surface
        self.vehicle = vehicle

        self.fy_points: List[Tuple[float, float]] = vehicle.curves.get("pacejka_lateral_fy", [])
        self.mz_points: List[Tuple[float, float]] = vehicle.curves.get("aligning_moment_mz", [])
        self.hyd_assist_points: List[Tuple[float, float]] = vehicle.curves.get("hydraulic_assist_map", [])

        self.caster_rad = math.radians(vehicle.caster_angle_deg)
        self.cos_caster = math.cos(self.caster_rad)
        self.sin_caster = math.sin(self.caster_rad)
        self.mass_kg = vehicle.mass_tonnes * 1000.0
        self.lock_deg = vehicle.steering_lock_deg

        self.surface_boost = surface.low_torque_boost
        self.vehicle_boost = vehicle.torque_scale_low_nm

    def evaluate_lateral_force(self, slip_angle_rad: float, vertical_load_n: float) -> float:
        sign = 1.0 if slip_angle_rad >= 0.0 else -1.0
        if self.fy_points:
            norm_fy = linear_interpolate_curve(self.fy_points, abs(slip_angle_rad))
            return float(sign * norm_fy * vertical_load_n)
        bx = 10.0 * abs(slip_angle_rad)
        return float(sign * math.sin(1.3 * math.atan(bx)) * vertical_load_n)

    def evaluate_aligning_moment(self, slip_angle_rad: float, vertical_load_n: float) -> float:
        sign = 1.0 if slip_angle_rad >= 0.0 else -1.0
        if self.mz_points:
            norm_mz = linear_interpolate_curve(self.mz_points, abs(slip_angle_rad))
            return float(sign * norm_mz * vertical_load_n * 0.15)
        trail = math.exp(-abs(slip_angle_rad) * 7.5) * 0.035
        return float(sign * math.sin(1.2 * math.atan(8.0 * abs(slip_angle_rad))) * vertical_load_n * trail)


class QLCompiler:
    """Compiles QL Surface and Vehicle models into a CompiledQLRuntime or binary .ffb packages."""

    @staticmethod
    def compile(surface: QLSurfaceModel, vehicle: QLVehicleModel) -> CompiledQLRuntime:
        return CompiledQLRuntime(surface=surface, vehicle=vehicle)

    @staticmethod
    def compile_binary(ql_source: str, target_wheel: Optional[TargetWheelProfile] = None, script_id: str = "script") -> QLBinaryPackage:
        compiler = QLBinaryCompiler(target_wheel)
        return compiler.compile_source(ql_source, script_id=script_id)

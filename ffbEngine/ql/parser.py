"""Parser for .ql (Quantum Layout / QL FFB Script) files.

Supports two formats:
  1. Legacy flat  ``key = value`` config (backwards compat)
  2. New QL script style (C/GLSL/Lua hybrid) with ``uniform float <name> = <val>;``
     In script-mode the file ID comes from ``// ID: <id>`` or the filename.
"""

from __future__ import annotations

import json
import os
import re
from typing import Dict, Any, Union, List, Tuple
from .models import QLSurfaceModel, QLVehicleModel


def _extract_uniform_float(source: str, name: str, default: float = 0.0) -> float:
    """Extracts ``uniform float <name> = <val>;`` from QL script source."""
    pat = re.compile(
        r'uniform\s+float\s+' + re.escape(name) +
        r'\s*=\s*([-+]?[0-9]*\.?[0-9]+(?:[eE][-+]?[0-9]+)?)\s*;',
        re.MULTILINE
    )
    m = pat.search(source)
    return float(m.group(1)) if m else default


def _is_ql_script(text: str) -> bool:
    """Heuristic: file uses full QL script syntax if it has 'in float' or 'uniform float' + 'void update'."""
    return ("in float" in text or "uniform float" in text) and ("void update" in text or "void main" in text)


class QLParser:
    """Reads and writes human-readable .ql configuration and script files."""

    @staticmethod
    def parse_text(text: str) -> Dict[str, Any]:
        """Parses multi-section or flat key=value text into a structured dictionary.
        For full QL scripts, extracts uniform declarations as key-value pairs."""
        text_stripped = text.strip()

        # JSON fallback
        if text_stripped.startswith("{") and text_stripped.endswith("}"):
            try:
                return json.loads(text_stripped)
            except Exception:
                pass

        # QL Script mode — extract uniforms and metadata from comments
        if _is_ql_script(text):
            data: Dict[str, Any] = {}

            # Try extracting "ID: <id>" from first comment lines
            id_match = re.search(r'//.*?ID:\s*(\S+)', text)
            if id_match:
                data["id"] = id_match.group(1)

            # Try extracting name from "// QL Surface Script — <Name>" or "// QL Vehicle Script — <Name>"
            name_match = re.search(r'//\s+QL\s+(?:Surface|Vehicle)\s+Script\s+[—\-]+\s+(.+)', text)
            if name_match:
                data["name"] = name_match.group(1).strip()

            # Category from "// Category: <cat>"
            cat_match = re.search(r'//.*?Category:\s*(\S+)', text)
            if cat_match:
                data["category"] = cat_match.group(1)

            # Extract all uniform float declarations
            for m in re.finditer(
                r'uniform\s+float\s+(\w+)\s*=\s*([-+]?[0-9]*\.?[0-9]+(?:[eE][-+]?[0-9]+)?)\s*;',
                text
            ):
                data[m.group(1)] = float(m.group(2))

            return data

        # Legacy key = value format
        data: Dict[str, Any] = {}
        current_section = "root"
        lines = text.splitlines()
        in_multiline_array = False
        array_buffer: List[str] = []
        array_key = ""

        for line in lines:
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or stripped.startswith("//"):
                continue
            if in_multiline_array:
                array_buffer.append(stripped)
                if stripped.endswith("]") or stripped.endswith("],"):
                    in_multiline_array = False
                    parsed_array = QLParser._parse_array_block("".join(array_buffer))
                    target_dict = data if current_section == "root" else data.setdefault(current_section, {})
                    target_dict[array_key] = parsed_array
                continue
            if stripped.startswith("[") and stripped.endswith("]"):
                current_section = stripped[1:-1].strip()
                if current_section not in data:
                    data[current_section] = {}
                continue
            if "=" in stripped:
                k_part, v_part = stripped.split("=", 1)
                k = k_part.strip()
                v = v_part.split("#", 1)[0].split("//", 1)[0].strip()
                if v.startswith("[") and not (v.endswith("]") or v.endswith("],")):
                    in_multiline_array = True
                    array_buffer = [v]
                    array_key = k
                    continue
                parsed_val = QLParser._parse_value(v)
                target_dict = data if current_section == "root" else data.setdefault(current_section, {})
                target_dict[k] = parsed_val
                if current_section == "meta" and k in ("id", "name", "category"):
                    data[k] = parsed_val

        return data

    @staticmethod
    def _parse_value(v: str) -> Any:
        if not v:
            return ""
        if v.startswith("[") and v.endswith("]"):
            return QLParser._parse_array_block(v)
        lower = v.lower()
        if lower in ("true", "yes", "on"):
            return True
        if lower in ("false", "no", "off"):
            return False
        try:
            if "." in v or "e" in lower:
                return float(v)
            return int(v)
        except ValueError:
            if (v.startswith('"') and v.endswith('"')) or (v.startswith("'") and v.endswith("'")):
                return v[1:-1]
            return v

    @staticmethod
    def _parse_array_block(arr_str: str) -> Any:
        pairs = re.findall(
            r'\[\s*([-+]?[0-9]*\.?[0-9]+(?:[eE][-+]?[0-9]+)?)\s*,\s*([-+]?[0-9]*\.?[0-9]+(?:[eE][-+]?[0-9]+)?)\s*\]',
            arr_str
        )
        if pairs:
            return [(float(x), float(y)) for x, y in pairs]
        clean = arr_str.strip("[] ,")
        items = [i.strip() for i in clean.split(",") if i.strip()]
        result = []
        for it in items:
            try:
                result.append(float(it) if "." in it else int(it))
            except ValueError:
                result.append(it)
        return result

    @classmethod
    def load_surface(cls, filepath: str) -> QLSurfaceModel:
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()
        data = cls.parse_text(content)
        if "id" not in data:
            data["id"] = os.path.splitext(os.path.basename(filepath))[0]

        # Map new QL uniform names to QLSurfaceModel field names
        field_map = {
            "r_freq": "roughness_freq",
            "r_amp":  "roughness_amp",
            "b_freq": "bump_freq",
            "b_amp":  "bump_amp",
            "slip_thr":  "slip_loss_threshold",
            "slip_amp":  "slip_rumble_amp",
            "slip_freq": "slip_rumble_freq",
            "lt_boost":  "low_torque_boost",
            "drag":      "drag_factor",
        }
        for src, dst in field_map.items():
            if src in data and dst not in data:
                data[dst] = data[src]

        surf = QLSurfaceModel.from_dict(data)

        # Always try to compile VM from full QL scripts
        if _is_ql_script(content) or "out_force" in content:
            try:
                from .vm import QLShaderVM
                surf.shader_vm = QLShaderVM.from_source(content)
            except Exception:
                pass
        return surf

    @classmethod
    def load_vehicle(cls, filepath: str) -> QLVehicleModel:
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()
        data = cls.parse_text(content)
        if "id" not in data:
            data["id"] = os.path.splitext(os.path.basename(filepath))[0]

        # Map new QL uniform names to QLVehicleModel field names
        field_map = {
            "weight_t":       "mass_tonnes",
            "cylinders":      "engine_cylinders",
            "ps_boost":       "power_steering_boost",
            "lt_boost":       "torque_scale_low_nm",
            "steer_lock_deg": "steering_lock_deg",
            "vibe_scale":     "engine_vibration_scale",
            "gear_kick":      "gear_shift_kick_intensity",
        }
        for src, dst in field_map.items():
            if src in data and dst not in data:
                data[dst] = data[src]

        veh = QLVehicleModel.from_dict(data)

        if _is_ql_script(content) or "out_force" in content:
            try:
                from .vm import QLShaderVM
                veh.shader_vm = QLShaderVM.from_source(content)
            except Exception:
                pass
        return veh

    @classmethod
    def save_surface(cls, surface: QLSurfaceModel, filepath: str) -> None:
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(surface.to_ql_string())

    @classmethod
    def save_vehicle(cls, vehicle: QLVehicleModel, filepath: str) -> None:
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(vehicle.to_ql_string())

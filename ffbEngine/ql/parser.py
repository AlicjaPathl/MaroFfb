"""Parser for .ql (Quantum Layout) physics definition files.

Supports:
- Legacy flat key = value formats
- Multi-section schemas [section_name], [curve:name], [game_adapter:name]
- Multi-line floating point 2D spline curves [[x0, y0], [x1, y1], ...]
- JSON and INI hybrid structures
"""

from __future__ import annotations

import json
import os
import re
from typing import Dict, Any, Union, List, Tuple
from .models import QLSurfaceModel, QLVehicleModel


class QLParser:
    """Reads and writes human-readable .ql configuration files."""

    @staticmethod
    def parse_text(text: str) -> Dict[str, Any]:
        """Parses multi-section or flat key=value text into a structured dictionary."""
        text = text.strip()
        if text.startswith("{") and text.endswith("}"):
            try:
                return json.loads(text)
            except Exception:
                pass

        data: Dict[str, Any] = {}
        current_section = "root"
        lines = text.splitlines()

        in_multiline_array = False
        array_buffer: List[str] = []
        array_key = ""

        for line in lines:
            stripped = line.strip()

            # Skip empty lines & full comment lines
            if not stripped or stripped.startswith("#") or stripped.startswith("//"):
                continue

            # Multiline array reading
            if in_multiline_array:
                array_buffer.append(stripped)
                if stripped.endswith("]") or stripped.endswith("],"):
                    in_multiline_array = False
                    parsed_array = QLParser._parse_array_block("".join(array_buffer))
                    target_dict = data if current_section == "root" else data.setdefault(current_section, {})
                    target_dict[array_key] = parsed_array
                continue

            # Section header [section_name]
            if stripped.startswith("[") and stripped.endswith("]"):
                current_section = stripped[1:-1].strip()
                if current_section not in data:
                    data[current_section] = {}
                continue

            # Key-value pair
            if "=" in stripped:
                # Strip inline comment if not part of quotes
                k_part, v_part = stripped.split("=", 1)
                k = k_part.strip()
                v = v_part.split("#", 1)[0].split("//", 1)[0].strip()

                # Check if this initiates a multiline array
                if v.startswith("[") and not (v.endswith("]") or v.endswith("],")):
                    in_multiline_array = True
                    array_buffer = [v]
                    array_key = k
                    continue

                parsed_val = QLParser._parse_value(v)
                target_dict = data if current_section == "root" else data.setdefault(current_section, {})
                target_dict[k] = parsed_val

                # For convenience, also place metadata at root
                if current_section == "meta" and k in ("id", "name", "category"):
                    data[k] = parsed_val

        return data

    @staticmethod
    def _parse_value(v: str) -> Any:
        """Parses string value into appropriate Python primitive or curve point array."""
        if not v:
            return ""

        # Inline curve points [[x0, y0], ...]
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
            # String value, strip optional quotes
            if (v.startswith('"') and v.endswith('"')) or (v.startswith("'") and v.endswith("'")):
                return v[1:-1]
            return v

    @staticmethod
    def _parse_array_block(arr_str: str) -> Any:
        """Parses array string representation like [[0.0, 1.0], [0.1, 0.9]]."""
        # Look for [x, y] pairs
        pairs = re.findall(r"\[\s*([-+]?[0-9]*\.?[0-9]+(?:[eE][-+]?[0-9]+)?)\s*,\s*([-+]?[0-9]*\.?[0-9]+(?:[eE][-+]?[0-9]+)?)\s*\]", arr_str)
        if pairs:
            return [(float(x), float(y)) for x, y in pairs]

        # Single list of values [a, b, c]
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
        surf = QLSurfaceModel.from_dict(data)

        # Compile optional C/Shader physics kernel
        if "void main" in content or "out_force" in content:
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
        veh = QLVehicleModel.from_dict(data)

        # Compile optional C/Shader physics kernel
        if "void main" in content or "out_force" in content:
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

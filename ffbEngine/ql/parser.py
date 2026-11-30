"""Parser for .ql (Quantum Layout) physics definition files."""

import json
import os
from typing import Dict, Any, Union
from .models import QLSurfaceModel, QLVehicleModel


class QLParser:
    """Reads and writes human-readable .ql configuration files."""

    @staticmethod
    def parse_text(text: str) -> Dict[str, Any]:
        """Parses key = value lines or JSON formatted text."""
        text = text.strip()
        if text.startswith("{") and text.endswith("}"):
            try:
                return json.loads(text)
            except Exception:
                pass

        data: Dict[str, Any] = {}
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith("#") or line.startswith("//"):
                continue
            if "=" in line:
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip()
                # Parse types
                if v.lower() in ("true", "yes", "on"):
                    data[k] = True
                elif v.lower() in ("false", "no", "off"):
                    data[k] = False
                else:
                    try:
                        if "." in v:
                            data[k] = float(v)
                        else:
                            data[k] = int(v)
                    except ValueError:
                        data[k] = v
        return data

    @classmethod
    def load_surface(cls, filepath: str) -> QLSurfaceModel:
        with open(filepath, "r", encoding="utf-8") as f:
            data = cls.parse_text(f.read())
        if "id" not in data:
            data["id"] = os.path.splitext(os.path.basename(filepath))[0]
        return QLSurfaceModel.from_dict(data)

    @classmethod
    def load_vehicle(cls, filepath: str) -> QLVehicleModel:
        with open(filepath, "r", encoding="utf-8") as f:
            data = cls.parse_text(f.read())
        if "id" not in data:
            data["id"] = os.path.splitext(os.path.basename(filepath))[0]
        return QLVehicleModel.from_dict(data)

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

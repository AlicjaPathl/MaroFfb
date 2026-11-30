"""QLMigrator — Batch migration tool to convert legacy key=value .ql files to Multi-Section v3.0 format.
"""

from __future__ import annotations

import os
import sys
from typing import Dict, Any, List


class QLMigrator:
    """Migrates legacy .ql files into structured multi-section .ql files."""

    SURFACE_KEYS = {
        "friction_static",
        "friction_kinetic",
        "roughness_frequency_hz",
        "roughness_amplitude",
        "bump_frequency_hz",
        "bump_amplitude",
        "sink_depth_factor",
        "slip_threshold",
    }

    VEHICLE_KEYS = {
        "mass_tonnes",
        "wheelbase_m",
        "front_axle_load_ratio",
        "caster_angle_deg",
        "kingpin_angle_deg",
        "power_steering_boost",
        "power_steering_assist_ratio",
        "steering_lock_deg",
        "engine_cylinders",
        "engine_idle_rpm",
        "engine_vibration_scale",
        "gear_shift_kick_intensity",
    }

    LOW_TORQUE_KEYS = {
        "low_torque_boost",
        "torque_scale_low_nm",
        "min_force_floor",
        "power_curve_gamma",
    }

    def migrate_content(self, raw_content: str, is_vehicle: bool = False) -> str:
        lines = raw_content.splitlines()
        meta_dict = {}
        main_dict = {}
        lt_dict = {}
        custom_dict = {}

        for line in lines:
            s = line.strip()
            if not s or s.startswith("#") or s.startswith("["):
                continue
            if "=" in s:
                k, v = [p.strip() for p in s.split("=", 1)]
                if k in ("id", "name", "category"):
                    meta_dict[k] = v
                elif is_vehicle and k in self.VEHICLE_KEYS:
                    main_dict[k] = v
                elif not is_vehicle and k in self.SURFACE_KEYS:
                    main_dict[k] = v
                elif k in self.LOW_TORQUE_KEYS:
                    lt_dict[k] = v
                else:
                    custom_dict[k] = v

        # Construct migrated output
        out = []
        out.append(f"# MaroFFB Quantum Layout (.ql) v3.0 Migrated Definition")
        out.append(f"# Model: {meta_dict.get('name', 'Unknown')}\n")

        out.append("[meta]")
        for k, v in meta_dict.items():
            out.append(f"{k} = {v}")
        out.append("version = 3.0.0")
        out.append(f"schema = quantum_layout_v3_{'vehicle' if is_vehicle else 'surface'}")
        out.append("")

        section_name = "vehicle" if is_vehicle else "surface"
        out.append(f"[{section_name}]")
        for k, v in main_dict.items():
            out.append(f"{k} = {v}")
        out.append("")

        if lt_dict:
            out.append("[low_torque_optimization]")
            for k, v in lt_dict.items():
                out.append(f"{k} = {v}")
            out.append("")

        if custom_dict:
            out.append("[custom_parameters]")
            for k, v in custom_dict.items():
                out.append(f"{k} = {v}")
            out.append("")

        return "\n".join(out)

    def migrate_file(self, file_path: str, overwrite: bool = False) -> str:
        is_vehicle = "vehicles" in file_path
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()

        # If already multi-section, skip
        if "[meta]" in content:
            return content

        migrated = self.migrate_content(content, is_vehicle=is_vehicle)
        if overwrite:
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(migrated)
        return migrated


def main():
    if len(sys.argv) < 2:
        print("Usage: python -m ffbEngine.qlScripts.migrator <file_or_dir> [--write]")
        sys.exit(1)

    target = sys.argv[1]
    overwrite = "--write" in sys.argv
    migrator = QLMigrator()

    if os.path.isfile(target):
        out = migrator.migrate_file(target, overwrite=overwrite)
        if not overwrite:
            print(out)
        else:
            print(f"Migrated {target}")
    elif os.path.isdir(target):
        count = 0
        for root, _, files in os.walk(target):
            for f in files:
                if f.endswith(".ql"):
                    fp = os.path.join(root, f)
                    migrator.migrate_file(fp, overwrite=overwrite)
                    count += 1
        print(f"Processed {count} .ql files (write={overwrite})")


if __name__ == "__main__":
    main()

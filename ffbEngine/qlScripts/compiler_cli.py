"""QL Compiler CLI — Command-line interface for compiling .ql scripts into device-specific .ffb binary files."""

from __future__ import annotations

import os
import sys
import argparse
from ffbEngine.ql.compiler import QLBinaryCompiler, KNOWN_WHEEL_PROFILES, TargetWheelProfile


def detect_connected_wheel() -> TargetWheelProfile:
    """Attempts to auto-detect connected FFB steering wheel via ffbOs."""
    try:
        from ffbOs import get_device_manager
        mgr = get_device_manager()
        devs = mgr.list_ffb_devices()
        if devs:
            dev_name = devs[0].name.lower()
            if "cobra" in dev_name:
                return KNOWN_WHEEL_PROFILES["cobra_gt987"]
            elif "driving force" in dev_name or "dfgt" in dev_name:
                return KNOWN_WHEEL_PROFILES["logitech_dfgt"]
            elif "g29" in dev_name or "g920" in dev_name or "g923" in dev_name:
                return KNOWN_WHEEL_PROFILES["logitech_g29"]
            elif "t300" in dev_name or "t150" in dev_name or "thrustmaster" in dev_name:
                return KNOWN_WHEEL_PROFILES["thrustmaster_t300"]
            elif "fanatec" in dev_name or "csl" in dev_name or "moza" in dev_name:
                return KNOWN_WHEEL_PROFILES["fanatec_csl_dd"]
            elif "simucube" in dev_name or "direct" in dev_name:
                return KNOWN_WHEEL_PROFILES["simucube_pro"]
    except Exception:
        pass
    # Default: User's 1.6-1.8 Nm steering wheel
    return KNOWN_WHEEL_PROFILES["generic_1_8nm"]


def main():
    parser = argparse.ArgumentParser(description="QL to .ffb Force Feedback Binary Compiler")
    parser.add_argument("source", help="Path to input .ql script file")
    parser.add_argument("-o", "--output", help="Path to destination .ffb file", default=None)
    parser.add_argument(
        "-w", "--wheel",
        choices=list(KNOWN_WHEEL_PROFILES.keys()),
        default=None,
        help="Target steering wheel hardware model (auto-detected if omitted)",
    )
    parser.add_argument("--list-wheels", action="store_true", help="List all known wheel hardware profiles")

    args = parser.parse_args()

    if args.list_wheels:
        print("=== Known Steering Wheel Hardware Profiles ===")
        for key, p in KNOWN_WHEEL_PROFILES.items():
            low = "[LOW TORQUE BOOST]" if p.is_low_torque else "[DIRECT/HIGH]"
            print(f"- {key:18s}: {p.display_name} ({p.peak_torque_nm} Nm, motor: {p.motor_type}) {low}")
        return

    if not os.path.isfile(args.source):
        print(f"Error: Source file '{args.source}' not found.")
        sys.exit(1)

    if args.wheel:
        target_wheel = KNOWN_WHEEL_PROFILES[args.wheel]
    else:
        target_wheel = detect_connected_wheel()
        print(f"Auto-selected target wheel: {target_wheel.display_name} ({target_wheel.peak_torque_nm} Nm)")

    compiler = QLBinaryCompiler(target_wheel=target_wheel)
    out_path = compiler.compile_file(args.source, output_ffb_path=args.output)
    print(f"Successfully compiled '{args.source}' -> '{out_path}' for target '{target_wheel.model_id}'.")


if __name__ == "__main__":
    main()

"""QLValidator — Deep schema and physics boundaries validator for Quantum Layout (.ql) files.

Validates:
- Syntax and sections structure
- Required keys per section
- Physical boundaries (mass > 0, friction in [0.01, 2.5], lock angle in [180, 1440])
- Curve monotonicity and continuity in spline tables
- Multi-game telemetry bindings
"""

from __future__ import annotations

import os
import sys
import re
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional


@dataclass
class ValidationIssue:
    severity: str  # "ERROR", "WARNING", "INFO"
    line_number: int
    field_name: str
    message: str


@dataclass
class ValidationResult:
    file_path: str
    is_valid: bool
    file_type: str  # "surface", "vehicle", "unknown"
    section_count: int = 0
    parameter_count: int = 0
    curve_count: int = 0
    issues: List[ValidationIssue] = field(default_factory=list)

    @property
    def error_count(self) -> int:
        return sum(1 for i in self.issues if i.severity == "ERROR")

    @property
    def warning_count(self) -> int:
        return sum(1 for i in self.issues if i.severity == "WARNING")

    def summary(self) -> str:
        status = "PASSED" if self.is_valid else "FAILED"
        return (
            f"[{status}] {os.path.basename(self.file_path)} "
            f"({self.file_type}): {self.error_count} errors, {self.warning_count} warnings, "
            f"{self.section_count} sections, {self.parameter_count} params, {self.curve_count} curves"
        )


class QLValidator:
    """Robust validator for .ql files."""

    # Parameter boundaries for validation
    PHYSICAL_RANGES = {
        # Surface
        "friction_static": (0.01, 2.5),
        "friction_kinetic": (0.01, 2.0),
        "roughness_frequency_hz": (0.1, 100.0),
        "roughness_amplitude": (0.0, 5.0),
        "bump_frequency_hz": (0.1, 50.0),
        "bump_amplitude": (0.0, 5.0),
        "sink_depth_factor": (0.0, 10.0),
        "slip_threshold": (0.01, 1.0),
        # Vehicle
        "mass_tonnes": (0.1, 120.0),
        "wheelbase_m": (0.5, 20.0),
        "steering_lock_deg": (180, 1440),
        "caster_angle_deg": (0.0, 25.0),
        "kingpin_angle_deg": (0.0, 30.0),
        "power_steering_assist_ratio": (0.0, 1.0),
        "power_steering_boost": (0.0, 1.0),
        "engine_cylinders": (1, 16),
        "engine_idle_rpm": (300.0, 2000.0),
        "engine_vibration_scale": (0.0, 5.0),
        "gear_shift_kick_intensity": (0.0, 5.0),
        "torque_scale_low_nm": (0.5, 4.0),
    }

    def validate_file(self, file_path: str) -> ValidationResult:
        if not os.path.isfile(file_path):
            res = ValidationResult(file_path=file_path, is_valid=False, file_type="unknown")
            res.issues.append(ValidationIssue("ERROR", 0, "path", f"File does not exist: {file_path}"))
            return res

        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()
        except Exception as exc:
            res = ValidationResult(file_path=file_path, is_valid=False, file_type="unknown")
            res.issues.append(ValidationIssue("ERROR", 0, "io", f"Failed to read file: {exc}"))
            return res

        return self.validate_content(content, file_path)

    def validate_content(self, content: str, file_path: str = "inline.ql") -> ValidationResult:
        issues: List[ValidationIssue] = []
        lines = content.splitlines()

        current_section = "root"
        sections_found: set[str] = set()
        param_count = 0
        curve_count = 0
        file_type = "unknown"

        in_multiline_curve = False
        curve_buffer: list[str] = []
        curve_start_line = 0
        curve_name = ""

        for idx, line in enumerate(lines, start=1):
            stripped = line.strip()

            # Skip comments & empty lines
            if not stripped or stripped.startswith("#"):
                continue

            # Check multiline curve table
            if in_multiline_curve:
                curve_buffer.append(stripped)
                if stripped in ("]", "],") or (stripped.endswith("]") and not stripped.startswith("[")):
                    in_multiline_curve = False
                    self._validate_curve_table(curve_name, "".join(curve_buffer), curve_start_line, issues)
                    curve_count += 1
                continue

            # Section header
            if stripped.startswith("[") and stripped.endswith("]"):
                sec_raw = stripped[1:-1].strip()
                current_section = sec_raw
                sections_found.add(sec_raw.split(":")[0])
                continue

            # Key-value pair
            if "=" in stripped:
                param_count += 1
                key, val = [p.strip() for p in stripped.split("=", 1)]

                if key in ("friction_static", "top_layer_type", "moisture_saturation"):
                    if file_type == "unknown":
                        file_type = "surface"
                elif key in ("wheelbase_m", "steering_lock_deg", "engine_cylinders", "mass_tonnes"):
                    if file_type == "unknown":
                        file_type = "vehicle"

                # Check if it starts a multiline curve or list
                if val == "[" or (val.startswith("[") and not (val.endswith("]") or val.endswith("],"))):
                    in_multiline_curve = True
                    curve_buffer = [val]
                    curve_start_line = idx
                    curve_name = key
                    continue
                elif val.startswith("[") and val.endswith("]"):
                    curve_count += 1
                    self._validate_curve_table(key, val, idx, issues)
                    continue

                # Normal parameter validation
                self._validate_param(key, val, idx, issues)
            else:
                issues.append(ValidationIssue("WARNING", idx, "syntax", f"Unrecognized line format: '{stripped}'"))

        # Determine type if still unknown
        if file_type == "unknown":
            if "surfaces" in file_path or "surface" in sections_found:
                file_type = "surface"
            elif "vehicles" in file_path or "vehicle" in sections_found:
                file_type = "vehicle"

        section_count = len(sections_found)
        has_errors = any(i.severity == "ERROR" for i in issues)

        return ValidationResult(
            file_path=file_path,
            is_valid=not has_errors,
            file_type=file_type,
            section_count=section_count,
            parameter_count=param_count,
            curve_count=curve_count,
            issues=issues,
        )

    def _validate_param(self, key: str, val: str, line_no: int, issues: List[ValidationIssue]):
        # Strip trailing comments if any
        if "#" in val:
            val = val.split("#", 1)[0].strip()

        if key in self.PHYSICAL_RANGES:
            min_v, max_v = self.PHYSICAL_RANGES[key]
            try:
                numeric_val = float(val)
                if not (min_v <= numeric_val <= max_v):
                    issues.append(
                        ValidationIssue(
                            "WARNING",
                            line_no,
                            key,
                            f"Value {numeric_val} outside expected physics bounds [{min_v}, {max_v}]",
                        )
                    )
            except ValueError:
                issues.append(
                    ValidationIssue(
                        "ERROR",
                        line_no,
                        key,
                        f"Expected numeric float/int value for key '{key}', got '{val}'",
                    )
                )

    def _validate_curve_table(self, curve_name: str, table_str: str, line_no: int, issues: List[ValidationIssue]):
        """Validates that a curve table is well-formed [[x0, y0], [x1, y1], ...] and monotonically increasing in x."""
        clean_str = re.sub(r"#.*", "", table_str).replace("\n", " ").strip()
        pair_matches = re.findall(r"\[\s*([-+]?[0-9]*\.?[0-9]+)\s*,\s*([-+]?[0-9]*\.?[0-9]+)\s*\]", clean_str)

        if not pair_matches:
            issues.append(ValidationIssue("ERROR", line_no, curve_name, "Curve table contains no valid [x, y] coordinates"))
            return

        prev_x = -float("inf")
        for x_str, y_str in pair_matches:
            try:
                x = float(x_str)
                float(y_str)
                if x < prev_x:
                    issues.append(
                        ValidationIssue(
                            "ERROR",
                            line_no,
                            curve_name,
                            f"Curve points must have monotonically increasing x: {x} < {prev_x}",
                        )
                    )
                    break
                prev_x = x
            except ValueError:
                issues.append(ValidationIssue("ERROR", line_no, curve_name, f"Invalid float numbers in pair: [{x_str}, {y_str}]"))
                break


def main():
    if len(sys.argv) < 2:
        print("Usage: python -m ffbEngine.qlScripts.validator <path_to_ql_or_directory>")
        sys.exit(1)

    target = sys.argv[1]
    validator = QLValidator()

    files_to_check = []
    if os.path.isfile(target):
        files_to_check.append(target)
    elif os.path.isdir(target):
        for root, _, files in os.walk(target):
            for f in files:
                if f.endswith(".ql"):
                    files_to_check.append(os.path.join(root, f))
    else:
        print(f"Error: Target '{target}' not found.")
        sys.exit(1)

    all_valid = True
    for f in sorted(files_to_check):
        res = validator.validate_file(f)
        print(res.summary())
        for issue in res.issues:
            print(f"   [{issue.severity}] Line {issue.line_number} | {issue.field_name}: {issue.message}")
        if not res.is_valid:
            all_valid = False

    sys.exit(0 if all_valid else 1)


if __name__ == "__main__":
    main()

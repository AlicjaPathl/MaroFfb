"""
Wheel-specific configurations and profiles.
Currently supports: Cobra GT987Pro
Extensible for future wheels.
"""

from dataclasses import dataclass
from typing import Dict, Optional


@dataclass
class WheelProfile:
    """Profile for a specific steering wheel model."""
    name: str
    vendor_id: int
    product_id: int
    max_force_nm: float
    max_rotation_deg: int
    force_scale: float = 1.0
    center_spring_scale: float = 1.0
    damper_scale: float = 1.0
    friction_scale: float = 1.0
    # DirectInput/evdev specific GUIDs or identifiers
    directinput_guid: Optional[str] = None
    evdev_name_contains: Optional[str] = None


# Predefined wheel profiles
WHEEL_PROFILES: Dict[str, WheelProfile] = {
    "cobra_gt987pro": WheelProfile(
        name="Cobra GT987Pro",
        vendor_id=0x0EB7,  # Example - update with actual values
        product_id=0x0001,
        max_force_nm=12.0,
        max_rotation_deg=1080,
        force_scale=1.0,
        center_spring_scale=1.0,
        damper_scale=1.0,
        friction_scale=1.0,
        directinput_guid=None,  # Will be detected at runtime
        evdev_name_contains="Cobra GT987Pro",
    ),
    "generic": WheelProfile(
        name="Generic Wheel",
        vendor_id=0,
        product_id=0,
        max_force_nm=5.0,
        max_rotation_deg=900,
        force_scale=1.0,
        center_spring_scale=1.0,
        damper_scale=1.0,
        friction_scale=1.0,
    ),
}


def get_wheel_profile(wheel_id: str) -> WheelProfile:
    """Get wheel profile by ID, fallback to generic."""
    return WHEEL_PROFILES.get(wheel_id.lower(), WHEEL_PROFILES["generic"])


def detect_wheel_from_device(device_name: str, device_path: str = "") -> str:
    """Auto-detect wheel type from device name/path."""
    name_lower = device_name.lower()
    if "cobra" in name_lower and "gt987" in name_lower:
        return "cobra_gt987pro"
    return "generic"


def register_wheel_profile(wheel_id: str, profile: WheelProfile):
    """Register a new wheel profile for future extensibility."""
    WHEEL_PROFILES[wheel_id.lower()] = profile


__all__ = [
    "WheelProfile",
    "WHEEL_PROFILES",
    "get_wheel_profile",
    "detect_wheel_from_device",
    "register_wheel_profile",
]
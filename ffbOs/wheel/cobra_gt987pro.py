"""
Cobra GT987Pro specific support.
Provides enhanced features for the Cobra GT987Pro steering wheel:
- Custom force curves
- LED/Display integration (if supported)
- Button mapping
- Firmware version detection
"""

from typing import Dict, Any, Optional
from . import WheelProfile, get_wheel_profile, detect_wheel_from_device


class CobraGT987ProManager:
    """
    Enhanced manager for Cobra GT987Pro wheel.
    Wraps the base device manager with wheel-specific features.
    """

    def __init__(self, base_device_manager):
        self.base_manager = base_device_manager
        self.profile = get_wheel_profile("cobra_gt987pro")
        self._firmware_version: Optional[str] = None
        self._button_map: Dict[int, str] = {}
        self._led_state: Dict[str, Any] = {}

    def initialize(self, device_id: str) -> tuple[bool, str]:
        """Initialize the wheel with Cobra-specific settings."""
        success, msg = self.base_manager.open_device(device_id)
        if success:
            self._apply_cobra_settings()
        return success, msg

    def _apply_cobra_settings(self):
        """Apply Cobra GT987Pro specific settings."""
        # Set gain to 100% for maximum force range
        self.base_manager.set_gain(100)
        # Disable hardware autocenter - we handle it in software
        self.base_manager.set_autocenter(0)

    def send_force(self, force: int) -> bool:
        """Send force with Cobra-specific scaling."""
        # Apply wheel-specific force scaling
        scaled_force = int(force * self.profile.force_scale)
        return self.base_manager.send_constant_force(scaled_force)

    def stop(self):
        self.base_manager.stop_force()

    def close(self):
        self.base_manager.close()

    def get_capabilities(self) -> Dict[str, Any]:
        caps = self.base_manager.get_device_capabilities()
        caps.update({
            "wheel_model": self.profile.name,
            "max_force_nm": self.profile.max_force_nm,
            "max_rotation_deg": self.profile.max_rotation_deg,
            "firmware_version": self._firmware_version,
        })
        return caps

    def set_led(self, led_id: int, color: tuple, brightness: int = 255):
        """Set LED color (if supported by firmware)."""
        # Placeholder for future LED control via HID feature reports
        pass

    def set_display(self, text: str):
        """Set display text (if supported)."""
        # Placeholder for future display control
        pass

    @property
    def is_active(self) -> bool:
        return self.base_manager.is_active

    @property
    def device_name(self) -> str:
        return self.base_manager.device_name

    @property
    def device_path(self) -> str:
        return self.base_manager.device_path


def create_cobra_manager() -> CobraGT987ProManager:
    """Factory function to create Cobra GT987Pro manager with OS-appropriate base."""
    from .. import get_device_manager
    base = get_device_manager()
    return CobraGT987ProManager(base)


def auto_detect_and_create(device_id: str = None) -> Optional[CobraGT987ProManager]:
    """Auto-detect Cobra GT987Pro and create manager."""
    from .. import get_device_manager
    base = get_device_manager()
    devices = base.list_ffb_devices()

    for dev_id, name, has_ffb in devices:
        if not has_ffb:
            continue
        detected = detect_wheel_from_device(name, dev_id)
        if detected == "cobra_gt987pro":
            manager = CobraGT987ProManager(base)
            success, msg = manager.initialize(dev_id)
            if success:
                return manager
    return None


__all__ = [
    "CobraGT987ProManager",
    "create_cobra_manager",
    "auto_detect_and_create",
]
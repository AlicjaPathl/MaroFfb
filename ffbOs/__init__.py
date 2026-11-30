from abc import ABC, abstractmethod
from typing import List, Tuple, Dict, Any, Optional
import platform


class BaseDeviceManager(ABC):
    """Abstract base class for FFB device managers."""

    @abstractmethod
    def list_ffb_devices(self) -> List[Tuple[str, str, bool]]:
        """Return list of (device_id, device_name, has_ffb)."""
        pass

    @abstractmethod
    def open_device(self, device_id: str) -> Tuple[bool, str]:
        """Open a device for FFB. Returns (success, message)."""
        pass

    @abstractmethod
    def close(self):
        """Close the device."""
        pass

    @abstractmethod
    def send_constant_force(self, level: int) -> bool:
        """Send constant force to device. Level: -32767 to 32767."""
        pass

    @abstractmethod
    def stop_force(self):
        """Stop all forces."""
        pass

    @abstractmethod
    def get_device_capabilities(self) -> Dict[str, Any]:
        """Get device capabilities."""
        pass

    @abstractmethod
    def set_gain(self, percent: int) -> bool:
        """Set global gain (0-100%)."""
        pass

    @abstractmethod
    def set_autocenter(self, percent: int) -> bool:
        """Set autocenter (0-100%)."""
        pass

    @property
    @abstractmethod
    def is_active(self) -> bool:
        pass

    @property
    @abstractmethod
    def device_name(self) -> str:
        pass

    @property
    @abstractmethod
    def device_path(self) -> str:
        pass


def get_device_manager() -> BaseDeviceManager:
    """Factory function to get the appropriate device manager for the current OS."""
    system = platform.system()
    if system == "Windows":
        from .windows import WindowsDeviceManager
        return WindowsDeviceManager()
    else:
        from .linux import LinuxDeviceManager
        return LinuxDeviceManager()


# Wheel support
from .wheel import (
    WheelProfile,
    WHEEL_PROFILES,
    get_wheel_profile,
    detect_wheel_from_device,
    register_wheel_profile,
)

from .wheel.cobra_gt987pro import (
    CobraGT987ProManager,
    create_cobra_manager,
    auto_detect_and_create,
)


__all__ = [
    "BaseDeviceManager",
    "get_device_manager",
    # Wheel support
    "WheelProfile",
    "WHEEL_PROFILES",
    "get_wheel_profile",
    "detect_wheel_from_device",
    "register_wheel_profile",
    # Cobra GT987Pro
    "CobraGT987ProManager",
    "create_cobra_manager",
    "auto_detect_and_create",
]
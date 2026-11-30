"""MaroFFB OS & I/O Engine: hardware devices, game telemetry bridge, and networking.

Submodules:
  - game: FSBridge telemetry parser and command I/O for Farming Simulator
  - connect: Discovery, installer, auto-updater, protocol, version
  - windows: Windows DirectInput8 / vJoy / HID implementation
  - linux: Linux evdev / ff-memless implementation
  - wheel: Steering wheel hardware profiles and descriptors
"""

import sys
import platform
from abc import ABC, abstractmethod
from typing import List, Tuple, Dict, Any, Optional

from .game.telemetry import FSBridge, FSTelemetryParser
from .connect.discovery import GameDiscovery, GameEntry, GamePlatform
from .connect.installer import ModInstaller, InstallStatus
from .connect.protocol import MaroProtocol, TelemetryPacket, MusicCmdPacket, PROTOCOL_VERSION
from .connect.version import APP_NAME, APP_VERSION, get_version_string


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
    """Factory function creating the appropriate device manager for the current OS."""
    system = platform.system()
    if system == "Windows":
        from .windows import WindowsDeviceManager
        return WindowsDeviceManager()
    else:
        from .linux import LinuxDeviceManager
        return LinuxDeviceManager()


get_default_device_manager = get_device_manager

__all__ = [
    "BaseDeviceManager",
    "get_device_manager",
    "get_default_device_manager",
    "FSBridge",
    "FSTelemetryParser",
    "GameDiscovery",
    "GameEntry",
    "GamePlatform",
    "ModInstaller",
    "InstallStatus",
    "MaroProtocol",
    "TelemetryPacket",
    "MusicCmdPacket",
    "PROTOCOL_VERSION",
    "APP_NAME",
    "APP_VERSION",
    "get_version_string",
]

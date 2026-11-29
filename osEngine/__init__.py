import platform
from .linux import LinuxDeviceManager
from .windows import WindowsDeviceManager
from .fs import FSBridge

def get_device_manager():
    """Wybiera odpowiedni menedżer urządzeń w zależności od systemu operacyjnego."""
    if platform.system() == "Windows":
        return WindowsDeviceManager()
    return LinuxDeviceManager()

__all__ = ["LinuxDeviceManager", "WindowsDeviceManager", "FSBridge", "get_device_manager"]

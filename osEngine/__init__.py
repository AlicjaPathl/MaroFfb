import platform
from .fs import FSBridge


def get_device_manager():
    """Wybiera odpowiedni menedżer urządzeń w zależności od systemu operacyjnego."""
    if platform.system() == "Windows":
        from .windows import WindowsDeviceManager
        return WindowsDeviceManager()
    else:
        from .linux import LinuxDeviceManager
        return LinuxDeviceManager()


__all__ = ["FSBridge", "get_device_manager"]

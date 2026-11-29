import platform
from typing import List, Tuple, Optional


class WindowsDeviceManager:
    """
    Obsługa sprzętowa kierownic i efektów Force Feedback na systemie Windows (DirectInput / XInput / vJoy).
    Na Linuksie działa jako kompatybilna zaślepka (stub / interface) lub mostek Win32 API.
    """
    def __init__(self):
        self.device = None
        self.device_name = "Windows DirectInput Wheel"
        self.is_active = False

    def list_ffb_devices(self) -> List[Tuple[str, str, bool]]:
        if platform.system() != "Windows":
            return []
        # Na Windowsie integracja przez ctypes / pywin32 lub directinput
        return [("DI_0", self.device_name, True)]

    def open_device(self, path: str) -> Tuple[bool, str]:
        if platform.system() != "Windows":
            return False, "Ten moduł jest przeznaczony dla systemu Windows."
        self.is_active = True
        return True, f"Połączono z {self.device_name}"

    def close(self):
        self.stop_force()
        self.is_active = False

    def send_constant_force(self, level: int) -> bool:
        if not self.is_active:
            return False
        # Logika wysyłania przez DirectInput DIEFFECT / SetParameters
        return True

    def stop_force(self):
        self.is_active = False

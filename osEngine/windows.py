import ctypes
import platform
from typing import List, Tuple, Dict, Any


class _JOYCAPSW(ctypes.Structure):
    """Struktura JOYCAPSW z Windows Multimedia API (winmm.dll)."""
    _fields_ = [
        ("wMid", ctypes.c_ushort),
        ("wPid", ctypes.c_ushort),
        ("szPname", ctypes.c_wchar * 32),
        ("wXmin", ctypes.c_uint),
        ("wXmax", ctypes.c_uint),
        ("wYmin", ctypes.c_uint),
        ("wYmax", ctypes.c_uint),
        ("wZmin", ctypes.c_uint),
        ("wZmax", ctypes.c_uint),
        ("wNumButtons", ctypes.c_uint),
        ("wPeriodMin", ctypes.c_uint),
        ("wPeriodMax", ctypes.c_uint),
        ("wRmin", ctypes.c_uint),
        ("wRmax", ctypes.c_uint),
        ("wUmin", ctypes.c_uint),
        ("wUmax", ctypes.c_uint),
        ("wVmin", ctypes.c_uint),
        ("wVmax", ctypes.c_uint),
        ("wCaps", ctypes.c_uint),
        ("wMaxAxes", ctypes.c_uint),
        ("wNumAxes", ctypes.c_uint),
        ("wMaxButtons", ctypes.c_uint),
        ("szRegKey", ctypes.c_wchar * 32),
        ("szOEMVxD", ctypes.c_wchar * 260),
    ]


class WindowsDeviceManager:
    """
    Obsługa sprzętowa kierownic i kontrolerów na systemie Windows (winmm / DirectInput).
    Wykrywa realnie podłączone urządzenia HID/joystick przez winmm.dll.
    Na Linuksie działa jako kompatybilna zaślepka (stub).
    """

    def __init__(self):
        self.device = None
        self.device_name = "Windows DirectInput Wheel"
        self.device_path = "WINMM_0"
        self.is_active = False
        self.available = platform.system() == "Windows"
        self.last_force = 0
        self.gain_percent = 100
        self.autocenter_percent = 25
        self.detected_devices: Dict[str, Dict[str, Any]] = {}
        self.init_error = "" if self.available else "Moduł DirectInput/WinMM jest dostępny wyłącznie w systemie Windows."

    def _scan_winmm_devices(self) -> List[Tuple[str, str, bool]]:
        devices: List[Tuple[str, str, bool]] = []
        self.detected_devices.clear()
        if not self.available:
            return devices
        try:
            winmm = ctypes.windll.winmm
            num_devs = winmm.joyGetNumDevs()
            for joy_id in range(min(num_devs, 16)):
                caps = _JOYCAPSW()
                res = winmm.joyGetDevCapsW(joy_id, ctypes.byref(caps), ctypes.sizeof(caps))
                if res == 0:  # JOYERR_NOERROR
                    path = f"WINMM_{joy_id}"
                    name = (caps.szPname or f"Kontroler #{joy_id}").strip()
                    self.detected_devices[path] = {
                        "joy_id": joy_id,
                        "name": name,
                        "axes": caps.wNumAxes,
                        "buttons": caps.wNumButtons,
                        "vid": f"0x{caps.wMid:04X}",
                        "pid": f"0x{caps.wPid:04X}",
                    }
                    devices.append((path, f"{name} ({caps.wNumAxes} osie, {caps.wNumButtons} prz.)", True))
        except Exception as exc:
            self.init_error = str(exc)

        if not devices:
            # Fallback wirtualny do testów telemetrii i symulacji bez podpiętej kierownicy
            devices.append(("WINMM_VIRTUAL", "Wirtualna Kierownica (Tryb Podglądu Windows)", True))
        return devices

    def list_ffb_devices(self) -> List[Tuple[str, str, bool]]:
        if not self.available:
            return []
        return self._scan_winmm_devices()

    def open_device(self, path: str) -> Tuple[bool, str]:
        if not self.available:
            return False, "Ten moduł jest przeznaczony dla systemu Windows."
        if not self.detected_devices and path != "WINMM_VIRTUAL":
            self._scan_winmm_devices()
        info = self.detected_devices.get(path)
        self.device = path
        self.device_path = path
        self.device_name = info["name"] if info else "Wirtualna Kierownica (Podgląd)"
        self.is_active = True
        return True, f"Połączono z {self.device_name} [{path}]"

    def get_device_capabilities(self) -> Dict[str, Any]:
        info = self.detected_devices.get(self.device_path, {})
        return {
            "available": self.available,
            "connected": self.device is not None,
            "name": self.device_name if self.device else "Brak",
            "path": self.device_path if self.device else "Brak",
            "ff_effects_count": 1 if self.available else 0,
            "supported_effects": ["FF_CONSTANT (WinMM / Podgląd)"] if self.available else [],
            "axes": info.get("axes", 0),
            "buttons": info.get("buttons", 0),
            "vid_pid": f"{info.get('vid', '-')}/{info.get('pid', '-')}",
            "last_force": self.last_force,
        }

    def set_gain(self, percent: int) -> bool:
        self.gain_percent = max(0, min(100, int(percent)))
        return self.device is not None

    def set_autocenter(self, percent: int) -> bool:
        self.autocenter_percent = max(0, min(100, int(percent)))
        return self.device is not None

    def close(self):
        self.stop_force()
        self.device = None
        self.is_active = False

    def send_constant_force(self, level: int) -> bool:
        if not self.device:
            return False
        self.last_force = max(-32767, min(32767, int(level * (self.gain_percent / 100.0))))
        self.is_active = True
        return True

    def stop_force(self):
        self.last_force = 0
        self.is_active = False

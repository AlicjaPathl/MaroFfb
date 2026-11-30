import ctypes
import platform
from ctypes import wintypes
from typing import List, Tuple, Dict, Any, Optional

from . import BaseDeviceManager


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    def as_str(self) -> str:
        d4 = "".join(f"{b:02x}" for b in self.Data4)
        return f"{{{self.Data1:08x}-{self.Data2:04x}-{self.Data3:04x}-{d4[:4]}-{d4[4:]}}}"


class _DIDEVICEINSTANCEW(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("guidInstance", _GUID),
        ("guidProduct", _GUID),
        ("dwDevType", wintypes.DWORD),
        ("tszInstanceName", ctypes.c_wchar * 260),
        ("tszProductName", ctypes.c_wchar * 260),
        ("guidFFDriver", _GUID),
        ("wUsagePage", wintypes.WORD),
        ("wUsage", wintypes.WORD),
    ]


class _DIOBJECTDATAFORMAT(ctypes.Structure):
    _fields_ = [
        ("pguid", ctypes.POINTER(_GUID)),
        ("dwOfs", wintypes.DWORD),
        ("dwType", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
    ]


class _DIDATAFORMAT(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("dwObjSize", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("dwDataSize", wintypes.DWORD),
        ("dwNumObjs", wintypes.DWORD),
        ("rgodf", ctypes.POINTER(_DIOBJECTDATAFORMAT)),
    ]


class _DIPROPHEADER(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("dwHeaderSize", wintypes.DWORD),
        ("dwObj", wintypes.DWORD),
        ("dwHow", wintypes.DWORD),
    ]


class _DIPROPDWORD(ctypes.Structure):
    _fields_ = [
        ("diph", _DIPROPHEADER),
        ("dwData", wintypes.DWORD),
    ]


class _DICONSTANTFORCE(ctypes.Structure):
    _fields_ = [("lMagnitude", wintypes.LONG)]


class _DIEFFECT(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("dwDuration", wintypes.DWORD),
        ("dwSamplePeriod", wintypes.DWORD),
        ("dwGain", wintypes.DWORD),
        ("dwTriggerButton", wintypes.DWORD),
        ("dwTriggerRepeatInterval", wintypes.DWORD),
        ("cAxes", wintypes.DWORD),
        ("rgdwAxes", ctypes.POINTER(wintypes.DWORD)),
        ("rglDirection", ctypes.POINTER(wintypes.LONG)),
        ("lpEnvelope", ctypes.c_void_p),
        ("cbTypeSpecificParams", wintypes.DWORD),
        ("lpvTypeSpecificParams", ctypes.c_void_p),
        ("dwStartDelay", wintypes.DWORD),
    ]


_IID_IDirectInput8W = _GUID(0xBF798031, 0x483A, 0x4DA2, (ctypes.c_ubyte * 8)(0xAA, 0x99, 0x5D, 0x64, 0xED, 0x36, 0x97, 0x00))
_GUID_XAxis = _GUID(0xA36D02E0, 0xC9F3, 0x11CF, (ctypes.c_ubyte * 8)(0xBF, 0xC7, 0x44, 0x45, 0x53, 0x54, 0x00, 0x00))
_GUID_ConstantForce = _GUID(0x13541C20, 0x8E33, 0x11D0, (ctypes.c_ubyte * 8)(0x9A, 0xD0, 0x00, 0xA0, 0xC9, 0xA0, 0x6E, 0x35))
_NULL_GUID_STR = "{00000000-0000-0000-0000-000000000000}"


class WindowsDeviceManager(BaseDeviceManager):
    """
    Hardware handling for steering wheels and Force Feedback effects on Windows (DirectInput 8).
    Uses native system library dinput8.dll via ctypes (no external dependencies).
    """

    def __init__(self):
        self._device_id: Optional[str] = None
        self._device_name = "None"
        self._device_path = ""
        self._is_active = False
        self._available = platform.system() == "Windows"
        self._last_force = 0
        self._gain_percent = 100
        self._autocenter_percent = 0
        self._detected_devices: Dict[str, Dict[str, Any]] = {}
        self._init_error = "" if self._available else "DirectInput8 module is only available on Windows."

        # COM / Win32 handles
        self._dinput8 = None
        self._user32 = None
        self._kernel32 = None
        self._hinst = None
        self._hwnd = None
        self._pDI = None
        self._pDev = None
        self._pEff = None
        self._eff_struct: Optional[_DIEFFECT] = None
        self._cf_struct: Optional[_DICONSTANTFORCE] = None
        self._axis_ofs = wintypes.DWORD(0)
        self._direction = wintypes.LONG(0)
        self._obj_fmt = None
        self._data_fmt = None
        self._eff_set_params = None
        self._eff_start = None
        self._eff_stop = None

        if self._available:
            self._init_directinput()

    def _init_directinput(self):
        try:
            self._user32 = ctypes.WinDLL("user32")
            self._kernel32 = ctypes.WinDLL("kernel32")
            self._dinput8 = ctypes.WinDLL("dinput8")

            self._kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
            self._kernel32.GetModuleHandleW.restype = wintypes.HMODULE

            self._user32.CreateWindowExW.argtypes = [
                wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                wintypes.HWND, wintypes.HMENU, wintypes.HMODULE, ctypes.c_void_p,
            ]
            self._user32.CreateWindowExW.restype = wintypes.HWND
            self._user32.DestroyWindow.argtypes = [wintypes.HWND]

            self._dinput8.DirectInput8Create.argtypes = [
                wintypes.HMODULE, wintypes.DWORD, ctypes.POINTER(_GUID),
                ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p,
            ]
            self._dinput8.DirectInput8Create.restype = ctypes.c_long

            self._hinst = self._kernel32.GetModuleHandleW(None)
            pDI = ctypes.c_void_p()
            hr = self._dinput8.DirectInput8Create(
                self._hinst, 0x0800, ctypes.byref(_IID_IDirectInput8W), ctypes.byref(pDI), None
            )
            if hr == 0 and pDI:
                self._pDI = pDI
            else:
                self._init_error = f"DirectInput8Create failed (0x{hr & 0xFFFFFFFF:08X})"
        except Exception as exc:
            self._init_error = str(exc)

    def _ensure_hwnd(self):
        if self._hwnd or not self._user32:
            return
        self._hwnd = self._user32.CreateWindowExW(
            0, "STATIC", "MaroFFB_DI8_Host", 0, 0, 0, 0, 0, None, None, self._hinst, None
        )

    def _com_release(self, ptr):
        if ptr:
            try:
                vtbl = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
                release_fn = ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.c_void_p)(vtbl[2])
                release_fn(ptr)
            except Exception:
                pass

    def _scan_directinput_devices(self) -> List[Tuple[str, str, bool]]:
        devices: List[Tuple[str, str, bool]] = []
        self._detected_devices.clear()
        if not self._available or not self._pDI:
            return devices

        try:
            vtbl = ctypes.cast(self._pDI, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            enum_fn = ctypes.WINFUNCTYPE(
                ctypes.c_long, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD
            )(vtbl[4])

            cb_type = ctypes.WINFUNCTYPE(wintypes.BOOL, ctypes.POINTER(_DIDEVICEINSTANCEW), ctypes.c_void_p)
            collected: List[Tuple[str, str, bool, _GUID]] = []

            def on_dev(lpddi, _pvRef):
                inst = lpddi.contents
                guid_copy = _GUID.from_buffer_copy(inst.guidInstance)
                guid_str = guid_copy.as_str()
                name = (inst.tszInstanceName or inst.tszProductName or "DirectInput Device").strip()
                has_ffb = inst.guidFFDriver.as_str() != _NULL_GUID_STR
                collected.append((guid_str, name, has_ffb, guid_copy))
                return 1

            cb = cb_type(on_dev)
            # DI8DEVCLASS_GAMECTRL = 4, DIEDFL_ATTACHEDONLY = 1
            enum_fn(self._pDI, 4, cb, None, 0x00000001)

            for guid_str, name, has_ffb, guid_copy in collected:
                self._detected_devices[guid_str] = {
                    "name": name,
                    "has_ffb": has_ffb,
                    "guid": guid_copy,
                }
                devices.append((guid_str, name, has_ffb))
        except Exception as exc:
            self._init_error = str(exc)

        return devices

    def list_ffb_devices(self) -> List[Tuple[str, str, bool]]:
        if not self._available:
            return []
        return self._scan_directinput_devices()

    def open_device(self, device_id: str) -> Tuple[bool, str]:
        if not self._available:
            return False, "This module is for Windows only."
        if not self._pDI:
            return False, self._init_error or "DirectInput8 not initialized."

        self.close()
        if device_id not in self._detected_devices:
            self._scan_directinput_devices()

        info = self._detected_devices.get(device_id)
        if not info:
            return False, f"DirectInput device not found: {device_id}"

        try:
            self._ensure_hwnd()
            vtbl = ctypes.cast(self._pDI, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            create_dev = ctypes.WINFUNCTYPE(
                ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p
            )(vtbl[3])

            pDev = ctypes.c_void_p()
            guid = info["guid"]
            hr = create_dev(self._pDI, ctypes.byref(guid), ctypes.byref(pDev), None)
            if hr != 0 or not pDev:
                return False, f"CreateDevice error: 0x{hr & 0xFFFFFFFF:08X}"

            dvt = ctypes.cast(pDev, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            set_data_fmt = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(_DIDATAFORMAT))(dvt[11])
            set_coop = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, wintypes.HWND, wintypes.DWORD)(dvt[13])
            set_prop = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(dvt[6])
            acquire = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p)(dvt[7])
            create_eff = ctypes.WINFUNCTYPE(
                ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(_GUID),
                ctypes.POINTER(_DIEFFECT), ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p
            )(dvt[18])

            self._obj_fmt = (_DIOBJECTDATAFORMAT * 1)()
            self._obj_fmt[0].pguid = ctypes.pointer(_GUID_XAxis)
            self._obj_fmt[0].dwOfs = 0
            self._obj_fmt[0].dwType = 0x00FFFF03  # DIDFT_AXIS | DIDFT_ANYINSTANCE
            self._obj_fmt[0].dwFlags = 0

            self._data_fmt = _DIDATAFORMAT(
                dwSize=ctypes.sizeof(_DIDATAFORMAT),
                dwObjSize=ctypes.sizeof(_DIOBJECTDATAFORMAT),
                dwFlags=1,  # DIDF_ABSAXIS
                dwDataSize=4,
                dwNumObjs=1,
                rgodf=self._obj_fmt,
            )

            hr = set_data_fmt(pDev, ctypes.byref(self._data_fmt))
            if hr != 0:
                self._com_release(pDev)
                return False, f"SetDataFormat error: 0x{hr & 0xFFFFFFFF:08X}"

            # DISCL_EXCLUSIVE (0x1) | DISCL_BACKGROUND (0x8) = 0x9
            hr = set_coop(pDev, self._hwnd, 0x09)
            if hr != 0:
                self._com_release(pDev)
                return False, f"SetCooperativeLevel error: 0x{hr & 0xFFFFFFFF:08X}"

            # Disable Windows default autocenter spring (DIPROP_AUTOCENTER = 9)
            prop = _DIPROPDWORD()
            prop.diph.dwSize = ctypes.sizeof(_DIPROPDWORD)
            prop.diph.dwHeaderSize = ctypes.sizeof(_DIPROPHEADER)
            prop.diph.dwObj = 0
            prop.diph.dwHow = 0  # DIPH_DEVICE
            prop.dwData = 0      # DIPROPAUTOCENTER_OFF
            set_prop(pDev, ctypes.c_void_p(9), ctypes.byref(prop))

            hr = acquire(pDev)
            if hr not in (0, 1):
                self._com_release(pDev)
                return False, f"Acquire error: 0x{hr & 0xFFFFFFFF:08X}"

            self._pDev = pDev
            self._device_id = device_id
            self._device_path = device_id
            self._device_name = info["name"]

            if info["has_ffb"]:
                self._cf_struct = _DICONSTANTFORCE(0)
                self._eff_struct = _DIEFFECT(
                    dwSize=ctypes.sizeof(_DIEFFECT),
                    dwFlags=0x10 | 0x02,  # DIEFF_CARTESIAN | DIEFF_OBJECTOFFSETS
                    dwDuration=0xFFFFFFFF,
                    dwSamplePeriod=0,
                    dwGain=10000,
                    dwTriggerButton=0xFFFFFFFF,
                    dwTriggerRepeatInterval=0,
                    cAxes=1,
                    rgdwAxes=ctypes.pointer(self._axis_ofs),
                    rglDirection=ctypes.pointer(self._direction),
                    lpEnvelope=None,
                    cbTypeSpecificParams=ctypes.sizeof(_DICONSTANTFORCE),
                    lpvTypeSpecificParams=ctypes.cast(ctypes.pointer(self._cf_struct), ctypes.c_void_p),
                    dwStartDelay=0,
                )
                pEff = ctypes.c_void_p()
                hr_eff = create_eff(pDev, ctypes.byref(_GUID_ConstantForce), ctypes.byref(self._eff_struct), ctypes.byref(pEff), None)
                if hr_eff == 0 and pEff:
                    self._pEff = pEff
                    evt = ctypes.cast(pEff, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
                    self._eff_set_params = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(_DIEFFECT), wintypes.DWORD)(evt[6])
                    self._eff_start = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD)(evt[7])
                    self._eff_stop = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p)(evt[8])
                    self._eff_start(pEff, 1, 0)
                else:
                    return False, f"CreateEffect (FF_CONSTANT) error: 0x{hr_eff & 0xFFFFFFFF:08X}"

            self._is_active = True
            return True, f"Connected (DirectInput8 FFB): {self._device_name}"
        except Exception as exc:
            self.close()
            return False, f"DirectInput8 exception: {exc}"

    def get_device_capabilities(self) -> Dict[str, Any]:
        info = self._detected_devices.get(self._device_path, {})
        has_ffb = bool(info.get("has_ffb", False))
        return {
            "available": self._available,
            "connected": self._device_id is not None,
            "name": self._device_name if self._device_id else "None",
            "path": self._device_path if self._device_id else "None",
            "ff_effects_count": 1 if (self._pEff is not None or has_ffb) else 0,
            "supported_effects": ["FF_CONSTANT (DirectInput8)"] if has_ffb else [],
            "last_force": self._last_force,
        }

    def set_gain(self, percent: int) -> bool:
        self._gain_percent = max(0, min(100, int(percent)))
        if self._pEff and self._eff_struct and self._eff_set_params:
            self._eff_struct.dwGain = int(self._gain_percent * 100)
            # DIEP_GAIN = 0x04
            self._eff_set_params(self._pEff, ctypes.byref(self._eff_struct), 0x04)
        return self._device_id is not None

    def set_autocenter(self, percent: int) -> bool:
        self._autocenter_percent = max(0, min(100, int(percent)))
        return self._device_id is not None

    def close(self):
        self.stop_force()
        if self._pEff:
            self._com_release(self._pEff)
            self._pEff = None
        self._eff_set_params = None
        self._eff_start = None
        self._eff_stop = None
        if self._pDev:
            try:
                dvt = ctypes.cast(self._pDev, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
                unacquire = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p)(dvt[8])
                unacquire(self._pDev)
            except Exception:
                pass
            self._com_release(self._pDev)
            self._pDev = None
        self._device_id = None
        self._is_active = False

    def send_constant_force(self, level: int) -> bool:
        if not self._device_id or not self._pEff or not self._eff_set_params or not self._cf_struct:
            return False
        # Convert from scale [-32767, 32767] to DirectInput scale [-10000, 10000]
        di_mag = int((max(-32767, min(32767, int(level))) / 32767.0) * 10000)
        di_mag = max(-10000, min(10000, di_mag))
        self._cf_struct.lMagnitude = di_mag
        # DIEP_TYPESPECIFICPARAMS (0x100) | DIEP_START (0x20000000)
        hr = self._eff_set_params(self._pEff, ctypes.byref(self._eff_struct), 0x20000100)
        if hr != 0 and self._pDev:
            # Retry Acquire() if window lost focus
            try:
                dvt = ctypes.cast(self._pDev, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
                acquire = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p)(dvt[7])
                acquire(self._pDev)
                hr = self._eff_set_params(self._pEff, ctypes.byref(self._eff_struct), 0x20000100)
            except Exception:
                pass
        self._last_force = di_mag
        self._is_active = hr == 0
        return hr == 0

    def stop_force(self):
        if self._pEff and self._eff_stop:
            try:
                if self._cf_struct:
                    self._cf_struct.lMagnitude = 0
                self._eff_stop(self._pEff)
            except Exception:
                pass
        self._last_force = 0
        self._is_active = False

    @property
    def is_active(self) -> bool:
        return self._is_active

    @property
    def device_name(self) -> str:
        return self._device_name

    @property
    def device_path(self) -> str:
        return self._device_path
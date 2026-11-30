from typing import List, Tuple, Optional, Dict, Any

try:
    import evdev
    from evdev import ecodes
    EVDEV_AVAILABLE = True
    EVDEV_IMPORT_ERROR = ""
except ImportError as exc:
    evdev = None  # type: ignore
    ecodes = None  # type: ignore
    EVDEV_AVAILABLE = False
    EVDEV_IMPORT_ERROR = str(exc)

from . import BaseDeviceManager


class LinuxDeviceManager(BaseDeviceManager):
    """
    Hardware handling for steering wheels and Force Feedback effects on Linux (evdev).
    """

    def __init__(self):
        self._device = None
        self._device_path: Optional[str] = None
        self._device_name: str = ""
        self._effect_id: int = -1
        self._is_active: bool = False
        self._available: bool = EVDEV_AVAILABLE
        self._init_error: str = EVDEV_IMPORT_ERROR

    def list_ffb_devices(self) -> List[Tuple[str, str, bool]]:
        """Return sorted list of (path, name, has_ffb)."""
        if not EVDEV_AVAILABLE:
            return []

        devices: List[Tuple[str, str, bool]] = []
        try:
            paths = evdev.list_devices()
        except Exception as e:
            print(f"[LinuxDeviceManager] Error listing devices: {e}")
            return devices

        for path in paths:
            dev = None
            try:
                dev = evdev.InputDevice(path)
                caps = dev.capabilities()
                has_ff = ecodes.EV_FF in caps
                devices.append((path, dev.name, has_ff))
            except PermissionError:
                devices.append((path, f"{path} (permission denied)", False))
            except Exception:
                continue
            finally:
                if dev is not None:
                    try:
                        dev.close()
                    except Exception:
                        pass

        # FFB devices always at the top of the list
        devices.sort(key=lambda item: (not item[2], item[1].lower()))
        return devices

    def open_device(self, device_id: str) -> Tuple[bool, str]:
        self.close()
        if not EVDEV_AVAILABLE:
            return False, f"python-evdev module not available ({self._init_error}). Install: pip install evdev"

        try:
            dev = evdev.InputDevice(device_id)
            caps = dev.capabilities()
            if ecodes.EV_FF not in caps:
                name = dev.name
                dev.close()
                return False, f"Device '{name}' does not support Force Feedback (EV_FF)."

            self._device = dev
            self._device_path = device_id
            self._device_name = dev.name
            return True, f"Connected to {self._device_name}"
        except PermissionError:
            self._device = None
            self._device_path = None
            return False, (
                f"Permission denied for {device_id}. Add user to 'input' group "
                f"(sudo usermod -aG input $USER) or set udev rule."
            )
        except Exception as e:
            self._device = None
            self._device_path = None
            return False, str(e)

    def get_device_capabilities(self) -> Dict[str, Any]:
        """Return technical details of connected FFB device."""
        info: Dict[str, Any] = {
            "available": EVDEV_AVAILABLE,
            "connected": self._device is not None,
            "name": self._device_name or "None",
            "path": self._device_path or "None",
            "ff_effects_count": 0,
            "supported_effects": [],
        }
        if not EVDEV_AVAILABLE or not self._device:
            return info

        try:
            caps = self._device.capabilities(verbose=True)
            ff_list = []
            for ev_key, codes in caps.items():
                if isinstance(ev_key, tuple) and ev_key[1] == ecodes.EV_FF:
                    for code_item in codes:
                        if isinstance(code_item, tuple):
                            ff_list.append(str(code_item[0]))
                        else:
                            ff_list.append(str(code_item))
            info["supported_effects"] = ff_list
            info["ff_effects_count"] = getattr(self._device, "ff_effects_count", 0)
        except Exception as e:
            info["error"] = str(e)
        return info

    def set_gain(self, percent: int) -> bool:
        """Set global hardware FFB gain (0-100%)."""
        if not EVDEV_AVAILABLE or not self._device:
            return False
        try:
            clamped = max(0, min(100, int(percent)))
            value = int((clamped / 100.0) * 0xFFFF)
            self._device.write(ecodes.EV_FF, ecodes.FF_GAIN, value)
            return True
        except Exception:
            return False

    def set_autocenter(self, percent: int) -> bool:
        """Set hardware autocenter (0-100%)."""
        if not EVDEV_AVAILABLE or not self._device:
            return False
        try:
            clamped = max(0, min(100, int(percent)))
            value = int((clamped / 100.0) * 0xFFFF)
            self._device.write(ecodes.EV_FF, ecodes.FF_AUTOCENTER, value)
            return True
        except Exception:
            return False

    def close(self):
        self.stop_force()
        if self._device:
            try:
                self._device.close()
            except Exception:
                pass
            self._device = None
            self._device_path = None
            self._device_name = ""

    def send_constant_force(self, level: int) -> bool:
        if not EVDEV_AVAILABLE or not self._device:
            return False

        level = max(-32767, min(32767, int(level)))
        try:
            effect = evdev.ff.Effect(
                ecodes.FF_CONSTANT,
                -1 if self._effect_id < 0 else self._effect_id,
                16384,
                evdev.ff.Trigger(0, 0),
                evdev.ff.Replay(0, 0),
                evdev.ff.EffectType(
                    ff_constant_effect=evdev.ff.Constant(
                        level=level,
                        envelope=evdev.ff.Envelope(0, 0, 0, 0),
                    )
                ),
            )
            try:
                self._effect_id = self._device.upload_effect(effect)
            except OSError:
                # Some drivers require erasing before re-uploading
                if self._effect_id >= 0:
                    try:
                        self._device.erase_effect(self._effect_id)
                    except Exception:
                        pass
                self._effect_id = -1
                effect.id = -1
                self._effect_id = self._device.upload_effect(effect)

            self._device.write(ecodes.EV_FF, self._effect_id, 1)
            self._is_active = True
            return True
        except Exception as e:
            print(f"[LinuxDeviceManager] Error sending force: {e}")
            return False

    def stop_force(self):
        if EVDEV_AVAILABLE and self._device and self._effect_id >= 0:
            try:
                self._device.write(ecodes.EV_FF, self._effect_id, 0)
                self._device.erase_effect(self._effect_id)
            except Exception:
                pass
        self._effect_id = -1
        self._is_active = False

    @property
    def is_active(self) -> bool:
        return self._is_active

    @property
    def device_name(self) -> str:
        return self._device_name

    @property
    def device_path(self) -> str:
        return self._device_path or ""
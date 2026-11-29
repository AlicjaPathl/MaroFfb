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


class LinuxDeviceManager:
    """
    Obsługa sprzętowa kierownic i efektów Force Feedback na systemie Linux (evdev).
    """

    def __init__(self):
        self.device = None
        self.device_path: Optional[str] = None
        self.device_name: str = ""
        self.effect_id: int = -1
        self.is_active: bool = False
        self.available: bool = EVDEV_AVAILABLE
        self.init_error: str = EVDEV_IMPORT_ERROR

    def list_ffb_devices(self) -> List[Tuple[str, str, bool]]:
        """Zwraca posortowaną listę (ścieżka, nazwa, czy_obsługuje_FFB)."""
        if not EVDEV_AVAILABLE:
            return []

        devices: List[Tuple[str, str, bool]] = []
        try:
            paths = evdev.list_devices()
        except Exception as e:
            print(f"[LinuxDeviceManager] Błąd listowania urządzeń: {e}")
            return devices

        for path in paths:
            dev = None
            try:
                dev = evdev.InputDevice(path)
                caps = dev.capabilities()
                has_ff = ecodes.EV_FF in caps
                devices.append((path, dev.name, has_ff))
            except PermissionError:
                devices.append((path, f"{path} (brak uprawnień)", False))
            except Exception:
                continue
            finally:
                if dev is not None:
                    try:
                        dev.close()
                    except Exception:
                        pass

        # Urządzenia FFB zawsze na początku listy
        devices.sort(key=lambda item: (not item[2], item[1].lower()))
        return devices

    def open_device(self, path: str) -> Tuple[bool, str]:
        self.close()
        if not EVDEV_AVAILABLE:
            return False, f"Brak modułu python-evdev ({self.init_error}). Zainstaluj: pip install evdev"

        try:
            dev = evdev.InputDevice(path)
            caps = dev.capabilities()
            if ecodes.EV_FF not in caps:
                name = dev.name
                dev.close()
                return False, f"Urządzenie '{name}' nie obsługuje Force Feedback (EV_FF)."

            self.device = dev
            self.device_path = path
            self.device_name = dev.name
            return True, f"Połączono z {self.device_name}"
        except PermissionError:
            self.device = None
            self.device_path = None
            return False, (
                f"Brak uprawnień do {path}. Dodaj użytkownika do grupy 'input' "
                f"(sudo usermod -aG input $USER) lub ustaw regułę udev."
            )
        except Exception as e:
            self.device = None
            self.device_path = None
            return False, str(e)

    def get_device_capabilities(self) -> Dict[str, Any]:
        """Zwraca szczegóły techniczne podłączonego urządzenia FFB."""
        info: Dict[str, Any] = {
            "available": EVDEV_AVAILABLE,
            "connected": self.device is not None,
            "name": self.device_name or "Brak",
            "path": self.device_path or "Brak",
            "ff_effects_count": 0,
            "supported_effects": [],
        }
        if not EVDEV_AVAILABLE or not self.device:
            return info

        try:
            caps = self.device.capabilities(verbose=True)
            ff_list = []
            for ev_key, codes in caps.items():
                if isinstance(ev_key, tuple) and ev_key[1] == ecodes.EV_FF:
                    for code_item in codes:
                        if isinstance(code_item, tuple):
                            ff_list.append(str(code_item[0]))
                        else:
                            ff_list.append(str(code_item))
            info["supported_effects"] = ff_list
            info["ff_effects_count"] = getattr(self.device, "ff_effects_count", 0)
        except Exception as e:
            info["error"] = str(e)
        return info

    def set_gain(self, percent: int) -> bool:
        """Ustawia globalne sprzętowe wzmocnienie FFB (0-100%)."""
        if not EVDEV_AVAILABLE or not self.device:
            return False
        try:
            clamped = max(0, min(100, int(percent)))
            value = int((clamped / 100.0) * 0xFFFF)
            self.device.write(ecodes.EV_FF, ecodes.FF_GAIN, value)
            return True
        except Exception:
            return False

    def set_autocenter(self, percent: int) -> bool:
        """Ustawia sprzętowe samocentrowanie kierownicy (0-100%)."""
        if not EVDEV_AVAILABLE or not self.device:
            return False
        try:
            clamped = max(0, min(100, int(percent)))
            value = int((clamped / 100.0) * 0xFFFF)
            self.device.write(ecodes.EV_FF, ecodes.FF_AUTOCENTER, value)
            return True
        except Exception:
            return False

    def close(self):
        self.stop_force()
        if self.device:
            try:
                self.device.close()
            except Exception:
                pass
            self.device = None
            self.device_path = None
            self.device_name = ""

    def send_constant_force(self, level: int) -> bool:
        if not EVDEV_AVAILABLE or not self.device:
            return False

        level = max(-32767, min(32767, int(level)))
        try:
            effect = evdev.ff.Effect(
                ecodes.FF_CONSTANT,
                -1 if self.effect_id < 0 else self.effect_id,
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
                self.effect_id = self.device.upload_effect(effect)
            except OSError:
                # Niektóre sterowniki wymagają skasowania przed ponownym uploadem
                if self.effect_id >= 0:
                    try:
                        self.device.erase_effect(self.effect_id)
                    except Exception:
                        pass
                self.effect_id = -1
                effect.id = -1
                self.effect_id = self.device.upload_effect(effect)

            self.device.write(ecodes.EV_FF, self.effect_id, 1)
            self.is_active = True
            return True
        except Exception as e:
            print(f"[LinuxDeviceManager] Błąd wysyłania siły: {e}")
            return False

    def stop_force(self):
        if EVDEV_AVAILABLE and self.device and self.effect_id >= 0:
            try:
                self.device.write(ecodes.EV_FF, self.effect_id, 0)
                self.device.erase_effect(self.effect_id)
            except Exception:
                pass
        self.effect_id = -1
        self.is_active = False

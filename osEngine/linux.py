import evdev
from evdev import ecodes
from typing import List, Tuple, Optional


class LinuxDeviceManager:
    """
    Obsługa sprzętowa kierownic i efektów Force Feedback na systemie Linux (evdev).
    """
    def __init__(self):
        self.device: Optional[evdev.InputDevice] = None
        self.device_path: Optional[str] = None
        self.effect_id: int = -1
        self.is_active: bool = False

    def list_ffb_devices(self) -> List[Tuple[str, str, bool]]:
        """Zwraca listę (ścieżka, nazwa, czy_obsługuje_FFB)."""
        devices = []
        try:
            for path in evdev.list_devices():
                dev = evdev.InputDevice(path)
                caps = dev.capabilities()
                has_ff = ecodes.EV_FF in caps
                devices.append((path, dev.name, has_ff))
        except Exception as e:
            print(f"[LinuxDeviceManager] Błąd listowania urządzeń: {e}")
        return devices

    def open_device(self, path: str) -> Tuple[bool, str]:
        self.close()
        try:
            self.device = evdev.InputDevice(path)
            self.device_path = path
            caps = self.device.capabilities()
            if ecodes.EV_FF not in caps:
                return False, f"Urządzenie {self.device.name} nie obsługuje EV_FF."
            return True, f"Połączono z {self.device.name}"
        except Exception as e:
            self.device = None
            self.device_path = None
            return False, str(e)

    def close(self):
        self.stop_force()
        if self.device:
            try:
                self.device.close()
            except Exception:
                pass
            self.device = None
            self.device_path = None

    def send_constant_force(self, level: int) -> bool:
        if not self.device:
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
                        envelope=evdev.ff.Envelope(0, 0, 0, 0)
                    )
                )
            )
            self.effect_id = self.device.upload_effect(effect)
            play_event = evdev.InputEvent(0, 0, ecodes.EV_FF, self.effect_id, 1)
            self.device.write_event(play_event)
            self.is_active = True
            return True
        except Exception as e:
            print(f"[LinuxDeviceManager] Błąd wysyłania siły: {e}")
            return False

    def stop_force(self):
        if self.device and self.effect_id >= 0 and self.is_active:
            try:
                stop_event = evdev.InputEvent(0, 0, ecodes.EV_FF, self.effect_id, 0)
                self.device.write_event(stop_event)
                self.device.erase_effect(self.effect_id)
            except Exception:
                pass
            self.effect_id = -1
            self.is_active = False

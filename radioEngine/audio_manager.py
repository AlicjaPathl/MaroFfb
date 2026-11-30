"""Audio Manager: browser mute control, anti-echo protection for Discord/Signal."""

import sys
import subprocess
from typing import List, Callable, Optional, Any


VOICE_APP_PROCESSES = [
    "discord",
    "discordcanary",
    "discordptb",
    "signal",
    "teams",
    "zoom",
    "telegram",
    "skype",
]


class RadioAudioManager:
    """Manages audio routing, browser muting, and echo prevention without muting user's music."""

    def __init__(self, auto_mute_enabled: bool = False):
        self.browser_muted: bool = False
        self.auto_mute_enabled: bool = bool(auto_mute_enabled)
        self.auto_mute_detected: bool = False
        self._on_mute_changed: Optional[Callable[[bool], None]] = None

    def set_mute_callback(self, cb: Callable[[bool], None]):
        self._on_mute_changed = cb

    def set_browser_muted(self, muted: bool, slot_pages: Optional[List[Any]] = None):
        """Mutes or unmutes WebEngine audio without stopping video or telemetry sync."""
        self.browser_muted = bool(muted)
        if slot_pages:
            for page in slot_pages:
                if page is not None and hasattr(page, "setAudioMuted"):
                    try:
                        page.setAudioMuted(self.browser_muted)
                    except Exception:
                        pass
        if self._on_mute_changed:
            self._on_mute_changed(self.browser_muted)

    def toggle_browser_muted(self, slot_pages: Optional[List[Any]] = None) -> bool:
        self.set_browser_muted(not self.browser_muted, slot_pages=slot_pages)
        return self.browser_muted

    @staticmethod
    def ensure_single_active_audio(active_page: Any, all_pages: Optional[List[Any]] = None, muted: bool = False):
        """Ensures only the active slot plays audio so background slots never cause echo."""
        if not all_pages:
            return
        for page in all_pages:
            if page is None or not hasattr(page, "setAudioMuted"):
                continue
            try:
                if page is active_page:
                    page.setAudioMuted(bool(muted))
                else:
                    page.setAudioMuted(True)
            except Exception:
                pass

    @staticmethod
    def detect_active_voice_apps() -> List[str]:
        """Detects whether Discord, Signal or other VoIP apps are currently running."""
        detected = []
        try:
            if sys.platform == "win32":
                output = subprocess.check_output(
                    ["tasklist", "/FO", "CSV", "/NH"],
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    encoding="utf-8",
                    errors="ignore",
                    timeout=2.0,
                )
                output_lower = output.lower()
                for app in VOICE_APP_PROCESSES:
                    if f'"{app}.exe"' in output_lower or f'"{app}"' in output_lower:
                        detected.append(app.capitalize())
            else:
                # Linux / macOS
                output = subprocess.check_output(
                    ["ps", "-A", "-o", "comm="],
                    encoding="utf-8",
                    errors="ignore",
                    timeout=2.0,
                ).lower()
                for app in VOICE_APP_PROCESSES:
                    if app in output:
                        detected.append(app.capitalize())
        except Exception:
            pass
        return detected

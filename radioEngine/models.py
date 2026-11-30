"""Data structures and models for radio playback and tracks."""

from dataclasses import dataclass
from typing import Optional


@dataclass
class RadioTrack:
    """Current track metadata."""
    title: str = "Brak utworu"
    artist: str = ""
    duration_sec: float = 0.0
    current_sec: float = 0.0
    is_playing: bool = False
    url: str = ""
    is_ad: bool = False

    @property
    def display_title(self) -> str:
        if self.artist:
            return f"{self.artist} - {self.title}"
        return self.title or "Brak utworu"


@dataclass
class RadioStation:
    """Preset radio station descriptor."""
    name: str
    url: str
    genre: str = "Muzyka"
    is_youtube: bool = False

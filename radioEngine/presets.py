"""Curated radio stations and music playlists presets."""

from typing import List
from .models import RadioStation


BUILTIN_STATIONS: List[RadioStation] = [
    RadioStation(
        name="RMF FM (Oficjalny)",
        url="https://stream.open.fm/31",
        genre="Pop / Hity",
    ),
    RadioStation(
        name="Radio ZET",
        url="https://stream.open.fm/32",
        genre="Współczesne hity",
    ),
    RadioStation(
        name="Radio Eska",
        url="https://stream.open.fm/33",
        genre="Dance / EDM",
    ),
    RadioStation(
        name="Antyradio (Rock / Metal)",
        url="https://stream.open.fm/34",
        genre="Rock / Metal",
    ),
    RadioStation(
        name="Farming Radio: Country Hits",
        url="https://www.youtube.com/watch?v=1vrEljMfXYo",
        genre="Country / Relax",
        is_youtube=True,
    ),
    RadioStation(
        name="Lo-Fi Beats to Relax / Farm to",
        url="https://www.youtube.com/watch?v=jfKfPfyJRdk",
        genre="Lo-Fi Hip Hop",
        is_youtube=True,
    ),
    RadioStation(
        name="Eurobeat & Synthwave FM",
        url="https://www.youtube.com/watch?v=4xDzrJKXOOY",
        genre="Synthwave",
        is_youtube=True,
    ),
]

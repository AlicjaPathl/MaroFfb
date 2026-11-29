"""
connectEngine — Wykrywanie gier, instalacja modów i standard komunikacji MaroFFB.

Moduły:
  discovery  — skanowanie zainstalowanych gier (Steam, Heroic, Epic, GoG, natywne)
  installer  — instalacja/deinstalacja moda MaroFFB z lokalnych .zip
  protocol   — standard komunikacji JSON między aplikacją a modem FS
"""

from connectEngine.discovery import GameDiscovery, GameEntry, GamePlatform
from connectEngine.installer import ModInstaller, InstallResult
from connectEngine.protocol import MaroProtocol, TelemetryPacket, MusicCmdPacket

__all__ = [
    "GameDiscovery", "GameEntry", "GamePlatform",
    "ModInstaller", "InstallResult",
    "MaroProtocol", "TelemetryPacket", "MusicCmdPacket",
]

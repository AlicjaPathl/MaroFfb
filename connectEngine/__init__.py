"""
connectEngine — Game discovery, mod installation, communication protocol, and auto-updater.

Modules:
  discovery      - Scanning installed games (Steam, Heroic, Epic, GOG, native)
  installer      - MaroFFB mod install/uninstall from local .zip
  protocol       - JSON communication standard between app and FS mod
  auto_updater   - First-run install + automatic updates from GitHub Releases
"""

from connectEngine.discovery import GameDiscovery, GameEntry, GamePlatform
from connectEngine.installer import ModInstaller, InstallResult, InstallStatus
from connectEngine.protocol import MaroProtocol, TelemetryPacket, MusicCmdPacket
from connectEngine.auto_updater import (
    GitHubUpdater,
    AutoUpdater,
    UpdateInfo,
    install_first_run,
    is_installed,
    is_running_from_install_dir,
    get_install_dir,
    get_installed_exe_path,
)

__all__ = [
    "GameDiscovery", "GameEntry", "GamePlatform",
    "ModInstaller", "InstallResult", "InstallStatus",
    "MaroProtocol", "TelemetryPacket", "MusicCmdPacket",
    "GitHubUpdater", "AutoUpdater", "UpdateInfo",
    "install_first_run", "is_installed", "is_running_from_install_dir",
    "get_install_dir", "get_installed_exe_path",
]
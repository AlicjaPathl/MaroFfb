"""Connection, discovery, updater, and installer I/O sub-package."""

from .discovery import GameDiscovery, GameEntry, GamePlatform
from .installer import ModInstaller, InstallStatus
from .protocol import MaroProtocol, TelemetryPacket, MusicCmdPacket, PROTOCOL_VERSION
from .version import APP_NAME, APP_VERSION, get_version_string
from .auto_updater import (
    compute_sha256,
    parse_sha256sums,
    parse_version,
    select_best_asset,
    GitHubUpdater,
    AutoUpdater,
    UpdateInfo,
    install_first_run,
    is_installed,
    is_running_from_install_dir,
)

__all__ = [
    "GameDiscovery",
    "GameEntry",
    "GamePlatform",
    "ModInstaller",
    "InstallStatus",
    "MaroProtocol",
    "TelemetryPacket",
    "MusicCmdPacket",
    "PROTOCOL_VERSION",
    "APP_NAME",
    "APP_VERSION",
    "get_version_string",
    "compute_sha256",
    "parse_sha256sums",
    "parse_version",
    "select_best_asset",
    "GitHubUpdater",
    "AutoUpdater",
    "UpdateInfo",
    "install_first_run",
    "is_installed",
    "is_running_from_install_dir",
]

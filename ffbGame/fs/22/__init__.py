"""
FS22 specific implementations.
"""

from ..all.telemetry import FSTelemetryParser, FSBridge

# FS22 specific constants
GAME_ID = "FS22"
MOD_DESC_VERSION = 63
MOD_ZIP_NAME = "FS22_maroFfb.zip"
MOD_FOLDER_NAME = "FS22_maroFfb"

# FS22 specific telemetry adjustments
class FS22TelemetryParser(FSTelemetryParser):
    """FS22 specific telemetry parser with version-specific adjustments."""

    @staticmethod
    def parse_packet(raw_data: bytes):
        data = super().parse_packet(raw_data)
        if data:
            data["game"] = "FS22"
        return data


class FS22Bridge(FSBridge):
    """FS22 specific bridge."""
    pass


__all__ = ["FS22TelemetryParser", "FS22Bridge", "GAME_ID", "MOD_DESC_VERSION", "MOD_ZIP_NAME", "MOD_FOLDER_NAME"]
"""
FS25 specific implementations.
"""

from ..all.telemetry import FSTelemetryParser, FSBridge

# FS25 specific constants
GAME_ID = "FS25"
MOD_DESC_VERSION = 92
MOD_ZIP_NAME = "FS25_maroFfb.zip"
MOD_FOLDER_NAME = "FS25_maroFfb"

# FS25 specific telemetry adjustments
class FS25TelemetryParser(FSTelemetryParser):
    """FS25 specific telemetry parser with version-specific adjustments."""

    @staticmethod
    def parse_packet(raw_data: bytes):
        data = super().parse_packet(raw_data)
        if data:
            data["game"] = "FS25"
        return data


class FS25Bridge(FSBridge):
    """FS25 specific bridge."""
    pass


__all__ = ["FS25TelemetryParser", "FS25Bridge", "GAME_ID", "MOD_DESC_VERSION", "MOD_ZIP_NAME", "MOD_FOLDER_NAME"]
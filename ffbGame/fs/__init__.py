"""
Farming Simulator game-specific implementations.
- all/      - Common code shared between FS22 and FS25
- 22/       - FS22 specific
- 25/       - FS25 specific
"""

from .all.telemetry import FSTelemetryParser, FSBridge

__all__ = ["FSTelemetryParser", "FSBridge"]
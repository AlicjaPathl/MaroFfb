"""Game I/O bridge sub-package for Farming Simulator and other games."""

from .telemetry import FSBridge, FSTelemetryParser

__all__ = ["FSBridge", "FSTelemetryParser"]

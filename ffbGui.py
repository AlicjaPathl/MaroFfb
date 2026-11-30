#!/usr/bin/env python3
"""MaroFFB Studio - Backward compatible entry point.

All GUI implementation has moved to gui/app.py.
This file remains as a lightweight wrapper for backward compatibility with existing shortcuts and CI.
"""

import sys
from gui.app import FFBMainWindow, main

__all__ = ["FFBMainWindow", "main"]

if __name__ == "__main__":
    sys.exit(main())

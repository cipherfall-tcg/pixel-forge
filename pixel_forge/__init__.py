"""Pixel Forge. Copyright (C) 2026 Cipherfall. AGPL-3.0-or-later."""

from .runtime import configure_qt_fonts as _configure_qt_fonts

# Configure font discovery before any GUI, worker, or CLI creates a Qt application.
_configure_qt_fonts()

__version__ = "0.3.1"

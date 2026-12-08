"""Locate bundled assets without depending on the working directory."""

import os
import shutil
import sys
from pathlib import Path


def configure_qt_fonts():
    """Let Qt's Windows offscreen backend discover installed system fonts."""
    if sys.platform != "win32" or "QT_QPA_FONTDIR" in os.environ:
        return
    windows = os.environ.get("SystemRoot") or os.environ.get("WINDIR")
    if windows:
        fonts = Path(windows) / "Fonts"
        if fonts.is_dir():
            os.environ["QT_QPA_FONTDIR"] = str(fonts)


def root():
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))


def node_binary():
    filename = "node.exe" if sys.platform == "win32" else "node"
    bundled = root() / "vendor" / "node" / filename
    return str(bundled) if bundled.is_file() else shutil.which("node")


def worker_command():
    if getattr(sys, "frozen", False):
        if sys.platform == "darwin":
            worker = Path(sys.executable).with_name("pixel-forge-worker")
        else:
            worker = root() / (
                "pixel-forge-worker.exe" if sys.platform == "win32" else "pixel-forge-worker"
            )
        return [str(worker)]
    return [sys.executable, "-m", "pixel_forge.worker"]

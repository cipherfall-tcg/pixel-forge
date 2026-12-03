"""Locate bundled assets without depending on the working directory."""

import shutil
import sys
from pathlib import Path


def root():
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))


def node_binary():
    filename = "node.exe" if sys.platform == "win32" else "node"
    bundled = root() / "vendor" / "node" / filename
    return str(bundled) if bundled.is_file() else shutil.which("node")


def worker_command():
    if getattr(sys, "frozen", False):
        # GUI and console launchers share the same onedir runtime.
        console = Path(sys.executable).with_name(
            "pixel-forge.exe" if sys.platform == "win32" else "pixel-forge"
        )
        return [str(console), "--internal-worker"]
    return [sys.executable, "-m", "pixel_forge.cli", "--internal-worker"]

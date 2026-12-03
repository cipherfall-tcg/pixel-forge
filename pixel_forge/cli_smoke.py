"""Headless command-line acceptance; does not import or launch the desktop app."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

from .methods import METHODS, dispatch, parameters
from .runtime import node_binary
from .smoke_result import emit


def main():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ["PIXEL_FORGE_RENDERER"] = "qt"
    old_path = os.environ.get("PATH", "")
    frozen = bool(getattr(sys, "frozen", False))
    if frozen:
        assert node_binary() and "vendor" in node_binary(), "Bundled Node runtime missing"
        os.environ["PATH"] = ""
    try:
        with tempfile.TemporaryDirectory(prefix="pixel-forge-cli-smoke-") as directory:
            folder = Path(directory)
            source = folder / "source image.png"
            image = Image.new("RGBA", (12, 10), (20, 130, 190, 255))
            image.save(source)
            for method in METHODS:
                target = folder / (
                    method.id
                    + (
                        ".svg"
                        if method.id in ("pixelpure", "smooth", "scale", "depixelization")
                        else ".png"
                    )
                )
                result = dispatch(method.id, source, target, parameters(method.id, 4))
                assert result.is_file() and result.stat().st_size, method.id
            command = [sys.executable] if frozen else [sys.executable, "-m", "pixel_forge.cli"]
            target = folder / "public command.svg"
            subprocess.run(
                [*command, "pixelpure", str(source), "-o", str(target)],
                check=True,
                capture_output=True,
                timeout=60,
            )
            assert target.is_file()
            subprocess.run([*command, "--help"], check=True, capture_output=True, timeout=30)
            emit(
                dict(
                    ok=True,
                    product="cli",
                    methods=len(METHODS),
                    public_commands=True,
                    frozen=frozen,
                )
            )
        return 0
    finally:
        os.environ["PATH"] = old_path

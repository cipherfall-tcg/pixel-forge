"""Validate and exercise the Launch Services entry point, not just a nested binary."""

import json
import os
import plistlib
import subprocess
import tempfile
from pathlib import Path


def validate_bundle(app):
    with (app / "Contents/Info.plist").open("rb") as stream:
        info = plistlib.load(stream)
    if info.get("CFBundleExecutable") != "pixel-forge-gui":
        raise RuntimeError("Finder must launch pixel-forge-gui, not the command-line executable")
    if info.get("LSBackgroundOnly") or info.get("LSUIElement"):
        raise RuntimeError("Pixel Forge must be a foreground GUI application")
    executable = app / "Contents/MacOS" / info["CFBundleExecutable"]
    if not executable.is_file() or not os.access(executable, os.X_OK):
        raise RuntimeError("The Finder GUI entry point is missing or is not executable")
    icon = info.get("CFBundleIconFile", "")
    if not icon or Path(icon).name != icon:
        raise RuntimeError("Mac app must declare its application icon")
    icon_path = app / "Contents/Resources" / icon
    if not icon_path.is_file() or icon_path.read_bytes()[:4] != b"icns":
        raise RuntimeError("Mac application icon is missing or invalid")
    return executable


def check_finder_launch(app):
    validate_bundle(app)
    with tempfile.TemporaryDirectory(prefix="pixel-forge-launch-services-") as directory:
        folder = Path(directory)
        stdout, stderr = folder / "stdout.log", folder / "stderr.log"
        # open uses Launch Services, like Finder. Inspect the app's output as open's
        # exit status alone does not prove that the launched application succeeded.
        subprocess.run(
            [
                "open",
                "-n",
                "-W",
                "--stdout",
                str(stdout),
                "--stderr",
                str(stderr),
                str(app.resolve()),
                "--args",
                "--self-test",
            ],
            check=True,
            timeout=240,
        )
        output = stdout.read_text() if stdout.exists() else ""
        try:
            record = json.loads(output.strip().splitlines()[-1])
        except (ValueError, IndexError):
            error = stderr.read_text()[-2000:] if stderr.exists() else "No stderr log"
            raise RuntimeError(
                "Finder launch did not finish the GUI smoke test: " + error
            ) from None
        if not record.get("ok") or not record.get("frozen"):
            raise RuntimeError("Finder launch smoke test failed")
        return record

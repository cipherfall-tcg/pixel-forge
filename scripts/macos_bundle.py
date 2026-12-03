"""Validate and exercise the Launch Services entry point, not just a nested binary."""

import json
import os
import plistlib
import subprocess
import tempfile
from pathlib import Path


def validate_bundle(app, product="gui"):
    with (app / "Contents/Info.plist").open("rb") as stream:
        info = plistlib.load(stream)
    expected = "pixel-forge-gui" if product == "gui" else "pixel-forge"
    if product == "gui" and info.get("CFBundleExecutable") != expected:
        raise RuntimeError("Finder must launch pixel-forge-gui, not the command-line executable")
    if product == "cli" and info.get("CFBundleExecutable") != expected:
        raise RuntimeError("CLI bundle must launch pixel-forge")
    if product == "cli" and not info.get("LSBackgroundOnly"):
        raise RuntimeError("CLI runtime must be a background app bundle")
    if product == "gui" and (info.get("LSBackgroundOnly") or info.get("LSUIElement")):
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
        result_file = folder / "result.json"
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
                "--smoke-result-file",
                str(result_file),
            ],
            check=True,
            timeout=240,
        )
        output = (
            result_file.read_text()
            if result_file.exists()
            else stdout.read_text()
            if stdout.exists()
            else ""
        )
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

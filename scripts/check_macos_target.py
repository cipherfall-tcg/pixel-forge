"""Check launcher deployment targets and record upstream library metadata."""

import json
import re
import subprocess
from pathlib import Path

from .macos_signing import macho_files
from .package_layout import app_name


def minimum_versions(output):
    command = None
    versions = []
    for line in output.splitlines():
        if line.strip().startswith("Load command"):
            command = None
        match = re.fullmatch(r"\s*cmd (LC_[A-Z0-9_]+)\s*", line)
        if match:
            command = match[1]
        key = "minos" if command == "LC_BUILD_VERSION" else "version"
        match = re.fullmatch(rf"\s*{key} ([0-9.]+)\s*", line)
        if command in ("LC_BUILD_VERSION", "LC_VERSION_MIN_MACOSX") and match:
            versions.append(tuple(int(part) for part in match[1].split(".")))
    if not versions:
        raise RuntimeError("Mach-O binary has no macOS deployment target")
    return versions


def main():
    root = Path(__file__).resolve().parents[1]
    records = []
    for product in ("gui", "cli"):
        app = root / "dist" / app_name(product)
        files = list(macho_files(app))
        if not files:
            raise RuntimeError("Mac application has no Mach-O binaries")
        for binary in files:
            result = subprocess.run(
                ["/usr/bin/otool", "-l", str(binary)],
                check=True,
                capture_output=True,
                text=True,
                timeout=30,
            )
            versions = minimum_versions(result.stdout)
            launcher = binary.parent == app / "Contents/MacOS"
            if launcher and any(version[0] > 15 for version in versions):
                raise RuntimeError(
                    f"Launcher requires newer than macOS 15: {binary.name}: {versions}"
                )
            records.append(
                dict(
                    binary=str(binary.relative_to(root / "dist")),
                    launcher=launcher,
                    minimum_versions=versions,
                )
            )
    (root / "dist/macos-target-check.json").write_text(json.dumps(records, indent=2) + "\n")
    print(f"Verified launcher targets; recorded metadata for {len(records)} binaries")


if __name__ == "__main__":
    main()

"""Verify both extracted downloads independently, with no sibling product present."""

import hashlib
import json
import platform
import subprocess
import tarfile
import tempfile
import tomllib
import zipfile
from pathlib import Path

from macos_bundle import check_finder_launch, validate_bundle
from macos_signing import signing_required, verify_app
from package_layout import PRODUCTS, app_name, archive_name, check_layout, executable
from package_smoke import run_smoke

ROOT = Path(__file__).resolve().parents[1]


def main():
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    system = {"Darwin": "macos", "Linux": "linux", "Windows": "windows"}[platform.system()]
    arch = "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "x64"
    expected = {archive_name("v" + version, product, system + "-" + arch) for product in PRODUCTS}
    archives = {
        p.name: p
        for p in (ROOT / "dist/releases").glob("*")
        if p.name.endswith((".zip", ".tar.gz"))
    }
    if set(archives) != expected:
        raise RuntimeError("Expected exactly one GUI and one CLI archive for this native build")
    records = []
    for product in PRODUCTS:
        archive = archives[archive_name("v" + version, product, system + "-" + arch)]
        with tempfile.TemporaryDirectory(prefix="pixel-forge extracted ") as directory:
            folder = Path(directory)
            if system == "macos":
                subprocess.run(["ditto", "-x", "-k", str(archive), str(folder)], check=True)
            elif archive.name.endswith(".tar.gz"):
                with tarfile.open(archive) as source:
                    source.extractall(folder, filter="data")
            else:
                with zipfile.ZipFile(archive) as source:
                    source.extractall(folder)
            stage = next(p for p in folder.iterdir() if p.is_dir() and p.name != "__MACOSX")
            check_layout(stage, product, system)
            if system == "macos":
                validate_bundle(stage / app_name(product), product)
                if signing_required(system):
                    verify_app(stage / app_name(product))
            record = run_smoke(executable(stage, product, system), product, cwd=folder)
            if system == "macos" and product == "cli":
                subprocess.run(
                    [str(stage / "pixel-forge"), "--version"], cwd=folder, check=True, timeout=30
                )
            if system == "macos" and product == "gui":
                check_finder_launch(stage / app_name(product))
            record.update(
                archive=archive.name, sha256=hashlib.sha256(archive.read_bytes()).hexdigest()
            )
            records.append(record)
    (ROOT / "dist/bundle-check.json").write_text(
        json.dumps(records, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(records))


if __name__ == "__main__":
    main()

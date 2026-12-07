"""Verify both extracted downloads independently, with no sibling product present."""

import hashlib
import json
import platform
import re
import subprocess
import tarfile
import tempfile
import tomllib
import zipfile
from pathlib import Path
from urllib.parse import unquote, urlsplit

from macos_bundle import check_finder_launch, validate_bundle
from macos_signing import signing_required, verify_app
from package_layout import PRODUCTS, app_name, archive_name, check_layout, dmg_name, executable
from package_smoke import run_smoke

from pixel_forge.updates import Release, prepare_update, target_name

ROOT = Path(__file__).resolve().parents[1]


def main():
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    system = {"Darwin": "macos", "Linux": "linux", "Windows": "windows"}[platform.system()]
    arch = "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "x64"
    expected = {archive_name("v" + version, product, system + "-" + arch) for product in PRODUCTS}
    if system == "macos":
        expected.add(dmg_name("v" + version, system + "-" + arch))
    archives = {
        p.name: p
        for p in (ROOT / "dist/releases").glob("*")
        if p.name.endswith((".zip", ".tar.gz", ".dmg"))
    }
    if set(archives) != expected:
        raise RuntimeError("Expected native GUI/CLI archives and, on Mac, the GUI disk image")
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
            for document in [stage / "README.md", *(stage / "docs").glob("*.md")]:
                for reference in re.findall(r"\]\(([^)]+)\)", document.read_text(encoding="utf-8")):
                    link = urlsplit(reference)
                    if link.scheme or link.netloc or not link.path:
                        continue
                    target = (document.parent / unquote(link.path)).resolve()
                    if not target.is_relative_to(stage.resolve()) or not target.is_file():
                        raise RuntimeError(
                            f"Broken packaged documentation link: {document.name}: {reference}"
                        )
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
            if product == "gui":
                worker = (
                    stage / app_name(product) / "Contents/MacOS/pixel-forge-worker"
                    if system == "macos"
                    else stage
                    / "_internal"
                    / ("pixel-forge-worker.exe" if system == "windows" else "pixel-forge-worker")
                )
                palette_target = folder / "native-palette.json"
                response = subprocess.run(
                    [str(worker)],
                    input=json.dumps(
                        dict(
                            kind="palette_suggest",
                            source=str(stage / "examples/robot.png"),
                            target=str(palette_target),
                            count=8,
                            keep=[],
                            max_mp=16,
                        )
                    ),
                    capture_output=True,
                    text=True,
                    check=True,
                    timeout=90,
                )
                if not json.loads(response.stdout.strip().splitlines()[-1]).get(
                    "ok"
                ) or not json.loads(palette_target.read_text()):
                    raise RuntimeError("Frozen palette worker failed")
                record["palette_worker_verified"] = True
                # Exercise the real updater against the just-built native archive:
                # digest, safe extraction, build metadata, executable version probe.
                from unittest.mock import patch

                from pixel_forge import updates

                class LocalArchive:
                    url = "https://release-assets.githubusercontent.com/native-build-check"

                    def __enter__(self):
                        self.file = archive.open("rb")
                        return self

                    def read(self, size):
                        return self.file.read(size)

                    def __exit__(self, *args):
                        self.file.close()

                release = Release(
                    version,
                    archive.name,
                    "https://github.com/native-test",
                    hashlib.sha256(archive.read_bytes()).hexdigest(),
                    archive.stat().st_size,
                )
                installed = stage / app_name(product) if system == "macos" else stage
                # Unsigned branch builds have no Developer ID; tagged releases do.
                # Native signed builds exercise codesign/team/Gatekeeper here too.
                with patch.object(updates, "request", return_value=LocalArchive()):
                    if system == "macos" and not signing_required(system):
                        with patch.object(updates, "verify_mac"):
                            prepared, candidate = prepare_update(release, installed)
                    else:
                        prepared, candidate = prepare_update(release, installed)
                import shutil

                shutil.rmtree(prepared)
                record["updater_staging_verified"] = target_name()
            record.update(
                archive=archive.name, sha256=hashlib.sha256(archive.read_bytes()).hexdigest()
            )
            records.append(record)
    if system == "macos":
        from macos_dmg import verify_installation

        image = archives[dmg_name("v" + version, system + "-" + arch)]
        record = verify_installation(image, signed=signing_required(system))
        record.update(sha256=hashlib.sha256(image.read_bytes()).hexdigest())
        records.append(record)
    (ROOT / "dist/bundle-check.json").write_text(
        json.dumps(records, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(records))


if __name__ == "__main__":
    main()

"""Build and package a self-contained native GUI + CLI release."""

import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tomllib
from importlib import metadata
from pathlib import Path

from fetch_node import fetch

ROOT = Path(__file__).resolve().parents[1]


def build():
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"][
        "version"
    ]
    from pixel_forge import __version__

    if __version__ != version:
        raise RuntimeError("Python package version disagrees with pyproject.toml")
    tag = os.environ.get("GITHUB_REF_NAME", "")
    if os.environ.get("GITHUB_REF_TYPE") == "tag" and tag != "v" + version:
        raise RuntimeError("Release tag does not match project version")
    system = {"Linux": "linux", "Windows": "windows", "Darwin": "macos"}[platform.system()]
    architecture = "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "x64"
    fetch(ROOT)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            str(ROOT / "pixel-forge.spec"),
        ],
        cwd=ROOT,
        check=True,
    )
    stage = ROOT / "dist" / f"pixel-forge-v{version}-{system}-{architecture}"
    if stage.exists():
        shutil.rmtree(stage)
    if system == "macos":
        stage.mkdir()
        shutil.copytree(ROOT / "dist/Pixel Forge.app", stage / "Pixel Forge.app", symlinks=True)
        launcher = stage / "pixel-forge"
        launcher.write_text(
            '#!/bin/sh\nexec "$(dirname "$0")/Pixel Forge.app/Contents/MacOS/pixel-forge" "$@"\n',
            encoding="utf-8",
        )
        launcher.chmod(0o755)
        cli = stage / "Pixel Forge.app/Contents/MacOS/pixel-forge"
        gui = stage / "Pixel Forge.app/Contents/MacOS/pixel-forge-gui"
    else:
        shutil.copytree(ROOT / "dist/PixelForge", stage, symlinks=True)
        suffix = ".exe" if system == "windows" else ""
        cli = stage / ("pixel-forge" + suffix)
        gui = stage / ("pixel-forge-gui" + suffix)
    for name in ["README.md", "LICENSE", "THIRD_PARTY.md"]:
        shutil.copyfile(ROOT / name, stage / name)
    for name in ["docs", "examples"]:
        shutil.copytree(ROOT / name, stage / name)
    licenses = stage / "dependency-licenses"
    licenses.mkdir()
    versions = {}
    for distribution in metadata.distributions():
        name = distribution.metadata["Name"]
        versions[name] = distribution.version
        for file in distribution.files or []:
            if ".dist-info/" in str(file) and any(
                word in str(file).lower() for word in ("license", "copying", "notice")
            ):
                source = Path(distribution.locate_file(file))
                if source.is_file():
                    dest = licenses / name / str(file).split(".dist-info/", 1)[1]
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(source, dest)
    # Exact dependency versions + source locations accompany each distribution.
    (stage / "build-info.json").write_text(
        json.dumps(
            dict(
                version=version,
                platform=system,
                architecture=architecture,
                commit=os.environ.get("GITHUB_SHA", "local"),
                dependencies=versions,
            ),
            indent=2,
        ),
        encoding="utf-8",
    )
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PIXEL_FORGE_RENDERER="qt")
    subprocess.run([str(cli), "--version"], env=env, check=True)
    subprocess.run([str(gui), "--self-test"], env=env, check=True, timeout=180)
    releases = ROOT / "dist/releases"
    releases.mkdir(exist_ok=True)
    if system == "linux":
        archive = releases / (stage.name + ".tar.gz")
        with tarfile.open(archive, "w:gz") as output:
            output.add(stage, arcname=stage.name)
    elif system == "macos":
        archive = releases / (stage.name + ".zip")
        subprocess.run(
            [
                "ditto",
                "-c",
                "-k",
                "--sequesterRsrc",
                "--keepParent",
                str(stage),
                str(archive),
            ],
            check=True,
        )
    else:
        archive = Path(
            shutil.make_archive(str(releases / stage.name), "zip", stage.parent, stage.name)
        )
    print(str(archive))
    return archive


if __name__ == "__main__":
    build()

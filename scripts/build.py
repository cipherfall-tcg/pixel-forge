"""Build independently usable GUI and CLI distributions on the target platform."""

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
from macos_bundle import check_finder_launch, validate_bundle
from macos_signing import (
    archive_evidence,
    notarize_app,
    sign_app,
    signing_environment,
    signing_required,
)
from package_layout import PRODUCTS, app_name, archive_name, check_layout, executable
from package_smoke import run_smoke

ROOT = Path(__file__).resolve().parents[1]


def add_documentation(stage, product, system, version):
    for name in ["LICENSE", "THIRD_PARTY.md"]:
        shutil.copyfile(ROOT / name, stage / name)
    docs = stage / "docs"
    docs.mkdir()
    for name in [product + ".md", "algorithms.md", "troubleshooting.md"]:
        shutil.copyfile(ROOT / "docs" / name, docs / name)
    if product == "gui":
        shutil.copytree(ROOT / "docs/screenshots", docs / "screenshots")
    shutil.copytree(ROOT / "examples", stage / "examples")
    if product == "gui":
        entry = (
            "Open Pixel Forge.app."
            if system == "macos"
            else "Run " + ("pixel-forge-gui.exe." if system == "windows" else "./pixel-forge-gui.")
        )
    else:
        entry = "Run " + (
            "pixel-forge.exe --help." if system == "windows" else "./pixel-forge --help."
        )
    example_readme = stage / "examples/README.md"
    example_text = example_readme.read_text()
    if product == "gui":
        example_text = example_text.split("## CLI walkthrough")[0]
    elif "## GUI walkthrough" in example_text:
        before, rest = example_text.split("## GUI walkthrough", 1)
        example_text = before + "## CLI walkthrough" + rest.split("## CLI walkthrough", 1)[1]
    example_readme.write_text(example_text, encoding="utf-8")
    (stage / "README.md").write_text(
        f"# Pixel Forge {product.upper()} {version}\n\n{entry}\n\n"
        f"This is the standalone {product.upper()} download. See docs/{product}.md.\n"
        "Extract the entire archive and keep its runtime files together. Python and Node are included.\n"
        + (
            "The command-line tool is a separate download.\n"
            if product == "gui"
            else "On Mac, keep the pixel-forge launcher beside Pixel Forge CLI.app. The desktop GUI is a separate download.\n"
        ),
        encoding="utf-8",
    )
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
    (stage / "build-info.json").write_text(
        json.dumps(
            dict(
                version=version,
                product=product,
                platform=system,
                architecture="arm64"
                if platform.machine().lower() in ("arm64", "aarch64")
                else "x64",
                commit=os.environ.get("GITHUB_SHA", "local"),
                dependencies=versions,
            ),
            indent=2,
        ),
        encoding="utf-8",
    )


def pack(stage, archive, system):
    if system == "linux":
        with tarfile.open(archive, "w:gz") as output:
            output.add(stage, arcname=stage.name)
    elif system == "macos":
        subprocess.run(
            ["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", str(stage), str(archive)],
            check=True,
        )
    else:
        shutil.make_archive(str(archive).removesuffix(".zip"), "zip", stage.parent, stage.name)


def build():
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"][
        "version"
    ]
    from pixel_forge import __version__

    if __version__ != version:
        raise RuntimeError("Python package version disagrees with pyproject.toml")
    if (
        os.environ.get("GITHUB_REF_TYPE") == "tag"
        and os.environ.get("GITHUB_REF_NAME") != "v" + version
    ):
        raise RuntimeError("Release tag does not match project version")
    system = {"Linux": "linux", "Windows": "windows", "Darwin": "macos"}[platform.system()]
    architecture = "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "x64"
    signed_release = signing_required(system)
    if signed_release:
        signing_environment()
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
    releases = ROOT / "dist/releases"
    # Avoid mixing stale combined packages or other versions into this build.
    if releases.exists():
        shutil.rmtree(releases)
    releases.mkdir()
    archives = []
    for product in PRODUCTS:
        filename = archive_name("v" + version, product, system + "-" + architecture)
        stage = ROOT / "dist" / filename.removesuffix(".tar.gz").removesuffix(".zip")
        if stage.exists():
            shutil.rmtree(stage)
        if system == "macos":
            stage.mkdir()
            shutil.copytree(
                ROOT / "dist" / app_name(product), stage / app_name(product), symlinks=True
            )
            if product == "cli":
                launcher = stage / "pixel-forge"
                launcher.write_text(
                    '#!/bin/sh\nexec "$(dirname "$0")/Pixel Forge CLI.app/Contents/MacOS/pixel-forge" "$@"\n',
                    encoding="utf-8",
                )
                launcher.chmod(0o755)
        else:
            shutil.copytree(
                ROOT / "dist" / ("PixelForgeGUI" if product == "gui" else "PixelForgeCLI"),
                stage,
                symlinks=True,
            )
            if product == "gui":
                worker_name = "pixel-forge-worker" + (".exe" if system == "windows" else "")
                shutil.move(stage / worker_name, stage / "_internal" / worker_name)
        add_documentation(stage, product, system, version)
        check_layout(stage, product, system)
        app = stage / app_name(product)
        if system == "macos":
            validate_bundle(app, product)
        if signed_release:
            print(f"Signing {product.upper()} app", flush=True)
            sign_app(app)
        run_smoke(executable(stage, product, system), product)
        if system == "macos" and product == "cli":
            subprocess.run([str(stage / "pixel-forge"), "--version"], check=True, timeout=30)
        notarization = None
        if signed_release:
            print(f"Submitting {product.upper()} app to Apple for notarization", flush=True)
            notarization = notarize_app(app, ROOT / f"dist/macos-{product}-notarization.json")
        if system == "macos" and product == "gui":
            check_finder_launch(app)
        archive = releases / filename
        pack(stage, archive, system)
        if notarization:
            archive_evidence(archive, notarization)
        archives.append(archive)
        print(str(archive), flush=True)
    return archives


if __name__ == "__main__":
    build()

"""Build independently usable GUI and CLI distributions on the target platform."""

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import time
import tomllib
from importlib import metadata
from pathlib import Path

try:
    from .fetch_node import fetch
    from .macos_bundle import check_finder_launch, validate_bundle
    from .macos_signing import (
        archive_evidence,
        notarize_app,
        sign_app,
        signing_environment,
        signing_required,
    )
    from .package_layout import PRODUCTS, app_name, archive_name, check_layout, executable
    from .package_smoke import run_smoke
except ImportError:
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
    for source in (ROOT / "docs").glob("*.md"):
        shutil.copyfile(source, docs / source.name)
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
    (stage / "README.md").write_text(
        f"# Pixel Forge {product.upper()} {version}\n\n{entry}\n\n"
        f"This is the standalone {product.upper()} download. See [the {product.upper()} guide](docs/{product}.md) and [Batch tools](docs/batch.md).\n\n"
        f"![{product.upper()} tools](docs/screenshots/{'editor.png' if product == 'gui' else 'cli-edit.png'})\n\n"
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


def context():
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
    return version, system, architecture


def paths(product):
    version, system, architecture = context()
    filename = archive_name("v" + version, product, system + "-" + architecture)
    stage = ROOT / "dist" / filename.removesuffix(".tar.gz").removesuffix(".zip")
    return stage, ROOT / "dist/releases" / filename


def fetch_runtime():
    _, system, _ = context()
    if signing_required(system):
        signing_environment()
    fetch(ROOT)


def compile_apps():
    _, system, _ = context()
    if signing_required(system):
        signing_environment()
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
    if releases.exists():
        shutil.rmtree(releases)
    releases.mkdir()
    for product in PRODUCTS:
        (ROOT / f"dist/macos-{product}-notarization.json").unlink(missing_ok=True)
    (ROOT / "dist/macos-dmg-notarization.json").unlink(missing_ok=True)


def stage_product(product):
    version, system, _ = context()
    stage, _ = paths(product)
    if stage.exists():
        shutil.rmtree(stage)
    if system == "macos":
        stage.mkdir()
        shutil.copytree(ROOT / "dist" / app_name(product), stage / app_name(product), symlinks=True)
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
    if system == "macos":
        validate_bundle(stage / app_name(product), product)


def sign_product(product):
    _, system, _ = context()
    if signing_required(system):
        stage, _ = paths(product)
        sign_app(stage / app_name(product))


def smoke_product(product):
    _, system, _ = context()
    stage, _ = paths(product)
    run_smoke(executable(stage, product, system), product)
    if system == "macos" and product == "cli":
        subprocess.run([str(stage / "pixel-forge"), "--version"], check=True, timeout=30)


def notarize_product(product):
    _, system, _ = context()
    if signing_required(system):
        stage, _ = paths(product)
        notarize_app(stage / app_name(product), ROOT / f"dist/macos-{product}-notarization.json")


def finder_product(product):
    _, system, _ = context()
    if system == "macos" and product == "gui":
        stage, _ = paths(product)
        check_finder_launch(stage / app_name(product))


def archive_product(product):
    _, system, _ = context()
    stage, archive = paths(product)
    notarization = None
    if signing_required(system):
        notarization = json.loads((ROOT / f"dist/macos-{product}-notarization.json").read_text())
        if notarization.get("status") != "Accepted":
            raise RuntimeError("Notarization must be accepted before archiving")
    pack(stage, archive, system)
    if notarization:
        archive_evidence(archive, notarization)
    print(str(archive), flush=True)
    return archive


def disk_image(product):
    _, system, architecture = context()
    if system != "macos" or product != "gui":
        return
    try:
        from .macos_dmg import create_image
        from .package_layout import dmg_name
    except ImportError:
        from macos_dmg import create_image
        from package_layout import dmg_name
    stage, _ = paths(product)
    create_image(
        stage / app_name(product),
        ROOT / "dist/releases" / dmg_name("v" + context()[0], system + "-" + architecture),
        ROOT / "pixel_forge/assets/icon.icns",
    )


def disk_image_action(product, action):
    version, system, architecture = context()
    if system != "macos" or product != "gui":
        return
    try:
        from . import macos_dmg
        from .package_layout import dmg_name
    except ImportError:
        import macos_dmg
        from package_layout import dmg_name
    image = ROOT / "dist/releases" / dmg_name("v" + version, system + "-" + architecture)
    if action == "sign" and signing_required(system):
        macos_dmg.sign_image(image)
    elif action == "notarize" and signing_required(system):
        macos_dmg.notarize_image(image, ROOT / "dist/macos-dmg-notarization.json")
    elif action == "verify":
        record = macos_dmg.verify_installation(image, signed=signing_required(system))
        (ROOT / "dist/dmg-check.json").write_text(json.dumps(record, indent=2) + "\n")


PRODUCT_STEPS = {
    "stage": stage_product,
    "sign": sign_product,
    "smoke": smoke_product,
    "notarize": notarize_product,
    "finder": finder_product,
    "archive": archive_product,
    "dmg": disk_image,
    "dmg-sign": lambda product: disk_image_action(product, "sign"),
    "dmg-notarize": lambda product: disk_image_action(product, "notarize"),
    "dmg-verify": lambda product: disk_image_action(product, "verify"),
}


def run_step(name, operation, product=None):
    started = time.monotonic()
    print(f"START {name}" + (f" [{product}]" if product else ""), flush=True)
    status = "failed"
    try:
        result = operation(product) if product else operation()
        status = "passed"
        return result
    finally:
        duration = round(time.monotonic() - started, 2)
        record = dict(step=name, product=product, status=status, duration_seconds=duration)
        folder = ROOT / "dist"
        folder.mkdir(exist_ok=True)
        with (folder / "build-stages.jsonl").open("a", encoding="utf-8") as output:
            output.write(json.dumps(record) + "\n")
        summary = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary:
            with open(summary, "a", encoding="utf-8") as output:
                output.write(
                    f"- **{name}{' / ' + product.upper() if product else ''}**: {status} ({duration:.2f}s)\n"
                )
        print(f"{status.upper()} {name} ({duration:.2f}s)", flush=True)


def build():
    run_step("fetch", fetch_runtime)
    run_step("compile", compile_apps)
    archives = []
    for product in PRODUCTS:
        for name, operation in PRODUCT_STEPS.items():
            result = run_step(name, operation, product)
            if name == "archive":
                archives.append(result)
    return archives


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "step", nargs="?", default="all", choices=["all", "fetch", "compile", *PRODUCT_STEPS]
    )
    parser.add_argument("--product", choices=PRODUCTS)
    args = parser.parse_args()
    if args.step in PRODUCT_STEPS and not args.product:
        parser.error("--product is required for a product step")
    if args.step not in PRODUCT_STEPS and args.product:
        parser.error("--product is only valid for a product step")
    if args.step == "all":
        return build()
    if args.step in ("fetch", "compile"):
        return run_step(args.step, {"fetch": fetch_runtime, "compile": compile_apps}[args.step])
    return run_step(args.step, PRODUCT_STEPS[args.step], args.product)


if __name__ == "__main__":
    main()

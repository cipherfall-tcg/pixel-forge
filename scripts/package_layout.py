"""Release naming and isolation rules shared by build, verification and publisher."""

from pathlib import Path

PRODUCTS = ("gui", "cli")
TARGETS = {"linux-x64": "tar.gz", "windows-x64": "zip", "macos-arm64": "zip", "macos-x64": "zip"}


def archive_name(tag, product, target):
    if product not in PRODUCTS:
        raise ValueError("Unknown product")
    return f"pixel-forge-{product}-{tag}-{target}.{TARGETS[target]}"


def dmg_name(tag, target):
    if target not in ("macos-arm64", "macos-x64"):
        raise ValueError("DMG is only available for Mac GUI targets")
    return f"pixel-forge-gui-{tag}-{target}.dmg"


def expected_archives(tag):
    return [archive_name(tag, product, target) for product in PRODUCTS for target in TARGETS] + [
        dmg_name(tag, target) for target in ("macos-arm64", "macos-x64")
    ]


def app_name(product):
    return "Pixel Forge.app" if product == "gui" else "Pixel Forge CLI.app"


def executable(stage, product, system):
    base = Path(stage) / app_name(product) / "Contents/MacOS" if system == "macos" else Path(stage)
    name = "pixel-forge-gui" if product == "gui" else "pixel-forge"
    return base / (name + (".exe" if system == "windows" else ""))


def check_layout(stage, product, system):
    stage = Path(stage)
    other = "pixel-forge" if product == "gui" else "pixel-forge-gui"
    forbidden = {other, other + ".exe"}
    if product == "cli":
        forbidden.update({"pixel-forge-worker", "pixel-forge-worker.exe"})
    if any(p.is_file() and p.name in forbidden for p in stage.rglob("*")):
        raise RuntimeError(f"{product.upper()} package contains another product's executable")
    if not executable(stage, product, system).is_file():
        raise RuntimeError(f"{product.upper()} entry point missing")
    if product == "gui":
        worker = (
            stage / app_name(product) / "Contents/MacOS/pixel-forge-worker"
            if system == "macos"
            else stage
            / "_internal"
            / ("pixel-forge-worker.exe" if system == "windows" else "pixel-forge-worker")
        )
        if not worker.is_file():
            raise RuntimeError("GUI private worker missing")
    elif system == "macos" and not (stage / "pixel-forge").is_file():
        raise RuntimeError("Mac CLI launcher missing")

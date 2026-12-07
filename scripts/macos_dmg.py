"""Drag-to-Applications disk images and verification of a copied installation."""

import json
import os
import plistlib
import re
import shutil
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

try:
    from .macos_bundle import check_finder_launch, validate_bundle
    from .macos_signing import archive_evidence, command, signing_environment, verify_app
    from .package_smoke import run_smoke
except ImportError:
    from macos_bundle import check_finder_launch, validate_bundle
    from macos_signing import archive_evidence, command, signing_environment, verify_app
    from package_smoke import run_smoke


def make_background(path):
    """Draw the installer around Finder's live icons, including their dark labels."""
    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("RGB", (680, 390), "#080f20")
    draw = ImageDraw.Draw(image)
    # A quiet navy gradient and pixel grid frame the installation area.
    for y in range(390):
        t = y / 389
        draw.line((0, y, 679, y), fill=(8 + int(6 * t), 15 + int(10 * t), 32 + int(13 * t)))
    for x in range(20, 680, 20):
        for y in range(10, 390, 20):
            draw.point((x, y), fill="#1b2b43")
    draw.rectangle((0, 0, 225, 3), fill="#00e5ff")
    draw.rectangle((226, 0, 452, 3), fill="#cc00ff")
    draw.rectangle((453, 0, 679, 3), fill="#ffbd2e")

    font_path = Path("/System/Library/Fonts/Supplemental/Arial.ttf")
    bold_path = font_path.with_name("Arial Bold.ttf")

    def font(size, *, bold=False):
        candidate = bold_path if bold else font_path
        return (
            ImageFont.truetype(str(candidate), size)
            if candidate.exists()
            else ImageFont.load_default(size=size)
        )

    icon_path = Path(__file__).resolve().parents[1] / "pixel_forge/assets/icon.png"
    with Image.open(icon_path) as source:
        icon = source.convert("RGBA").resize((64, 64), Image.Resampling.NEAREST)
    image.paste(icon, (30, 25), icon)
    draw.text((110, 25), "C I P H E R F A L L", font=font(11, bold=True), fill="#8ca9c4")
    draw.text((108, 40), "Pixel Forge", font=font(34, bold=True), fill="#f2f7ff")

    # Stepped tiles echo the cyan/magenta artwork being forged in the app icon.
    for x, y, size, color in [
        (567, 36, 14, "#1b4860"),
        (587, 36, 14, "#00bcd7"),
        (607, 36, 14, "#8df8ff"),
        (587, 56, 14, "#563074"),
        (607, 56, 14, "#cc00ff"),
        (627, 56, 8, "#ffbd2e"),
        (607, 76, 8, "#354767"),
    ]:
        draw.rectangle((x, y, x + size - 1, y + size - 1), fill=color)

    draw.line((32, 103, 648, 103), fill="#273953")
    draw.text((32, 117), "01", font=font(13, bold=True), fill="#00e5ff")
    draw.text(
        (62, 115), "Drag Pixel Forge to Applications", font=font(19, bold=True), fill="#e5efff"
    )

    # Pale cards preserve contrast for Finder labels in either macOS appearance.
    # Leave room below the 100px icons for the app's full filename and selection.
    for left, accent in [(76, "#00d7ed"), (396, "#c075ed")]:
        draw.rounded_rectangle((left, 150, left + 208, 300), radius=14, fill="#050c19")
        draw.rounded_rectangle(
            (left, 146, left + 208, 296), radius=14, fill="#e3eef6", outline="#abc5d8"
        )
        draw.rounded_rectangle((left + 76, 146, left + 132, 149), radius=1, fill=accent)

    draw.text((340, 174), "DRAG", anchor="mt", font=font(10, bold=True), fill="#91afc8")
    draw.polygon(
        [(312, 200), (350, 200), (350, 190), (370, 208), (350, 226), (350, 216), (312, 216)],
        fill="#00d7ed",
    )
    for x in (300, 292):
        draw.rectangle((x, 204, x + 3, 211), fill="#346078")

    draw.text((32, 326), "02", font=font(13, bold=True), fill="#ffcf67")
    draw.text(
        (62, 324),
        "Eject this disk. Open Pixel Forge from Applications.",
        font=font(15),
        fill="#c0d1e4",
    )
    draw.text((62, 351), "Your next pixel starts here.", font=font(12), fill="#809bb6")
    image.save(path)


def image_settings(app, background, icon):
    return dict(
        format="UDZO",
        filesystem="HFS+",
        compression_level=6,
        files=[str(app)],
        symlinks={"Applications": "/Applications"},
        background=str(background),
        icon=str(icon),
        icon_locations={"Pixel Forge.app": (180, 205), "Applications": (500, 205)},
        window_rect=((100, 100), (680, 390)),
        default_view="icon-view",
        icon_size=100,
        text_size=14,
        arrange_by=None,
        show_status_bar=False,
        show_tab_view=False,
        show_toolbar=False,
        show_pathbar=False,
        show_sidebar=False,
        show_icon_preview=False,
        # SetFile extension-hiding writes FinderInfo onto the signed app and
        # invalidates strict signature verification after a drag/copy. Keep all
        # presentation changes in the volume's .DS_Store and background instead.
        hide_extensions=[],
    )


def create_image(app, target, icon):
    from dmgbuild import build_dmg

    if not app.is_dir() or app.is_symlink():
        raise RuntimeError("DMG requires a real GUI application bundle")
    target.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory(prefix="pixel-forge-dmg-background-") as directory:
        background = Path(directory) / "install.png"
        make_background(background)
        build_dmg(
            str(target),
            "Pixel Forge",
            settings=image_settings(app, background, icon),
            lookForHiDPI=False,
        )
    command(["hdiutil", "verify", str(target)], timeout=180)


def sign_image(image):
    signing_environment()
    command(
        [
            "codesign",
            "--force",
            "--sign",
            os.environ["PIXEL_FORGE_SIGNING_IDENTITY"],
            "--timestamp",
            "--keychain",
            os.environ["PIXEL_FORGE_SIGNING_KEYCHAIN"],
            "--identifier",
            "org.cipherfall.pixel-forge.dmg",
            str(image),
        ]
    )
    return verify_image_signature(image, notarized=False)


def verify_image_signature(image, *, notarized=True):
    command(["codesign", "--verify", "--strict", "--verbose=2", str(image)])
    details = command(["codesign", "--display", "--verbose=4", str(image)]).stderr
    team = re.search(r"^TeamIdentifier=([A-Z0-9]{10})$", details, re.M)
    if (
        not team
        or "Authority=Developer ID Application:" not in details
        or team[1] != os.environ.get("PIXEL_FORGE_TEAM_ID")
    ):
        raise RuntimeError("DMG must use the expected Developer ID Application team")
    if notarized:
        command(["xcrun", "stapler", "validate", str(image)])
        command(
            [
                "spctl",
                "--assess",
                "--type",
                "open",
                "--context",
                "context:primary-signature",
                "--verbose=4",
                str(image),
            ]
        )
    return team[1]


def notarize_image(image, evidence):
    signing_environment()
    auth = [
        "--keychain-profile",
        os.environ["PIXEL_FORGE_NOTARY_PROFILE"],
        "--keychain",
        os.environ["PIXEL_FORGE_SIGNING_KEYCHAIN"],
    ]
    result = command(
        [
            "xcrun",
            "notarytool",
            "submit",
            str(image),
            *auth,
            "--wait",
            "--timeout",
            "20m",
            "--output-format",
            "json",
        ],
        check=False,
        timeout=1500,
    )
    try:
        record = json.loads(result.stdout)
    except ValueError:
        raise RuntimeError(
            f"DMG notarization returned no JSON result (exit {result.returncode})"
        ) from None
    evidence.write_text(json.dumps(record, indent=2) + "\n")
    if result.returncode or record.get("status") != "Accepted":
        if record.get("id"):
            command(
                [
                    "xcrun",
                    "notarytool",
                    "log",
                    record["id"],
                    *auth,
                    str(evidence.with_name("notary-dmg-log.json")),
                ],
                check=False,
            )
        raise RuntimeError("Apple did not accept the DMG notarization")
    for attempt in range(4):
        if command(["xcrun", "stapler", "staple", str(image)], check=False).returncode == 0:
            break
        if attempt == 3:
            raise RuntimeError("DMG ticket stapling failed")
        time.sleep(10)
    team = verify_image_signature(image)
    record.update(team_id=team, stapled=True, signature_verified=True, gatekeeper_verified=True)
    evidence.write_text(json.dumps(record, indent=2) + "\n")
    archive_evidence(image, record)
    return record


@contextmanager
def mounted_image(image):
    """Mount only our image read-only; never recursively delete a mounted volume."""
    folder = Path(tempfile.mkdtemp(prefix="pixel-forge-mounted-"))
    mount = folder / "volume"
    mount.mkdir()
    attached = False
    try:
        subprocess.run(
            [
                "hdiutil",
                "attach",
                "-readonly",
                "-nobrowse",
                "-plist",
                "-mountpoint",
                str(mount),
                str(image),
            ],
            check=True,
            capture_output=True,
            timeout=120,
        )
        attached = True
        yield mount
    finally:
        if attached or mount.is_mount():
            for attempt in range(3):
                result = subprocess.run(
                    ["hdiutil", "detach", *(["-force"] if attempt == 2 else []), str(mount)],
                    capture_output=True,
                    timeout=60,
                )
                if result.returncode == 0:
                    break
                time.sleep(2)
            else:
                raise RuntimeError(f"Could not detach test disk image; mount retained at {mount}")
        if not mount.is_mount():
            shutil.rmtree(folder)


def verify_installation(image, *, signed):
    command(["hdiutil", "verify", str(image)], timeout=180)
    if signed:
        verify_image_signature(image)
    with mounted_image(image) as volume:
        applications = volume / "Applications"
        if not applications.is_symlink() or applications.readlink() != Path("/Applications"):
            raise RuntimeError("DMG is missing its Applications shortcut")
        visible = {p.name for p in volume.iterdir() if not p.name.startswith(".")}
        if visible != {"Pixel Forge.app", "Applications"}:
            raise RuntimeError("DMG must contain only the GUI app and Applications shortcut")
        app = volume / "Pixel Forge.app"
        if app.is_symlink() or not app.is_dir():
            raise RuntimeError("GUI app missing from DMG")
        if not (volume / ".DS_Store").is_file():
            raise RuntimeError("DMG Finder layout missing")
        if not (volume / ".background.png").is_file():
            raise RuntimeError("DMG installation background missing")
        # Exercise the same copy as a drag, without writing to the runner's /Applications.
        with tempfile.TemporaryDirectory(prefix="pixel-forge-installed-") as directory:
            copied = Path(directory) / "Applications" / "Pixel Forge.app"
            copied.parent.mkdir()
            command(["ditto", str(app), str(copied)], timeout=180)
            validate_bundle(copied, "gui")
            if signed:
                verify_app(copied)
            info = plistlib.loads((copied / "Contents/Info.plist").read_bytes())
            record = run_smoke(copied / "Contents/MacOS/pixel-forge-gui", "gui")
            check_finder_launch(copied)
            record.update(
                dmg=image.name,
                version=info["CFBundleShortVersionString"],
                drag_copy_verified=True,
                applications_shortcut=True,
                finder_layout_verified=True,
            )
            return record

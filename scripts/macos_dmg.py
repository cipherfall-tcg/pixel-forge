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
    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("RGB", (680, 390), "#eff7fc")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 680, 106), fill="#0b1830")
    font_path = Path("/System/Library/Fonts/Supplemental/Arial.ttf")

    def font(size):
        return (
            ImageFont.truetype(str(font_path), size)
            if font_path.exists()
            else ImageFont.load_default(size=size)
        )

    draw.text((340, 20), "PIXEL FORGE", anchor="mt", font=font(28), fill="#ffcf67")
    draw.text(
        (340, 64), "Drag the app onto Applications", anchor="mt", font=font(20), fill="#87efff"
    )
    draw.polygon(
        [(290, 194), (354, 194), (354, 174), (394, 205), (354, 236), (354, 216), (290, 216)],
        fill="#10b7d5",
    )
    draw.text(
        (340, 344),
        "Then eject this disk and open Pixel Forge from Applications.",
        anchor="mt",
        font=font(16),
        fill="#253e58",
    )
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

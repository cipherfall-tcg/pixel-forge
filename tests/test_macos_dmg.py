import hashlib
import json
import os
import plistlib
import shutil
import subprocess
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from scripts import macos_dmg as dmg
from scripts.publish_release import download_table


class MacDmgTests(unittest.TestCase):
    def test_image_settings_do_not_modify_signed_app_finder_metadata(self):
        app = Path("Pixel Forge.app")
        settings = dmg.image_settings(app, Path("install.png"), Path("icon.icns"))
        self.assertEqual(settings["files"], [str(app)])
        self.assertEqual(settings["symlinks"], {"Applications": "/Applications"})
        self.assertEqual(settings["hide_extensions"], [])
        self.assertNotIn("hide", settings)
        self.assertEqual(set(settings["icon_locations"]), {"Pixel Forge.app", "Applications"})

    def test_manual_mac_downloads_prefer_dmg_and_cli_remains_separate(self):
        table = download_table("v0.2.1")
        for target in ("macos-arm64", "macos-x64"):
            self.assertIn(f"pixel-forge-gui-v0.2.1-{target}.dmg", table)
            self.assertIn(f"pixel-forge-cli-v0.2.1-{target}.zip", table)
            self.assertNotIn(f"pixel-forge-gui-v0.2.1-{target}.zip", table)

    def test_notarization_hashes_final_stapled_disk_image_and_rejects_invalid_submission(self):
        with tempfile.TemporaryDirectory() as directory:
            image = Path(directory) / "gui.dmg"
            image.write_bytes(b"signed disk image")
            evidence = Path(directory) / "evidence.json"
            calls = []

            def command(args, **kwargs):
                calls.append(args)
                if "staple" in args:
                    image.write_bytes(b"signed disk image plus ticket")
                return subprocess.CompletedProcess(
                    args, 0, json.dumps(dict(status="Accepted", id="apple-submission")), ""
                )

            with (
                patch.dict(
                    os.environ,
                    PIXEL_FORGE_NOTARY_PROFILE="profile",
                    PIXEL_FORGE_SIGNING_KEYCHAIN="keychain",
                ),
                patch.object(dmg, "signing_environment"),
                patch.object(dmg, "command", side_effect=command),
                patch.object(dmg, "verify_image_signature", return_value="ABCDE12345"),
            ):
                dmg.notarize_image(image, evidence)
                record = json.loads((image.parent / "gui.dmg.notarization.json").read_text())
                self.assertEqual(record["sha256"], hashlib.sha256(image.read_bytes()).hexdigest())
                self.assertTrue(record["stapled"])
                submit = next(args for args in calls if "submit" in args)
                self.assertEqual(submit[3], str(image))
                calls.clear()
                with patch.object(
                    dmg,
                    "command",
                    return_value=subprocess.CompletedProcess(
                        [], 0, '{"status":"Invalid","id":"rejected"}', ""
                    ),
                ) as run:
                    with self.assertRaisesRegex(RuntimeError, "did not accept"):
                        dmg.notarize_image(image, evidence)
                self.assertFalse(any("staple" in call.args[0] for call in run.call_args_list))
                self.assertTrue(any("log" in call.args[0] for call in run.call_args_list))

    def test_signature_verification_checks_expected_team_and_disk_image_gatekeeper_policy(self):
        details = "Authority=Developer ID Application: Example\nTeamIdentifier=ABCDE12345\n"
        with (
            patch.dict(os.environ, PIXEL_FORGE_TEAM_ID="ABCDE12345"),
            patch.object(
                dmg, "command", return_value=subprocess.CompletedProcess([], 0, "", details)
            ) as run,
        ):
            self.assertEqual(dmg.verify_image_signature(Path("gui.dmg")), "ABCDE12345")
            self.assertTrue(
                any("context:primary-signature" in c.args[0] for c in run.call_args_list)
            )
            with patch.dict(os.environ, PIXEL_FORGE_TEAM_ID="OTHER12345"):
                with self.assertRaisesRegex(RuntimeError, "expected Developer ID"):
                    dmg.verify_image_signature(Path("gui.dmg"))

    @unittest.skipIf(os.name == "nt", "Unix Applications shortcut")
    def test_installation_verifies_copied_app_and_rejects_wrong_shortcut(self):
        with tempfile.TemporaryDirectory() as directory:
            volume = Path(directory)
            app = volume / "Pixel Forge.app"
            (app / "Contents").mkdir(parents=True)
            (app / "Contents/Info.plist").write_bytes(
                plistlib.dumps(dict(CFBundleShortVersionString="0.2.1"))
            )
            (volume / "Applications").symlink_to("/Applications")
            (volume / ".DS_Store").touch()
            (volume / ".background.png").touch()

            @contextmanager
            def mounted(_):
                yield volume

            def command(args, **kwargs):
                if args[0] == "ditto":
                    shutil.copytree(args[1], args[2])

            with (
                patch.object(dmg, "mounted_image", mounted),
                patch.object(dmg, "command", side_effect=command),
                patch.object(dmg, "verify_image_signature"),
                patch.object(dmg, "verify_app") as verify,
                patch.object(dmg, "validate_bundle"),
                patch.object(dmg, "run_smoke", return_value=dict(ok=True)),
                patch.object(dmg, "check_finder_launch") as launch,
            ):
                record = dmg.verify_installation(volume / "gui.dmg", signed=True)
                self.assertTrue(record["drag_copy_verified"])
                installed = launch.call_args.args[0]
                self.assertNotEqual(installed, app)
                self.assertEqual(installed.parent.name, "Applications")
                verify.assert_called_once_with(installed)
                (volume / "Applications").unlink()
                (volume / "Applications").symlink_to("/tmp")
                with self.assertRaisesRegex(RuntimeError, "Applications shortcut"):
                    dmg.verify_installation(volume / "gui.dmg", signed=True)

    def test_mount_is_detached_even_when_installation_check_fails(self):
        calls = []

        def run(args, **kwargs):
            calls.append(args)
            return subprocess.CompletedProcess(args, 0, b"", b"")

        with patch.object(dmg.subprocess, "run", side_effect=run):
            with self.assertRaisesRegex(RuntimeError, "fixture failure"):
                with dmg.mounted_image(Path("gui.dmg")) as volume:
                    self.assertTrue(volume.is_dir())
                    raise RuntimeError("fixture failure")
        self.assertEqual(calls[-1][:2], ["hdiutil", "detach"])
        self.assertFalse(volume.parent.exists())

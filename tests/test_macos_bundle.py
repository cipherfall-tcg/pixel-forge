import json
import plistlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.macos_bundle import check_finder_launch, validate_bundle


class MacBundleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.app = Path(self.temp.name) / "Pixel Forge.app"
        folder = self.app / "Contents/MacOS"
        folder.mkdir(parents=True)
        self.gui = folder / "pixel-forge-gui"
        self.gui.write_text("gui")
        self.gui.chmod(0o755)
        self.info = self.app / "Contents/Info.plist"
        resources = self.app / "Contents/Resources"
        resources.mkdir()
        (resources / "icon.icns").write_bytes(b"icns" + (8).to_bytes(4, "big"))
        self.write_info(
            CFBundleExecutable="pixel-forge-gui",
            LSBackgroundOnly=False,
            CFBundleIconFile="icon.icns",
        )

    def tearDown(self):
        self.temp.cleanup()

    def write_info(self, **values):
        values.setdefault("CFBundleIconFile", "icon.icns")
        self.info.write_bytes(plistlib.dumps(values))

    def test_rejects_cli_entry_point_and_background_mode(self):
        self.assertEqual(validate_bundle(self.app), self.gui)
        self.write_info(CFBundleExecutable="pixel-forge")
        with self.assertRaisesRegex(RuntimeError, "Finder must launch"):
            validate_bundle(self.app)
        for flag in ("LSBackgroundOnly", "LSUIElement"):
            self.write_info(CFBundleExecutable="pixel-forge-gui", **{flag: True})
            with self.assertRaisesRegex(RuntimeError, "foreground"):
                validate_bundle(self.app)
        self.write_info(CFBundleExecutable="pixel-forge-gui")
        self.gui.unlink()
        with self.assertRaisesRegex(RuntimeError, "missing"):
            validate_bundle(self.app)

    def test_bundle_requires_native_icon_resource(self):
        (self.app / "Contents/Resources/icon.icns").unlink()
        with self.assertRaisesRegex(RuntimeError, "icon is missing"):
            validate_bundle(self.app)

    def test_launch_services_requires_success_from_application(self):
        def launch(args, **kwargs):
            self.assertEqual(args[:3], ["open", "-n", "-W"])
            self.assertIn(str(self.app.resolve()), args)
            Path(args[args.index("--stdout") + 1]).write_text(
                json.dumps(dict(ok=True, frozen=True))
            )

        with patch("scripts.macos_bundle.subprocess.run", side_effect=launch):
            self.assertTrue(check_finder_launch(self.app)["ok"])
        with patch("scripts.macos_bundle.subprocess.run"):
            with self.assertRaisesRegex(RuntimeError, "did not finish"):
                check_finder_launch(self.app)

    def test_cli_bundle_validates_its_own_background_entry_point(self):
        cli = self.gui.with_name("pixel-forge")
        self.gui.rename(cli)
        self.write_info(CFBundleExecutable="pixel-forge", LSBackgroundOnly=True)
        self.assertEqual(validate_bundle(self.app, "cli"), cli)
        with self.assertRaisesRegex(RuntimeError, "Finder must launch"):
            validate_bundle(self.app, "gui")

    def test_windowed_finder_launch_can_report_through_a_file(self):
        def launch(args, **kwargs):
            result = Path(args[args.index("--smoke-result-file") + 1])
            result.write_text(json.dumps(dict(ok=True, frozen=True, product="gui")))

        with patch("scripts.macos_bundle.subprocess.run", side_effect=launch):
            self.assertTrue(check_finder_launch(self.app)["ok"])

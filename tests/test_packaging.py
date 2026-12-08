import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pixel_forge import runtime
from pixel_forge.smoke_result import emit
from scripts.package_layout import (
    app_name,
    archive_name,
    check_layout,
    dmg_name,
    executable,
    expected_archives,
)
from scripts.package_smoke import run_smoke


class PackagingTests(unittest.TestCase):
    def test_windows_offscreen_fonts_use_system_directory_and_respect_overrides(self):
        with tempfile.TemporaryDirectory() as directory:
            fonts = Path(directory) / "Fonts"
            fonts.mkdir()
            for variable in ("SystemRoot", "WINDIR"):
                with (
                    patch.object(runtime.sys, "platform", "win32"),
                    patch.dict(os.environ, {variable: directory}, clear=True),
                ):
                    runtime.configure_qt_fonts()
                    self.assertEqual(os.environ["QT_QPA_FONTDIR"], str(fonts))
                    os.environ["QT_QPA_FONTDIR"] = "custom-fonts"
                    runtime.configure_qt_fonts()
                    self.assertEqual(os.environ["QT_QPA_FONTDIR"], "custom-fonts")
            fonts.rmdir()
            with (
                patch.object(runtime.sys, "platform", "win32"),
                patch.dict(os.environ, {"SystemRoot": directory}, clear=True),
            ):
                runtime.configure_qt_fonts()
                self.assertNotIn("QT_QPA_FONTDIR", os.environ)
            with (
                patch.object(runtime.sys, "platform", "linux"),
                patch.dict(os.environ, {"SystemRoot": directory}, clear=True),
            ):
                runtime.configure_qt_fonts()
                self.assertNotIn("QT_QPA_FONTDIR", os.environ)

    def test_release_has_ten_distinct_archives_and_gui_disk_images(self):
        names = expected_archives("v0.1.4")
        self.assertEqual(len(names), 10)
        self.assertEqual(len(set(names)), 10)
        self.assertIn("pixel-forge-gui-v0.1.4-macos-arm64.zip", names)
        self.assertIn("pixel-forge-cli-v0.1.4-linux-x64.tar.gz", names)
        self.assertIn("pixel-forge-gui-v0.1.4-macos-arm64.dmg", names)
        self.assertIn("pixel-forge-gui-v0.1.4-macos-x64.dmg", names)
        with self.assertRaises(ValueError):
            dmg_name("v1", "windows-x64")
        with self.assertRaises(ValueError):
            archive_name("v1", "combined", "linux-x64")

    def test_isolated_layouts_reject_public_cli_in_gui_and_gui_in_cli(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            for system in ("linux", "windows", "macos"):
                for product in ("gui", "cli"):
                    stage = folder / (system + product)
                    entry = executable(stage, product, system)
                    entry.parent.mkdir(parents=True)
                    entry.touch()
                    if product == "gui":
                        worker = (
                            entry.with_name("pixel-forge-worker")
                            if system == "macos"
                            else stage
                            / "_internal"
                            / (
                                "pixel-forge-worker.exe"
                                if system == "windows"
                                else "pixel-forge-worker"
                            )
                        )
                        worker.parent.mkdir(exist_ok=True)
                        worker.touch()
                    elif system == "macos":
                        (stage / "pixel-forge").touch()
                    check_layout(stage, product, system)
                    other = "pixel-forge" if product == "gui" else "pixel-forge-gui"
                    unwanted = entry.with_name(other + (".exe" if system == "windows" else ""))
                    unwanted.touch()
                    with self.assertRaisesRegex(RuntimeError, "another product"):
                        check_layout(stage, product, system)

    def test_source_worker_accepts_json_without_cli_entry_point(self):
        import subprocess

        from PIL import Image

        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "input.png"
            Image.new("RGB", (2, 3)).save(source)
            result = subprocess.run(
                [sys.executable, "-m", "pixel_forge.worker"],
                input=json.dumps(dict(kind="inspect", source=str(source))),
                text=True,
                capture_output=True,
                check=True,
                timeout=15,
            )
            record = json.loads(result.stdout)
            self.assertTrue(record["ok"])
            self.assertEqual(record["size"], [2, 3])

    def test_gui_worker_is_private_and_has_no_cli_dependency(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            for system in ("linux", "win32", "darwin"):
                gui = folder / app_name("gui") / "Contents/MacOS/pixel-forge-gui"
                expected = (
                    gui.with_name("pixel-forge-worker")
                    if system == "darwin"
                    else folder
                    / ("pixel-forge-worker.exe" if system == "win32" else "pixel-forge-worker")
                )
                with (
                    patch.object(sys, "frozen", True, create=True),
                    patch.object(sys, "_MEIPASS", str(folder), create=True),
                    patch.object(sys, "executable", str(gui)),
                    patch.object(sys, "platform", system),
                ):
                    self.assertEqual(runtime.worker_command(), [str(expected)])

    def test_windowed_smoke_result_needs_no_stdout(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "windowed result.json"
            with (
                patch.object(
                    sys, "argv", ["gui", "--self-test", "--smoke-result-file", str(target)]
                ),
                patch.object(sys, "stdout", None),
            ):
                emit(dict(ok=True, product="gui", frozen=True))
            self.assertEqual(json.loads(target.read_text())["product"], "gui")

    def test_package_smoke_verifies_the_product_through_result_file(self):
        def invoke(args, **kwargs):
            Path(args[-1]).write_text(json.dumps(dict(ok=True, product="gui", frozen=True)))
            return type("Result", (), dict(stdout="", stderr=""))()

        with patch("scripts.package_smoke.subprocess.run", side_effect=invoke):
            self.assertTrue(run_smoke("windowed.exe", "gui")["ok"])
            with self.assertRaisesRegex(RuntimeError, "wrong product"):
                run_smoke("windowed.exe", "cli")

    def test_cli_self_test_does_not_import_desktop_gui(self):
        import subprocess

        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; from pixel_forge.cli_smoke import main; main(); assert 'pixel_forge.gui' not in sys.modules",
            ],
            check=True,
            capture_output=True,
            text=True,
            env=dict(os.environ, QT_QPA_PLATFORM="offscreen"),
        )
        self.assertEqual(json.loads(result.stdout.splitlines()[-1])["product"], "cli")

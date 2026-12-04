import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import build


class BuildStageTests(unittest.TestCase):
    def test_full_build_preserves_phase_order_for_both_products(self):
        calls = []

        def record(name):
            return lambda product: calls.append((name, product))

        with (
            patch.object(
                build,
                "run_step",
                side_effect=lambda name, fn, product=None: fn(product) if product else fn(),
            ),
            patch.object(build, "fetch_runtime", side_effect=lambda: calls.append(("fetch", None))),
            patch.object(
                build, "compile_apps", side_effect=lambda: calls.append(("compile", None))
            ),
            patch.object(
                build, "PRODUCT_STEPS", {name: record(name) for name in build.PRODUCT_STEPS}
            ),
        ):
            build.build()
        expected = [("fetch", None), ("compile", None)]
        expected += [(name, product) for product in ("gui", "cli") for name in build.PRODUCT_STEPS]
        self.assertEqual(calls, expected)
        for product in ("gui", "cli"):
            self.assertLess(calls.index(("sign", product)), calls.index(("smoke", product)))
            self.assertLess(calls.index(("notarize", product)), calls.index(("archive", product)))

    def test_stage_failure_is_recorded_and_propagated(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            summary = root / "summary.md"
            with (
                patch.object(build, "ROOT", root),
                patch.dict(os.environ, GITHUB_STEP_SUMMARY=str(summary)),
            ):
                with self.assertRaisesRegex(RuntimeError, "fixture failure"):
                    build.run_step(
                        "notarize",
                        lambda product: (_ for _ in ()).throw(RuntimeError("fixture failure")),
                        "gui",
                    )
            record = json.loads((root / "dist/build-stages.jsonl").read_text())
            self.assertEqual(
                (record["step"], record["product"], record["status"]), ("notarize", "gui", "failed")
            )
            self.assertGreaterEqual(record["duration_seconds"], 0)
            self.assertIn("notarize / GUI**: failed", summary.read_text())

    def test_accepted_notarization_is_required_before_release_archive(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "dist").mkdir()
            (root / "dist/macos-gui-notarization.json").write_text('{"status":"Invalid"}')
            with (
                patch.object(build, "ROOT", root),
                patch.object(build, "context", return_value=("0.1.5", "macos", "arm64")),
                patch.object(build, "signing_required", return_value=True),
                patch.object(build, "pack") as pack,
            ):
                with self.assertRaisesRegex(RuntimeError, "accepted"):
                    build.archive_product("gui")
                pack.assert_not_called()

    def test_standalone_step_requires_product_and_all_rejects_product(self):
        for arguments in (["build.py", "stage"], ["build.py", "all", "--product", "gui"]):
            with patch.object(build.sys, "argv", arguments):
                with self.assertRaises(SystemExit) as result:
                    build.main()
                self.assertEqual(result.exception.code, 2)

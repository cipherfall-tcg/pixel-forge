import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox

from pixel_forge import recipes, recovery
from pixel_forge.gui import Window
from pixel_forge.pixel_svg import decode

app = QApplication.instance() or QApplication([])


def wait(window):
    end = time.monotonic() + 45
    while window.process or window.queue:
        app.processEvents()
        QTest.qWait(10)
        if time.monotonic() > end:
            raise AssertionError(window.status.text())
    app.processEvents()


class RecipeGuiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        folder = Path(self.temp.name)
        self.library = folder / "recipes.json"
        self.library_patch = patch.object(recipes, "library_path", return_value=self.library)
        self.recovery_patch = patch.object(
            recovery, "recovery_directory", return_value=folder / "recovery"
        )
        self.library_patch.start()
        self.recovery_patch.start()
        self.w = Window()
        self.w.show()
        paths = []
        for index, size in enumerate(((4, 3), (6, 5))):
            source = folder / f"input-{index}.png"
            Image.new("RGBA", size, (10 + index, 20, 30, 80)).save(source)
            paths.append(str(source))
        self.w.load_images(paths)
        wait(self.w)
        self.workspaces = list(self.w.workspaces.values())

    def tearDown(self):
        self.w.project_dirty = False
        self.w.close()
        app.processEvents()
        self.library_patch.stop()
        self.recovery_patch.stop()
        self.temp.cleanup()

    def test_batch_chains_real_outputs_and_preserves_parameters_across_sessions(self):
        w = self.w
        steps = [
            {"method": "nearest_neighbor", "params": {"scale": 2}},
            {"method": "pad", "params": {"padding": 1}},
            {"method": "pixelpure", "params": {}},
        ]
        originals = [ws.session.input for ws in self.workspaces]
        w.run_recipe("Cards", steps, self.workspaces)
        # Mutating the source object or UI after queueing cannot alter this run.
        steps[0]["params"]["scale"] = 3
        w.factor.setValue(9)
        wait(w)
        for ws, root, size in zip(self.workspaces, originals, ((10, 8), (14, 12))):
            self.assertEqual(ws.session.input, root)
            final = ws.session.nodes[ws.chosen]
            self.assertEqual(final.size, size)
            self.assertEqual(ws.session.selected, final.id)
            self.assertEqual(len(ws.session.nodes), 4)
            captured = recipes.capture(ws.session, final.id)
            self.assertEqual(
                [s["method"] for s in captured], ["nearest_neighbor", "pad", "pixelpure"]
            )
            self.assertEqual(captured[0]["params"], {"scale": 2})
            pixels = decode(final.path.read_bytes())
            self.assertEqual(pixels.getpixel((0, 0))[3], 0)
            self.assertEqual(pixels.getpixel((2, 2))[3], 80)
            self.assertIn("complete", ws.status)
        with patch.object(QInputDialog, "getText", return_value=("Cards", True)):
            w.save_recipe()
        self.assertEqual(recipes.load()["Cards"][0]["params"], {"scale": 2})
        reopened = Window()
        try:
            with patch.object(QInputDialog, "getItem", return_value=("Cards", True)):
                self.assertEqual(reopened.select_recipe("Choose")[0], "Cards")
        finally:
            reopened.project_dirty = False
            reopened.close()
        self.assertEqual(w.jobs_done, 6)
        self.assertEqual(w.jobs_total, 6)

    def test_failed_step_skips_its_tail_continues_other_images_and_retries_tail(self):
        w = self.w
        steps = [
            {"method": "nearest_neighbor", "params": {"scale": 1}},
            {"method": "crop", "params": {"bounds": [0, 0, 5, 5]}},
            {"method": "nearest_neighbor", "params": {"scale": 2}},
        ]
        w.run_recipe("Crop", steps, self.workspaces)
        wait(w)
        failed, succeeded = self.workspaces
        self.assertEqual(len(failed.session.nodes), 2)
        self.assertEqual(len(failed.failed), 1)
        self.assertIsNone(failed.chosen)
        self.assertIn("step 2", failed.status)
        self.assertEqual(succeeded.session.nodes[succeeded.chosen].size, (10, 10))
        self.assertEqual(w.jobs_done, w.jobs_total)
        completed = set(failed.session.nodes)
        failed.failed[0][1]["params"]["bounds"] = [0, 0, 3, 3]
        w.activate_workspace(failed.id)
        w.retry()
        wait(w)
        self.assertFalse(failed.failed)
        self.assertEqual(len(failed.session.nodes), 4)
        self.assertTrue(completed <= failed.session.nodes.keys())
        self.assertEqual(failed.session.nodes[failed.chosen].size, (6, 6))

    def test_limit_failure_before_worker_does_not_block_other_images(self):
        w = self.w
        w.limit.setValue(1)
        for ws in self.workspaces:
            ws.chosen = ws.session.input
        steps = [{"method": "nearest_neighbor", "params": {"scale": 16}}] * 2
        w.run_recipe("Too large", steps, self.workspaces)
        wait(w)
        small, large = self.workspaces
        self.assertEqual(len(small.session.nodes), 3)
        self.assertIsNotNone(small.chosen)
        self.assertEqual(len(large.session.nodes), 2)
        self.assertIn("step 2", large.status)
        self.assertIn("limit", large.status)
        self.assertIsNone(large.chosen)
        self.assertEqual(w.jobs_done, w.jobs_total)

    def test_ui_checked_scope_replace_delete_and_cancel(self):
        w = self.w
        recipe = [{"method": "nearest_neighbor", "params": {"scale": 2}}]
        recipes.update("Double", recipe)
        self.w.file_items[self.workspaces[1].id].setCheckState(Qt.CheckState.Unchecked)
        with (
            patch.object(QInputDialog, "getItem", return_value=("Double", True)),
            patch.object(QMessageBox, "exec", return_value=QMessageBox.StandardButton.Cancel),
        ):
            w.choose_recipe(True)
        self.assertFalse(w.queue)
        with (
            patch.object(QInputDialog, "getItem", return_value=("Double", True)),
            patch.object(QMessageBox, "exec", return_value=QMessageBox.StandardButton.Apply),
        ):
            w.command_actions["batch_recipe"].trigger()
        wait(w)
        self.assertEqual(len(self.workspaces[0].session.nodes), 2)
        self.assertEqual(len(self.workspaces[1].session.nodes), 1)
        before = self.library.read_bytes()
        with (
            patch.object(QInputDialog, "getText", return_value=("Double", True)),
            patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Cancel),
        ):
            w.save_recipe()
        self.assertEqual(self.library.read_bytes(), before)
        with (
            patch.object(QInputDialog, "getItem", return_value=("Double", True)),
            patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes),
        ):
            w.delete_recipe()
        self.assertEqual(recipes.load(), {})

    def test_cancel_keeps_completed_stage_and_does_not_run_tail(self):
        w = self.w
        ws = self.workspaces[0]
        w.run_recipe("Cancel", [{"method": "nearest_neighbor", "params": {"scale": 2}}] * 6, [ws])
        end = time.monotonic() + 20
        while len(ws.session.nodes) < 2:
            app.processEvents()
            QTest.qWait(10)
            self.assertLess(time.monotonic(), end)
        completed = set(ws.session.nodes)
        w.cancel()
        QTest.qWait(100)
        app.processEvents()
        self.assertFalse(w.process)
        self.assertFalse(w.queue)
        self.assertEqual(set(ws.session.nodes), completed)
        self.assertIsNone(ws.chosen)
        for parent, children in ws.session.rounds.items():
            self.assertTrue(all(ws.session.nodes[child].parent == parent for child in children))
        target = Path(self.temp.name) / "canceled.pixelforge"
        self.assertTrue(w.write_project(target))
        self.assertTrue(w.open_project_path(target))
        self.assertEqual(set(w.session.nodes), completed)

    def test_svg_editing_requires_permission_and_palette_records_effective_mapping(self):
        w = self.w
        source = Path(self.temp.name) / "vector.svg"
        source.write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" width="8" height="6">'
            '<circle cx="4" cy="3" r="2" fill="red"/></svg>'
        )
        w.load_image(str(source))
        wait(w)
        ws = w.workspace
        steps = [{"method": "pad", "params": {"padding": 1}}]
        w.run_recipe("SVG pad", steps, [ws])
        wait(w)
        self.assertIn("raster dimensions", ws.status)
        self.assertEqual(len(ws.session.nodes), 1)
        w.run_recipe("SVG pad", steps, [ws], rasterize=True)
        wait(w)
        self.assertEqual(ws.session.nodes[ws.chosen].size, (10, 8))
        w.activate_workspace(self.workspaces[0].id)
        w.queue_edit_batch([w.workspace], "reduce_palette", {"count": 1})
        wait(w)
        selected = w.session.nodes[w.session.selected]
        self.assertIn("mapping", selected.params)
        saved = recipes.capture(w.session, selected.id)
        self.assertEqual(saved[0]["params"]["mapping"], selected.params["mapping"])


if __name__ == "__main__":
    unittest.main()

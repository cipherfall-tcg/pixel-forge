import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["PIXEL_FORGE_RENDERER"] = "qt"
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog

from pixel_forge.gui import Window

app = QApplication.instance() or QApplication([])


def wait_for_idle(window, timeout=45):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        app.processEvents()
        if window.process is None and not window.queue:
            app.processEvents()
            return
        QTest.qWait(20)
    raise AssertionError("Worker queue did not finish: " + window.status.text())


class GuiTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.source = Path(self.folder.name) / "test.png"
        image = Image.new("RGBA", (12, 10))
        image.paste((10, 140, 180, 255), (2, 2, 10, 8))
        image.save(self.source)
        self.window = Window()
        self.window.show()
        app.processEvents()
        self.window.load_image(str(self.source))
        wait_for_idle(self.window)
        self.assertEqual(len(self.window.session.nodes), 1, self.window.status.text())

    def tearDown(self):
        self.window.close()
        app.processEvents()
        self.folder.cleanup()

    def test_generate_compare_branch_cache_export_and_zoom(self):
        w = self.window
        for method, checkbox in w.method_checks.items():
            checkbox.setChecked(method in ("pixelpure", "hq2x", "smooth"))
        QTest.mouseClick(w.generate_button, Qt.MouseButton.LeftButton)
        wait_for_idle(w)
        self.assertEqual(len(w.round_results), 3, w.status.text())
        self.assertEqual(w.failed, [])
        parent = w.session.input
        first_results = w.round_results.copy()
        count = len(w.session.nodes)
        w.start_comparison()
        self.assertIsNotNone(w.comparison)
        w.choose("b")
        first_favorite = w.session.selected
        w.choose("tie")
        self.assertTrue(w.session.shortlist)
        w.undo()
        self.assertEqual(w.comparison.champion, first_favorite)
        w.swap()
        w.choose("a")
        w.choose("skip")
        w.comparison = None
        w.select_node(first_results[0])
        w.use_input()
        self.assertNotEqual(w.session.input, parent)
        w.generate()
        wait_for_idle(w)
        self.assertEqual(len(w.round_results), 3)
        w.select_node(parent)
        w.use_input()
        w.generate()
        wait_for_idle(w)
        self.assertEqual(w.round_results, first_results)
        self.assertEqual(len(w.session.nodes), count + 3)
        w.select_node(first_results[0])
        w.toggle_shortlist()
        self.assertIn(first_results[0], w.session.shortlist)
        target = Path(self.folder.name) / "export.svg"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "SVG")):
            w.save_image()
        self.assertTrue(target.is_file())
        self.assertEqual(target.read_bytes(), w.session.nodes[first_results[0]].path.read_bytes())
        w.views[1].native()
        self.assertEqual(w.views[0].transform(), w.views[1].transform())
        w.change_background("Checkerboard")
        w.fit_views()
        w.copy_recipe()
        self.assertIn("Pixelpure", app.clipboard().text())
        with Image.open(self.source) as original:
            self.assertEqual(original.size, (12, 10))

    def test_cancel_pending_and_limits(self):
        w = self.window
        for method, checkbox in w.method_checks.items():
            checkbox.setChecked(method == "hq4x")
        w.generate()
        app.processEvents()
        w.cancel()
        wait_for_idle(w)
        self.assertIsNone(w.process)
        self.assertFalse(w.queue)
        self.assertEqual(len(w.session.nodes), 1)

    def test_drag_drop_png_export_and_failure_retry(self):
        from PySide6.QtCore import QMimeData, QPointF, QUrl
        from PySide6.QtGui import QDropEvent
        from PySide6.QtWidgets import QInputDialog, QMessageBox

        w = self.window
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(self.source))])
        event = QDropEvent(
            QPointF(10, 10),
            Qt.DropAction.CopyAction,
            mime,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            w.dropEvent(event)
        wait_for_idle(w)
        self.assertEqual(len(w.session.nodes), 1)
        exported = Path(self.folder.name) / "preview.png"
        with (
            patch.object(QInputDialog, "getInt", return_value=(24, True)),
            patch.object(QFileDialog, "getSaveFileName", return_value=(str(exported), "PNG")),
        ):
            w.export_png()
        wait_for_idle(w)
        with Image.open(exported) as image:
            self.assertEqual(image.size, (24, 20))
        node = w.session.nodes[w.session.input]
        request = dict(
            kind="convert",
            method="not-a-method",
            source=str(node.path),
            target=str(Path(self.folder.name) / "retry.svg"),
            params={},
            preview=str(Path(self.folder.name) / "retry.png"),
        )
        context = dict(
            kind="convert",
            label="Retry test",
            method="pixelpure",
            parent=node.id,
            params={},
            cache="retry-test",
        )
        w.enqueue(request, context)
        wait_for_idle(w)
        self.assertEqual(len(w.failed), 1)
        request["method"] = "pixelpure"
        w.retry()
        wait_for_idle(w)
        self.assertEqual(w.failed, [])
        self.assertIn("retry-test", w.session.cache)

    def test_oversized_candidates_are_not_queued(self):
        from PySide6.QtWidgets import QMessageBox

        w = self.window
        w.session.nodes[w.session.input].size = (10000, 10000)
        for method, checkbox in w.method_checks.items():
            checkbox.setChecked(method == "hq4x")
        with patch.object(QMessageBox, "information") as message:
            w.generate()
        self.assertTrue(message.called)
        self.assertFalse(w.queue)
        self.assertFalse(w.round_results)

    def test_comparison_resumes_after_inspecting_another_result(self):
        w = self.window
        for method, checkbox in w.method_checks.items():
            checkbox.setChecked(method in ("pixelpure", "hq2x", "smooth"))
        w.generate()
        wait_for_idle(w)
        w.start_comparison()
        w.choose("b")
        favorite = w.comparison.champion
        remaining = w.comparison.queue.copy()
        w.select_node(w.session.input)
        self.assertIsNone(w.comparison)
        w.start_comparison()
        self.assertEqual(w.comparison.champion, favorite)
        self.assertEqual(w.comparison.queue, remaining)

    def test_full_method_round(self):
        w = self.window
        w.generate()
        wait_for_idle(w)
        self.assertEqual(len(w.round_results), 12, w.status.text())
        self.assertFalse(w.failed)

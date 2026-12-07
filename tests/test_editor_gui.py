import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from pixel_forge import editing
from pixel_forge.editor import BatchEditDialog, EditorDialog, PaletteDialog
from pixel_forge.gui import Window

app = QApplication.instance() or QApplication([])


def wait(window, attr="process"):
    end = time.monotonic() + 30
    while getattr(window, attr) or getattr(window, "queue", []):
        app.processEvents()
        QTest.qWait(10)
        if time.monotonic() > end:
            raise AssertionError("Worker timed out")
    app.processEvents()


class EditorGuiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.window = Window()
        self.window.show()
        source = Path(self.temp.name) / "sprite.png"
        Image.new("RGBA", (8, 8), (20, 30, 40, 100)).save(source)
        self.window.load_image(str(source))
        wait(self.window)

    def tearDown(self):
        self.window.project_dirty = False
        self.window.close()
        app.processEvents()
        self.temp.cleanup()

    def test_pixel_drawing_rgba_undo_selection_and_worker_preview(self):
        editor = EditorDialog(Image.new("RGBA", (8, 8)), self.window)
        editor.show()
        app.processEvents()
        editor.set_ink((255, 0, 0, 80))
        QTest.mouseClick(editor.canvas, Qt.MouseButton.LeftButton, pos=QPoint(18, 18))
        self.assertEqual(editor.document.image.getpixel((1, 1)), (255, 0, 0, 80))
        editor.undo()
        self.assertEqual(editor.document.image.getpixel((1, 1))[3], 0)
        editor.redo()
        self.assertEqual(editor.document.image.getpixel((1, 1))[3], 80)
        editor.tools.setCurrentText("Eyedropper")
        QTest.mouseClick(editor.canvas, Qt.MouseButton.LeftButton, pos=QPoint(18, 18))
        self.assertEqual(editor.canvas.ink, (255, 0, 0, 80))
        editor.canvas.selection = (0, 0, 1, 1)
        editor.tools.setCurrentText("Pencil")
        QTest.mouseClick(editor.canvas, Qt.MouseButton.LeftButton, pos=QPoint(30, 30))
        self.assertEqual(editor.document.image.getpixel((2, 2))[3], 0)
        editor.deselect()
        editor.operations.operation.setCurrentIndex(
            editor.operations.operation.findData("color_swap")
        )
        editor.operations.color.setText("#ff0000")
        editor.operations.replacement.setText("#00ff00")
        editor.preview_operation()
        wait(editor)
        self.assertIsNotNone(editor.preview)
        self.assertEqual(editor.document.image.getpixel((1, 1)), (255, 0, 0, 80))
        editor.before.setChecked(True)
        editor.before.setChecked(False)
        editor.accept_preview()
        self.assertEqual(editor.document.image.getpixel((1, 1)), (0, 255, 0, 80))
        editor.keep_draft()
        self.assertTrue(editor.document.dirty)

    def test_edit_result_routes_to_history_and_portable_project(self):
        w = self.window
        root = w.session.selected

        def edit(dialog):
            dialog.document.replace(
                editing.apply(
                    dialog.document.image,
                    "color_swap",
                    {"color": "#141e28", "replacement": "#ff0000"},
                )
            )
            dialog.finish()
            return 1

        with patch.object(EditorDialog, "exec", edit):
            w.edit_image()
        wait(w)
        self.assertNotEqual(w.session.selected, root)
        self.assertEqual(w.session.nodes[w.session.selected].parent, root)
        project = Path(self.temp.name) / "workspace.pixelforge"
        self.assertTrue(w.write_project(project))
        self.assertFalse(w.project_dirty)
        self.assertTrue(w.open_project_path(project))
        self.assertEqual(len(w.session.nodes), 2)
        self.assertEqual(w.session.nodes[w.session.selected].method, "pixel_edit")
        w.use_input()
        self.assertEqual(w.session.input, w.session.selected)
        w.set_effects(False)
        w.method_checks["pixelpure"].setChecked(True)
        w.generate()
        wait(w)
        self.assertEqual(len(w.round_results), 1)

    def test_batch_requires_preview_and_uses_one_mapping(self):
        image = Image.new("RGBA", (4, 4), "red")
        dialog = BatchEditDialog(image, self.window)
        dialog.controls.operation.setCurrentIndex(
            dialog.controls.operation.findData("reduce_palette")
        )
        dialog.finish()
        self.assertIn("Preview", dialog.info.text())
        dialog.preview()
        wait(dialog)
        dialog.finish()
        self.assertEqual(dialog.operation, "reduce_palette")
        self.assertIsNotNone(dialog.params.get("mapping"))
        w = self.window
        w.queue_edit_batch(
            w.selected_workspaces(), "color_swap", {"color": "#141e28", "replacement": "#00ff00"}
        )
        wait(w)
        node = w.session.nodes[w.session.selected]
        with Image.open(node.path) as output:
            self.assertEqual(output.getpixel((0, 0)), (0, 255, 0, 100))

    def test_pixelpure_canvas_resize_preserves_display_scale(self):
        import xml.etree.ElementTree as ET

        from pixel_forge import artwork

        source = Path(self.temp.name) / "scaled.svg"
        image = Image.new("RGBA", (8, 8), "red")
        root = ET.fromstring(artwork.pixel_perfect(image))
        root.set("width", "32")
        root.set("height", "32")
        source.write_bytes(ET.tostring(root))
        w = self.window
        w.load_image(str(source))
        wait(w)
        original = w.session.selected

        def edit(dialog):
            dialog.document.replace(
                editing.apply(
                    dialog.document.image, "add_outline", {"width": 1, "color": "#000000"}
                )
            )
            dialog.svg.setChecked(True)
            dialog.finish()
            return 1

        with patch.object(EditorDialog, "exec", edit):
            w.edit_image()
        wait(w)
        self.assertEqual(w.session.nodes[w.session.selected].size, (40, 40))
        self.assertNotIn(original, w.workspace.editor_drafts)

    def test_palette_worker_lock_and_cancel_do_not_modify_image(self):
        image = Image.new("RGBA", (8, 8), "red")
        palette = PaletteDialog(image, self.window)
        wait(palette)
        self.assertEqual(palette.model.entries[0]["color"], "#ff0000")
        palette.model.setData(
            palette.model.index(0, 3), Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole
        )
        palette.count.setValue(1)
        palette.suggest()
        wait(palette)
        self.assertEqual(palette.model.mapping, {"#ff0000": "#ff0000"})
        palette.done(0)
        editor = EditorDialog(image, self.window)
        editor.preview_operation()
        editor.discard_preview()
        self.assertIsNone(editor.process)
        self.assertIsNone(editor.preview)
        self.assertEqual(editor.document.image.tobytes(), image.tobytes())
        editor.done(0)

    def test_save_discard_cancel_prompts_and_failed_open_preserve_workspace(self):
        w = self.window
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Cancel):
            self.assertFalse(w.confirm_project_close())
        with (
            patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Save),
            patch.object(w, "save_project", return_value=False),
        ):
            self.assertFalse(w.confirm_project_close())
        before = list(w.session.nodes)
        w.project_dirty = False
        with patch.object(QMessageBox, "warning"):
            self.assertFalse(w.open_project_path(Path(self.temp.name) / "missing.pixelforge"))
        self.assertEqual(list(w.session.nodes), before)

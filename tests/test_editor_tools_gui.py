import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from pixel_forge import projects, recovery, text_layers
from pixel_forge.edit_document import EditDocument
from pixel_forge.editor import EditorDialog
from pixel_forge.gui import Window

app = QApplication.instance() or QApplication([])


class EditorToolGuiTests(unittest.TestCase):
    def setUp(self):
        app.clipboard().clear()
        self.editor = EditorDialog(Image.new("RGBA", (24, 20)))
        self.editor.show()
        self.editor.zoom.setValue(1200)
        app.processEvents()

    def tearDown(self):
        self.editor.done(0)
        self.editor.temp.cleanup()
        self.editor.deleteLater()
        app.processEvents()
        app.clipboard().clear()

    def point(self, x, y):
        return QPoint(
            round((x + 0.5) * self.editor.canvas.zoom), round((y + 0.5) * self.editor.canvas.zoom)
        )

    def drag(self, start, end):
        canvas = self.editor.canvas
        QTest.mousePress(canvas, Qt.MouseButton.LeftButton, pos=self.point(*start))
        QTest.mouseMove(canvas, self.point(*end))
        QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, pos=self.point(*end))

    def test_brush_and_eraser_sizes_clipping_and_one_undo_per_stroke(self):
        ed = self.editor
        ed.set_ink((200, 50, 90, 80))
        ed.brush_size.setValue(3)
        self.drag((2, 2), (8, 2))
        self.assertEqual(ed.document.image.getbbox(), (1, 1, 10, 4))
        self.assertEqual(len(ed.document.undo_stack), 1)
        self.assertEqual(ed.document.image.getpixel((6, 3)), (200, 50, 90, 80))
        ed.tools.setCurrentText("Eraser")
        ed.brush_size.setValue(5)
        self.drag((2, 2), (8, 2))
        self.assertIsNone(ed.document.image.getbbox())
        self.assertEqual(len(ed.document.undo_stack), 2)
        ed.undo()
        self.assertEqual(ed.document.image.getpixel((6, 3)), (200, 50, 90, 80))
        ed.redo()
        self.assertIsNone(ed.document.image.getbbox())

    def test_line_rectangle_live_preview_undo_and_escape(self):
        ed = self.editor
        ed.set_ink((255, 0, 0, 90))
        ed.tools.setCurrentText("Line")
        QTest.mousePress(ed.canvas, Qt.MouseButton.LeftButton, pos=self.point(1, 1))
        QTest.mouseMove(ed.canvas, self.point(7, 7))
        self.assertFalse(ed.document.undo_stack)
        QTest.keyClick(ed.canvas, Qt.Key.Key_Escape)
        self.assertIsNone(ed.document.image.getbbox())
        self.assertFalse(ed.document.undo_stack)
        self.drag((1, 1), (7, 7))
        self.assertEqual(ed.document.image.getpixel((4, 4)), (255, 0, 0, 90))
        self.assertEqual(len(ed.document.undo_stack), 1)
        ed.undo()
        ed.tools.setCurrentText("Rectangle")
        self.drag((8, 8), (2, 2))
        self.assertEqual(ed.document.image.getpixel((2, 2)), (255, 0, 0, 90))
        self.assertEqual(ed.document.image.getpixel((4, 4))[3], 0)
        ed.undo()
        ed.filled_shape.setChecked(True)
        ed.canvas.selection = (3, 3, 6, 6)
        self.drag((1, 1), (8, 8))
        self.assertEqual(ed.document.image.getbbox(), (3, 3, 6, 6))

    def test_move_selection_drag_nudge_cancel_and_undo(self):
        ed = self.editor
        ed.document.image.putpixel((2, 2), (10, 100, 200, 70))
        ed.canvas.refresh()
        ed.tools.setCurrentText("Select")
        self.drag((1, 1), (3, 3))
        self.assertEqual(ed.canvas.selection, (1, 1, 4, 4))
        self.drag((2, 2), (6, 4))
        self.assertEqual(ed.document.image.getpixel((6, 4)), (10, 100, 200, 70))
        self.assertEqual(ed.document.image.getpixel((2, 2))[3], 0)
        self.assertEqual(len(ed.document.undo_stack), 1)
        QTest.keyClick(ed.canvas, Qt.Key.Key_Left)
        self.assertEqual(ed.document.image.getpixel((5, 4)), (10, 100, 200, 70))
        QTest.keyClick(ed.canvas, Qt.Key.Key_Right, Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(ed.document.image.getpixel((15, 4)), (10, 100, 200, 70))
        before, rect = ed.document.image.tobytes(), ed.canvas.selection
        QTest.mousePress(ed.canvas, Qt.MouseButton.LeftButton, pos=self.point(15, 4))
        QTest.mouseMove(ed.canvas, self.point(20, 10))
        QTest.keyClick(ed.canvas, Qt.Key.Key_Escape)
        self.assertEqual(ed.document.image.tobytes(), before)
        self.assertEqual(ed.canvas.selection, rect)
        ed.undo()
        self.assertEqual(ed.document.image.getpixel((5, 4)), (10, 100, 200, 70))

    def test_system_clipboard_copy_cut_paste_and_text_focus(self):
        ed = self.editor
        ed.document.image.putpixel((2, 2), (70, 130, 190, 80))
        ed.canvas.selection = (2, 2, 3, 3)
        ed.canvas.selection_changed.emit()
        ed.canvas.setFocus()
        QTest.keySequence(ed.canvas, QKeySequence(QKeySequence.StandardKey.Copy))
        self.assertFalse(ed.document.undo_stack)
        self.assertTrue(app.clipboard().mimeData().hasImage())
        ed.canvas.selection = (8, 6, 9, 7)
        QTest.keySequence(ed.canvas, QKeySequence(QKeySequence.StandardKey.Paste))
        self.assertEqual(ed.document.image.getpixel((8, 6)), (70, 130, 190, 80))
        self.assertEqual(ed.tools.currentText(), "Move selection")
        QTest.keySequence(ed.canvas, QKeySequence(QKeySequence.StandardKey.Cut))
        self.assertEqual(ed.document.image.getpixel((8, 6))[3], 0)
        ed.undo()
        self.assertEqual(ed.document.image.getpixel((8, 6)), (70, 130, 190, 80))
        ed.text_panel.add()
        ed.text_panel.text.setPlainText("Editable words")
        ed.text_panel.text.setFocus()
        QTest.keySequence(ed.text_panel.text, QKeySequence(QKeySequence.StandardKey.SelectAll))
        QTest.keySequence(ed.text_panel.text, QKeySequence(QKeySequence.StandardKey.Copy))
        self.assertEqual(app.clipboard().text(), "Editable words")
        before = ed.document.image.tobytes()
        app.clipboard().setText("Revised words")
        QTest.keySequence(ed.text_panel.text, QKeySequence(QKeySequence.StandardKey.Paste))
        self.assertEqual(ed.document.text_layers[0]["text"], "Revised words")
        self.assertEqual(ed.document.image.tobytes(), before)

    def test_selection_rotation_and_canvas_text_transforms_roundtrip(self):
        ed = self.editor
        ed.document.image.putpixel((2, 2), (255, 0, 0, 90))
        ed.document.image.putpixel((3, 2), (0, 255, 0, 120))
        ed.canvas.selection = (2, 2, 4, 3)
        ed.transform_artwork("rotate_cw")
        self.assertEqual(ed.canvas.selection, (2, 2, 3, 4))
        self.assertEqual(ed.document.image.getpixel((2, 3)), (0, 255, 0, 120))
        ed.undo()
        ed.text_panel.add()
        self.assertEqual(len(ed.document.text_layers), 1, ed.status.text())
        ed.text_panel.fields["size"].setValue(6)
        ed.text_panel.fields["x"].setValue(2)
        ed.text_panel.fields["y"].setValue(3)
        ed.text_panel.text.setPlainText("PF")
        ed.deselect()
        initial = ed.document.state()
        original_render = ed.document.composite()
        ed.transform_artwork("rotate_cw")
        self.assertEqual(ed.document.image.size, (20, 24))
        self.assertEqual(ed.document.text_layers[0]["basis"], [0, 1, -1, 0])
        self.assertEqual(ed.document.text_layers[0]["x"], 17)
        ed.transform_artwork("rotate_ccw")
        self.assertEqual(ed.document.text_layers, initial["text_layers"])
        for operation in ("flip_horizontal", "flip_vertical"):
            ed.transform_artwork(operation)
            ed.transform_artwork(operation)
        self.assertEqual(ed.document.state()["image"], initial["image"])
        self.assertEqual(ed.document.text_layers, initial["text_layers"])
        self.assertEqual(ed.document.composite().tobytes(), original_render.tobytes())
        restored = EditDocument.restore(ed.document.state())
        restored.undo()
        self.assertEqual(restored.text_layers[0]["basis"], [1, 0, 0, -1])

    def test_paste_limits_clipping_before_view_and_preview_guard(self):
        ed = self.editor
        app.clipboard().setImage(text_layers.qimage(Image.new("RGBA", (4, 4), (50, 100, 150, 80))))
        ed.canvas.selection = (23, 19, 24, 20)
        ed.paste_selection()
        self.assertEqual(ed.canvas.selection, (23, 19, 24, 20))
        self.assertIn("clipped", ed.status.text())
        before = ed.document.image.tobytes()
        ed.before.setChecked(True)
        ed.delete_selection()
        ed.transform_artwork("flip_horizontal")
        ed.paste_selection()
        self.assertEqual(ed.document.image.tobytes(), before)
        ed.before.setChecked(False)
        ed.preview = ed.document.image.copy()
        ed.transform_artwork("rotate_cw")
        self.assertEqual(ed.document.image.size, (24, 20))
        ed.preview = None
        ed.max_mp = 1
        app.clipboard().setImage(text_layers.qimage(Image.new("RGBA", (1100, 1100))))
        ed.paste_selection()
        self.assertEqual(ed.document.image.tobytes(), before)
        self.assertIn("limit", ed.status.text())


class EditorToolRecoveryTests(unittest.TestCase):
    def test_uncommitted_shapes_and_moves_are_excluded_from_autosave(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(
                recovery, "recovery_directory", return_value=Path(folder) / "recovery"
            ):
                w = Window()
                ed = None
                try:
                    w.open_project_path("examples/editing-demo.pixelforge")
                    node = w.session.nodes[w.session.selected]
                    from pixel_forge import editing

                    ed = EditorDialog(editing.load(node.path, size=node.size), w)
                    ed.show()
                    app.processEvents()
                    w.active_editor = (w.workspace, node.id, ed)
                    ed.document.image.putpixel((1, 1), (40, 80, 160, 90))
                    initial = ed.document.image.tobytes()
                    for tool in ("Line", "Move selection"):
                        ed.tools.setCurrentText(tool)
                        ed.set_ink((255, 0, 0, 255))
                        if tool == "Move selection":
                            ed.canvas.selection = (0, 0, 4, 4)
                        QTest.mousePress(ed.canvas, Qt.MouseButton.LeftButton, pos=QPoint(1, 1))
                        QTest.mouseMove(ed.canvas, QPoint(40, 40))
                        self.assertNotEqual(ed.document.image.tobytes(), initial)
                        w.mark_project_dirty()
                        w.autosave_project()
                        docs, _, _ = projects.load_project(w.recovery_store.path)
                        try:
                            draft = EditDocument.restore(docs[0].editor_drafts[node.id])
                            self.assertEqual(draft.image.tobytes(), initial)
                            self.assertFalse(draft.undo_stack)
                        finally:
                            for workspace in docs:
                                workspace.temp.cleanup()
                        QTest.keyClick(ed.canvas, Qt.Key.Key_Escape)
                finally:
                    w.active_editor = None
                    if ed is not None:
                        ed.done(0)
                        ed.temp.cleanup()
                    w.project_dirty = False
                    w.close()


if __name__ == "__main__":
    unittest.main()

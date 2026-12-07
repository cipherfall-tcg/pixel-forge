import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from PySide6.QtPdf import QPdfDocument
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog, QMessageBox

from pixel_forge import projects, recovery
from pixel_forge.edit_document import EditDocument
from pixel_forge.editor import EditorDialog
from pixel_forge.gui import Window
from pixel_forge.print_ui import PrintExportDialog

app = QApplication.instance() or QApplication([])


def wait(window):
    end = time.monotonic() + 30
    while window.process or window.queue:
        app.processEvents()
        QTest.qWait(10)
        if time.monotonic() > end:
            raise AssertionError(window.status.text())
    app.processEvents()


class PrintTextGuiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        self.patcher = patch.object(
            recovery, "recovery_directory", return_value=self.folder / "recovery"
        )
        self.patcher.start()
        self.w = Window()
        self.w.show()
        self.source = self.folder / "art.png"
        self.base = Image.new("RGBA", (240, 320), (20, 50, 80, 255))
        self.base.save(self.source)
        self.w.load_image(str(self.source))
        wait(self.w)

    def tearDown(self):
        self.w.project_dirty = False
        self.w.close()
        app.processEvents()
        self.patcher.stop()
        self.temp.cleanup()

    def add_text(self):
        def edit(dialog):
            dialog.text_panel.add()
            dialog.text_panel.text.setPlainText("Clean lettering")
            dialog.text_panel.fields["size"].setValue(26)
            dialog.text_panel.fields["x"].setValue(20)
            dialog.text_panel.fields["y"].setValue(40)
            dialog.finish()
            return 1

        with patch.object(EditorDialog, "exec", edit):
            self.w.edit_image()
        wait(self.w)
        return self.w.session.selected

    def test_applied_layers_remain_editable_and_kept_drafts_do_not_change_exports(self):
        w = self.w
        applied = self.add_text()
        state = w.workspace.layer_documents[applied]
        self.assertEqual(EditDocument.restore(state).image.tobytes(), self.base.tobytes())
        applied_bytes = w.session.nodes[applied].path.read_bytes()

        def keep(dialog):
            self.assertEqual(dialog.document.text_layers[0]["text"], "Clean lettering")
            dialog.text_panel.text.setPlainText("Revised draft")
            dialog.keep_draft()
            return 1

        with patch.object(EditorDialog, "exec", keep):
            w.edit_image()
        self.assertEqual(w.session.nodes[applied].path.read_bytes(), applied_bytes)
        self.assertEqual(
            w.workspace.layer_documents[applied]["text_layers"][0]["text"], "Clean lettering"
        )
        self.assertEqual(
            w.workspace.editor_drafts[applied]["text_layers"][0]["text"], "Revised draft"
        )
        project = self.folder / "layers.pixelforge"
        self.assertTrue(w.write_project(project))
        self.assertTrue(w.open_project_path(project))
        self.assertEqual(
            w.workspace.layer_documents[applied]["text_layers"][0]["text"], "Clean lettering"
        )

        def apply(dialog):
            self.assertEqual(dialog.document.text_layers[0]["text"], "Revised draft")
            dialog.finish()
            return 1

        with patch.object(EditorDialog, "exec", apply):
            w.edit_image()
        wait(w)
        revised = w.session.selected
        state = w.workspace.layer_documents[revised]
        expected = EditDocument.restore(state).composite()
        with Image.open(w.session.nodes[revised].path) as image:
            self.assertEqual(image.convert("RGBA").tobytes(), expected.tobytes())
        self.assertEqual(EditDocument.restore(state).image.tobytes(), self.base.tobytes())

    def test_high_resolution_png_worker_rerenders_the_text(self):
        w = self.w
        applied = self.add_text()
        target = self.folder / "large.png"
        with (
            patch.object(QInputDialog, "getInt", return_value=(960, True)),
            patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "PNG")),
        ):
            w.export_png()
        wait(w)
        expected = EditDocument.restore(w.workspace.layer_documents[applied]).composite(
            (960, 1280), smooth=True
        )
        with Image.open(target) as image:
            self.assertEqual(image.convert("RGBA").tobytes(), expected.tobytes())

    def test_print_batch_worker_persists_settings_and_protects_all_source_workspaces(self):
        w = self.w
        self.add_text()
        first = w.workspace
        first.chosen = w.session.selected
        second = self.folder / "other.png"
        self.base.save(second)
        w.load_image(str(second))
        wait(w)
        other = w.workspace
        other.chosen = other.session.selected
        target = self.folder / "proof.pdf"

        def configure(dialog):
            dialog.scope.setCurrentIndex(dialog.scope.findData("checked"))
            dialog.format.setCurrentIndex(dialog.format.findData("pdf"))
            dialog.settings.dpi.setValue(150)
            dialog.settings.fields["width_mm"].setValue(60)
            return 1

        with (
            patch.object(PrintExportDialog, "exec", configure),
            patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "PDF")),
        ):
            w.print_export()
        self.assertTrue(w.workspace_busy(first.id))
        self.assertTrue(w.workspace_busy(other.id))
        wait(w)
        self.assertIn("Print PDF exported", w.status.text())
        doc = QPdfDocument()
        self.assertEqual(doc.load(str(target)), QPdfDocument.Error.None_)
        self.assertEqual(doc.pageCount(), 1)
        # PDF text extraction may insert line breaks between words on different fonts.
        self.assertIn("Clean lettering", " ".join(doc.getAllText(0).text().split()))
        doc.close()
        project = self.folder / "print-settings.pixelforge"
        self.assertTrue(w.write_project(project))
        self.assertTrue(w.open_project_path(project))
        self.assertEqual(w.print_settings["width_mm"], 60)
        self.assertEqual(w.print_settings["dpi"], 150)

    def test_live_text_draft_autosaves_and_print_guides_are_preview_only(self):
        w = self.w

        def edit(dialog):
            dialog.text_panel.add()
            dialog.text_panel.text.setPlainText("Recover this text")
            dialog.guides.setChecked(True)
            self.assertIsNotNone(dialog.canvas.print_guides)
            w.autosave_project()
            docs, _, settings = projects.load_project(w.recovery_store.path)
            try:
                draft = docs[0].editor_drafts[w.session.selected]
                self.assertEqual(draft["text_layers"][0]["text"], "Recover this text")
                restored = EditDocument.restore(draft)
                restored.undo()
                self.assertEqual(restored.text_layers[0]["text"], "Your text")
                self.assertIn("print_settings", settings)
            finally:
                for workspace in docs:
                    workspace.temp.cleanup()
            dialog.keep_draft()
            return 1

        with patch.object(EditorDialog, "exec", edit):
            w.edit_image()
        self.assertFalse(w.workspace.layer_documents)
        self.assertEqual(
            w.session.nodes[w.session.selected].path.read_bytes(), self.source.read_bytes()
        )

    def test_print_cancel_missing_batch_choices_and_original_overwrite(self):
        w = self.w
        with patch.object(PrintExportDialog, "exec", return_value=0):
            w.print_export()
        self.assertFalse(w.queue)

        def checked(dialog):
            dialog.scope.setCurrentIndex(dialog.scope.findData("checked"))
            return 1

        with (
            patch.object(PrintExportDialog, "exec", checked),
            patch.object(QMessageBox, "information") as info,
        ):
            w.print_export()
            info.assert_called_once()
        self.assertFalse(w.queue)
        before = self.source.read_bytes()
        with (
            patch.object(PrintExportDialog, "exec", return_value=1),
            patch.object(QFileDialog, "getSaveFileName", return_value=(str(self.source), "PNG")),
            patch.object(QMessageBox, "warning") as warning,
        ):
            w.print_export()
            warning.assert_called_once()
        self.assertFalse(w.queue)
        self.assertEqual(self.source.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from pixel_forge import projects, recovery
from pixel_forge.edit_document import EditDocument
from pixel_forge.editor import EditorDialog
from pixel_forge.gui import Window
from pixel_forge.model import Comparison, Node

app = QApplication.instance() or QApplication([])


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        self.patcher = patch.object(
            recovery, "recovery_directory", return_value=self.folder / "recovery"
        )
        self.patcher.start()
        self.windows = []
        self.w = self.window()
        self.source = self.folder / "sprite.png"
        Image.new("RGBA", (4, 4), "red").save(self.source)
        # Use the normal project loader so tests need no worker or desktop interaction.
        workspace = self.w.workspace
        workspace.source = self.source
        node = Node(self.source, "Original", (4, 4))
        workspace.session.add(node)
        fixture = self.folder / "fixture.pixelforge"
        projects.save_project(fixture, [workspace], workspace.id, {})
        self.assertTrue(self.w.open_project_path(fixture))

    def window(self):
        window = Window()
        self.windows.append(window)
        return window

    def tearDown(self):
        for window in self.windows:
            window.project_dirty = False
            window.close()
        app.processEvents()
        self.patcher.stop()
        self.temp.cleanup()

    def load_snapshot(self, path):
        documents, active, settings = projects.load_project(path)
        self.addCleanup(lambda: [w.temp.cleanup() for w in documents])
        return documents, active, settings

    def snapshot(self):
        self.w.mark_project_dirty()
        self.w.autosave_project()
        return self.w.recovery_store.path

    def abandon(self):
        path = self.snapshot()
        self.w.recovery_store.close()
        self.w.recovery_store = None
        return path

    def test_timer_saves_unsaved_workspace_and_keeps_manual_file_unchanged(self):
        w = self.w
        w.project_path = None
        original_bytes = self.source.read_bytes()
        w.factor.setValue(3)
        w.autosave_timer.start(1)
        QTest.qWait(30)
        self.assertIsNotNone(w.recovery_store)
        docs, active, settings = self.load_snapshot(w.recovery_store.path)
        self.assertEqual(active, docs[0].id)
        self.assertEqual(settings["factor"], 3)
        self.assertIsNone(settings["recovery_project_path"])
        self.assertTrue(w.project_dirty)
        self.assertEqual(self.source.read_bytes(), original_bytes)
        w.autosave_timer.start(1)
        with patch.object(w, "snapshot_project") as write:
            QTest.qWait(30)
            write.assert_not_called()

    def test_open_editor_draft_recovery_preserves_rgba_and_undo_redo(self):
        w = self.w
        node_id = w.session.selected
        with Image.open(self.source) as image:
            editor = EditorDialog(image, w)
        editor.document.replace(Image.new("RGBA", (4, 4), (0, 255, 0, 80)))
        editor.document.undo()
        w.active_editor = (w.workspace, node_id, editor)
        path = self.abandon()
        self.assertNotIn(node_id, w.workspace.editor_drafts)
        w.active_editor = None
        restored = self.window()
        with patch.object(QMessageBox, "exec", return_value=QMessageBox.StandardButton.Yes):
            self.assertTrue(restored.recover_project())
        draft = EditDocument.restore(restored.workspace.editor_drafts[node_id])
        self.assertEqual(draft.image.getpixel((0, 0)), (255, 0, 0, 255))
        draft.redo()
        self.assertEqual(draft.image.getpixel((0, 0)), (0, 255, 0, 80))
        self.assertTrue(restored.project_dirty)
        self.assertEqual(restored.project_path, w.project_path)
        self.assertEqual(restored.recovery_store.path, path)
        editor.done(0)
        editor.temp.cleanup()

    def test_cancel_editor_replaces_autosaved_session_with_kept_draft(self):
        w = self.w
        node_id = w.session.selected
        kept = EditDocument(Image.new("RGBA", (4, 4), "blue")).state()
        w.workspace.editor_drafts[node_id] = kept

        def edit(dialog):
            dialog.document.replace(Image.new("RGBA", (4, 4), "green"))
            dialog.changed()
            w.autosave_project()
            docs, _, _ = self.load_snapshot(w.recovery_store.path)
            self.assertNotEqual(docs[0].editor_drafts[node_id]["image"], kept["image"])
            return 0

        with patch.object(EditorDialog, "exec", edit):
            w.edit_image()
        docs, _, _ = self.load_snapshot(w.recovery_store.path)
        self.assertEqual(docs[0].editor_drafts[node_id]["image"], kept["image"])

    def test_partial_stroke_waits_for_commit_and_does_not_reset_timer(self):
        w = self.w
        node_id = w.session.selected
        with Image.open(self.source) as image:
            editor = EditorDialog(image, w)
        w.active_editor = (w.workspace, node_id, editor)
        editor.draft_changed.connect(w.mark_project_dirty)
        editor.set_ink((0, 255, 0, 80))
        w.mark_project_dirty()
        with patch.object(w.autosave_timer, "start") as start:
            w.mark_project_dirty()
            start.assert_not_called()
        QTest.mousePress(editor.canvas, Qt.MouseButton.LeftButton, pos=QPoint(1, 1))
        w.autosave_project()
        docs, _, _ = self.load_snapshot(w.recovery_store.path)
        draft = EditDocument.restore(docs[0].editor_drafts[node_id])
        self.assertEqual(draft.image.getpixel((0, 0)), (255, 0, 0, 255))
        QTest.mouseRelease(editor.canvas, Qt.MouseButton.LeftButton, pos=QPoint(1, 1))
        self.assertTrue(w.autosave_pending)
        w.autosave_project()
        docs, _, _ = self.load_snapshot(w.recovery_store.path)
        draft = EditDocument.restore(docs[0].editor_drafts[node_id])
        self.assertEqual(draft.image.getpixel((0, 0)), (0, 255, 0, 80))
        draft.undo()
        self.assertEqual(draft.image.getpixel((0, 0)), (255, 0, 0, 255))
        w.active_editor = None
        editor.done(0)
        editor.temp.cleanup()

    def test_busy_snapshot_keeps_completed_results_and_never_restarts_jobs(self):
        w = self.w
        node_id = w.session.selected
        w.comparison = Comparison(node_id, ["pending-job"])
        w.workspace.review = w.comparison
        w.session.rounds[node_id] = ["pending-job"]
        w.queue.append(({}, {"workspace": w.workspace.id}))
        path = self.snapshot()
        docs, _, _ = self.load_snapshot(path)
        self.assertIsNone(docs[0].comparison.challenger)
        self.assertEqual(docs[0].session.rounds[node_id], [])
        self.assertTrue(docs[0].review_paused)
        self.assertEqual(len(docs[0].session.nodes), 1)

    def test_manual_save_clears_recovery_and_autosave_never_overwrites_project(self):
        w = self.w
        saved = w.project_path.read_bytes()
        w.factor.setValue(2)
        path = self.snapshot()
        self.assertEqual(w.project_path.read_bytes(), saved)
        self.assertTrue(w.write_project(w.project_path))
        self.assertFalse(path.exists())
        self.assertFalse(w.autosave_pending)
        self.assertFalse(w.autosave_timer.isActive())
        self.assertFalse(w.project_dirty)

    def test_failed_snapshot_preserves_last_archive_and_retries(self):
        path = self.snapshot()
        previous = path.read_bytes()
        self.w.factor.setValue(2)
        with patch.object(projects.zipfile.ZipFile, "writestr", side_effect=OSError("disk full")):
            self.w.autosave_project()
        self.assertEqual(path.read_bytes(), previous)
        self.assertTrue(self.w.autosave_pending)
        self.assertTrue(self.w.autosave_timer.isActive())
        self.assertIn("Autosave failed", self.w.status.text())
        self.w.autosave_project()
        _, _, settings = self.load_snapshot(path)
        self.assertEqual(settings["factor"], 2)

    def test_live_instances_are_skipped_and_later_keeps_abandoned_copy(self):
        path = self.snapshot()
        other = self.window()
        with patch.object(QMessageBox, "exec") as prompt:
            self.assertFalse(other.recover_project())
            prompt.assert_not_called()
        self.w.recovery_store.close()
        self.w.recovery_store = None
        with patch.object(QMessageBox, "exec", return_value=QMessageBox.StandardButton.Cancel):
            self.assertFalse(other.recover_project())
        self.assertTrue(path.exists())
        with patch.object(QMessageBox, "exec", return_value=QMessageBox.StandardButton.No):
            self.assertFalse(other.recover_project())
        self.assertFalse(path.exists())

    def test_corrupt_recovery_and_failed_open_preserve_current_work(self):
        path = self.abandon()
        path.write_bytes(b"interrupted or corrupt")
        before = list(self.w.session.nodes)
        with (
            patch.object(QMessageBox, "exec", return_value=QMessageBox.StandardButton.Yes),
            patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Discard),
            patch.object(QMessageBox, "warning") as warning,
        ):
            self.assertFalse(self.w.recover_project())
            warning.assert_called_once()
        self.assertEqual(list(self.w.session.nodes), before)
        self.assertTrue(path.exists())

    def test_clean_shutdown_new_and_empty_workspace_remove_recovery(self):
        path = self.snapshot()
        self.w.project_dirty = False
        self.w.close()
        self.assertFalse(path.exists())
        self.w = self.window()
        self.assertTrue(self.w.open_project_path(self.folder / "fixture.pixelforge"))
        path = self.snapshot()
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Discard):
            self.w.new_project()
        self.assertFalse(path.exists())
        self.assertFalse(self.w.workspaces)
        self.w.mark_project_dirty()
        self.w.autosave_project()
        self.assertIsNone(self.w.recovery_store)

    def test_recovery_after_process_exits_without_unlocking(self):
        # Exercise the real writer and leave its Qt lock behind in an abrupt exit.
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                """
import os
import sys
from pathlib import Path
from PySide6.QtWidgets import QApplication
from pixel_forge import recovery
from pixel_forge.gui import Window
app = QApplication([])
recovery.recovery_directory = lambda: Path(sys.argv[2])
w = Window()
assert w.open_project_path(sys.argv[1])
w.factor.setValue(3)
w.autosave_project()
assert w.recovery_store is not None, w.status.text()
print(w.recovery_store.path, flush=True)
os._exit(0)
""",
                str(self.w.project_path),
                str(recovery.recovery_directory()),
            ],
            check=True,
            timeout=20,
            capture_output=True,
            text=True,
        )
        path = Path(result.stdout.strip())
        self.assertTrue(Path(str(path) + ".lock").exists())
        other = self.window()
        with patch.object(QMessageBox, "exec", return_value=QMessageBox.StandardButton.Yes):
            self.assertTrue(other.recover_project())
        self.assertEqual(len(other.session.nodes), 1)
        self.assertEqual(other.factor.value(), 3)
        self.assertFalse(other.process)
        self.assertFalse(other.queue)
        target = self.folder / "recovered.pixelforge"
        self.assertTrue(other.write_project(target))
        self.assertFalse(path.exists())
        self.assertTrue(target.exists())


if __name__ == "__main__":
    unittest.main()

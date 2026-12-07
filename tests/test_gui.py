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
        self.window.project_dirty = False
        self.window.close()
        app.processEvents()
        self.folder.cleanup()

    def test_standard_menus_share_export_actions_and_keep_commands_in_context(self):
        w = self.window
        self.assertEqual(
            [a.text() for a in w.menuBar().actions()],
            ["File", "Edit", "View", "Process", "Compare", "Help"],
        )
        self.assertIn(w.updates.menu_action, w.help_menu.actions())
        exports = w.save_button.menu().actions()
        self.assertIn(w.command_actions["export"], exports)
        self.assertIn(w.command_actions["png"], exports)
        self.assertNotIn(w.command_actions["recipe"], exports)
        self.assertNotIn(w.command_actions["retry"], exports)
        self.assertIn(w.command_actions["retry"], w.menus["Process"].actions())
        self.assertIn(w.command_actions["recipe"], w.menus["Edit"].actions())
        self.assertEqual(w.command_actions["export"].shortcut().toString(), "Ctrl+E")
        self.assertTrue(w.command_actions["export"].isEnabled())
        w.command_actions["shortlist"].trigger()
        self.assertIn(w.session.selected, w.session.shortlist)
        self.assertEqual(w.favorite_button.text(), "Remove from shortlist")
        self.assertEqual(w.command_actions["shortlist"].text(), "Remove from shortlist")
        self.assertTrue(w.command_actions["shortlist_export"].isEnabled())
        target = Path(self.folder.name) / "menu-export.png"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "PNG")):
            w.command_actions["export"].trigger()
        self.assertTrue(target.is_file())

    def test_menu_commands_disable_when_no_image_is_open(self):
        w = self.window
        w.clear_files()
        for key in (
            "export",
            "png",
            "generate",
            "batch",
            "recipe",
            "shortlist",
            "use_input",
            "close",
            "close_all",
            "batch_export",
            "prefer_a",
            "prefer_b",
        ):
            self.assertFalse(w.command_actions[key].isEnabled(), key)
        self.assertTrue(w.command_actions["open"].isEnabled())
        self.assertTrue(w.command_actions["quit"].isEnabled())
        self.assertFalse(w.use_input_button.isEnabled())
        self.assertFalse(w.favorite_button.isEnabled())

    def test_megapixel_slider_clamps_input_and_progress_animates(self):
        w = self.window
        self.assertEqual(w.limit.value(), 16)
        w.limit.setValue(999)
        self.assertEqual(w.limit.value(), 128)
        self.assertEqual(w.limit_value.text(), "128 MP")
        w.limit.setValue(-10)
        self.assertEqual(w.limit.value(), 1)
        self.assertEqual(w.limit_value.text(), "1 MP")
        self.assertTrue(w.progress.isTextVisible())
        w.progress.setRange(0, 4)
        w.progress.setValue(1)
        w.progress.set_active(True)
        self.assertIn("25%", w.progress.text())
        before = w.progress.phase
        QTest.qWait(100)
        self.assertNotEqual(w.progress.phase, before)
        w.cancel()
        self.assertFalse(w.progress.timer.isActive())
        self.assertIn("25%", w.progress.text())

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

    def add_second(self, name="second.jpg"):
        source = Path(self.folder.name) / name
        Image.new("RGB", (9, 7), (180, 80, 40)).save(source)
        self.window.load_image(str(source))
        wait_for_idle(self.window)
        return self.window.workspace

    def test_multi_picker_and_drop_preserve_documents_and_invalid_files(self):
        from PySide6.QtCore import QMimeData, QPointF, QUrl
        from PySide6.QtGui import QDropEvent
        from PySide6.QtWidgets import QMessageBox

        w = self.window
        original = w.workspace
        second = Path(self.folder.name) / "second.jpg"
        Image.new("RGB", (9, 7)).save(second)
        with patch.object(QFileDialog, "getOpenFileNames", return_value=([str(second)], "")):
            w.open_dialog()
        wait_for_idle(w)
        self.assertEqual(len(w.workspaces), 2)
        self.assertEqual(len(original.session.nodes), 1)
        svg = Path(self.folder.name) / "third.svg"
        svg.write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" width="8" height="6">'
            '<rect width="8" height="6" fill="red"/></svg>'
        )
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(self.source)), QUrl.fromLocalFile(str(svg))])
        event = QDropEvent(
            QPointF(10, 10),
            Qt.DropAction.CopyAction,
            mime,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        w.dropEvent(event)
        wait_for_idle(w)
        self.assertEqual(len(w.workspaces), 4)
        self.assertTrue(all(len(ws.session.nodes) == 1 for ws in w.workspaces.values()))
        broken = Path(self.folder.name) / "broken.png"
        broken.write_text("not an image")
        with patch.object(QMessageBox, "information") as info:
            w.load_images([str(broken), str(second), str(second.with_suffix(".txt"))])
        wait_for_idle(w)
        self.assertTrue(info.called)
        failed = next(ws for ws in w.workspaces.values() if ws.source.name == "broken.png")
        self.assertIn("Failed", failed.status)
        self.assertFalse(failed.session.nodes)
        self.assertEqual(len(w.workspaces), 6)
        self.assertEqual(len(list(w.workspaces.values())[-1].session.nodes), 1)

    def test_batch_uses_independent_current_inputs_and_captured_settings(self):
        w = self.window
        first = w.workspace
        w.set_effects(False)
        w.method_checks["hq2x"].setChecked(True)
        w.generate()
        wait_for_idle(w)
        w.select_node(w.round_results[0])
        w.use_input()
        parent = first.session.input
        second = self.add_second()
        w.set_effects(False)
        w.method_checks["nearest_neighbor"].setChecked(True)
        w.factor.setValue(3)
        w.generate_batch()
        w.factor.setValue(8)  # Queued parameters must already be captured.
        w.activate_workspace(first.id)
        app.processEvents()
        w.activate_workspace(second.id)
        wait_for_idle(w)
        for workspace, expected in [(first, (72, 60)), (second, (27, 21))]:
            self.assertEqual(len(workspace.round_results), 1)
            node = workspace.session.nodes[workspace.round_results[0]]
            self.assertEqual(node.size, expected)
            self.assertEqual(node.parent, workspace.session.input)
            self.assertEqual(node.params["scale"], 3)
        self.assertEqual(first.session.input, parent)
        self.assertEqual(w.workspace.id, second.id)
        self.assertEqual(w.progress.value(), w.progress.maximum())

    def test_switch_restores_comparison_shortlist_filter_and_view(self):
        w = self.window
        first = w.workspace
        w.set_effects(False)
        for method in ("pixelpure", "hq2x", "smooth"):
            w.method_checks[method].setChecked(True)
        w.generate()
        wait_for_idle(w)
        w.start_comparison()
        w.choose("b")
        w.choose("tie")
        w.swap()
        w.choose_output()
        champion = w.comparison.champion
        remaining = w.comparison.queue.copy()
        shortlist = w.session.shortlist.copy()
        w.shortlist_only.setChecked(True)
        w.views[1].native()
        transform = w.views[1].transform()
        second = self.add_second()
        self.assertFalse(w.shortlist_only.isChecked())
        self.assertIsNone(w.comparison)
        w.activate_workspace(first.id)
        self.assertEqual(w.comparison.champion, champion)
        self.assertEqual(w.comparison.queue, remaining)
        self.assertTrue(w.swapped)
        self.assertEqual(w.session.shortlist, shortlist)
        self.assertTrue(w.shortlist_only.isChecked())
        self.assertEqual(w.views[1].transform(), transform)
        self.assertEqual(w.workspace.chosen, champion)
        w.undo()
        self.assertNotEqual(w.session.shortlist, shortlist)
        w.activate_workspace(second.id)
        self.assertFalse(w.session.shortlist)

    def test_add_while_running_cancel_and_removal_guard(self):
        from PySide6.QtWidgets import QMessageBox

        w = self.window
        first = w.workspace
        w.set_effects(False)
        w.method_checks["hq2x"].setChecked(True)
        w.generate()
        app.processEvents()
        w.remove_file()
        self.assertIn(first.id, w.workspaces)
        self.assertFalse(w.remove_button.isEnabled())
        second_path = Path(self.folder.name) / "added.jpg"
        Image.new("RGB", (8, 6)).save(second_path)
        w.load_image(str(second_path))
        wait_for_idle(w)
        second = w.workspace
        self.assertEqual(len(first.round_results), 1)
        self.assertEqual(len(second.session.nodes), 1)
        w.generate_batch()
        w.cancel()
        wait_for_idle(w)
        self.assertFalse(w.queue)
        self.assertEqual(len(first.round_results), 1)  # Cached result retained.
        self.assertEqual(first.session.rounds[first.round_input], first.round_results)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
            w.remove_workspaces([first.id])
        self.assertIn(first.id, w.workspaces)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            w.clear_files()
        self.assertFalse(w.workspaces)
        self.assertFalse(w.session.nodes)
        self.assertFalse(w.generate_button.isEnabled())
        w.load_image(str(self.source))
        wait_for_idle(w)
        self.assertEqual(len(w.workspaces), 1)

    def test_failure_and_retry_are_owned_by_file(self):
        w = self.window
        first = w.workspace
        second = self.add_second()
        node = first.session.nodes[first.session.input]
        request = dict(
            kind="convert",
            method="bad-method",
            source=str(node.path),
            target=str(Path(first.temp.name) / "retry.svg"),
            params={},
            preview=str(Path(first.temp.name) / "retry.png"),
        )
        context = dict(
            kind="convert",
            workspace=first.id,
            label="Retry",
            method="pixelpure",
            parent=node.id,
            params={},
            cache="owned-retry",
        )
        w.enqueue(request, context)
        w.set_effects(False)
        wait_for_idle(w)
        self.assertEqual(len(first.failed), 1)
        self.assertFalse(second.failed)
        w.activate_workspace(first.id)
        request["method"] = "pixelpure"
        w.retry()
        w.activate_workspace(second.id)
        wait_for_idle(w)
        self.assertFalse(first.failed)
        self.assertIn("owned-retry", first.session.cache)
        self.assertNotIn("owned-retry", second.session.cache)

    def test_bulk_exports_require_explicit_choices_and_never_overwrite(self):
        w = self.window
        first = w.workspace
        w.choose_output()
        first.session.shortlist.add(first.chosen)
        second = self.add_second("test.jpg")
        folder = Path(self.folder.name) / "exports"
        folder.mkdir()
        report = w.export_workspaces([first, second], folder, "chosen")
        self.assertIn("Saved 1", report)
        self.assertIn("test.jpg: no chosen", report)
        w.choose_output()
        second.session.shortlist.add(second.chosen)
        for mode in ("chosen", "shortlist"):
            self.assertIn("Saved 2", w.export_workspaces([first, second], folder, mode))
        outputs = [p for p in folder.rglob("*") if p.is_file()]
        self.assertEqual(len(outputs), 5)
        self.assertEqual(len(list(folder.iterdir())), 5)
        self.assertEqual((folder / "test" / "test.png").read_bytes(), self.source.read_bytes())
        w.file_items[first.id].setCheckState(Qt.CheckState.Unchecked)
        self.assertEqual(w.selected_workspaces(), [second])
        self.assertIn("(1)", w.batch_button.text())
        w.select_node(w.session.input)
        self.assertEqual(w.workspace.chosen, second.chosen)

    def test_import_thumbnail_named_source_is_preserved(self):
        source = Path(self.folder.name) / "thumbnail.png"
        Image.new("RGBA", (13, 11), (10, 20, 30, 140)).save(source)
        self.window.load_image(str(source))
        wait_for_idle(self.window)
        node = self.window.session.nodes[self.window.session.input]
        self.assertNotEqual(node.path, node.preview)
        self.assertEqual(node.path.read_bytes(), source.read_bytes())
        with Image.open(node.path) as image:
            self.assertEqual(image.size, (13, 11))

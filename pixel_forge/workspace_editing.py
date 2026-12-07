"""Project and editor commands integrated with the existing comparison window."""

import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence
from PySide6.QtWidgets import QFileDialog, QInputDialog, QListWidgetItem, QMessageBox

from . import artwork, editing, projects
from .editor import BatchEditDialog, EditorDialog
from .model import Workspace


class EditingProjectMixin:
    def project_init(self):
        self.project_path = None
        self.project_dirty = False
        self.restoring_project = False
        self.skip_close_prompt = False

    def mark_project_dirty(self, *args):
        if not self.restoring_project:
            self.project_dirty = True
            self.setWindowModified(True)

    def install_edit_commands(self):
        file_menu = self.menus["File"]
        before = file_menu.actions()[0]
        for key, text, callback, shortcut in [
            ("new_project", "New project", self.new_project, QKeySequence.StandardKey.New),
            ("open_project", "Open project…", self.open_project, "Ctrl+Shift+O"),
            ("save_project", "Save project", self.save_project, QKeySequence.StandardKey.Save),
            (
                "save_project_as",
                "Save project as…",
                self.save_project_as,
                QKeySequence.StandardKey.SaveAs,
            ),
        ]:
            action = QAction(text, self)
            action.triggered.connect(callback)
            action.setShortcut(shortcut)
            file_menu.insertAction(before, action)
            self.command_actions[key] = action
        file_menu.insertSeparator(before)
        action = QAction("Edit selected image…", self)
        action.setShortcut("Ctrl+I")
        action.triggered.connect(self.edit_image)
        self.menus["Edit"].insertAction(self.menus["Edit"].actions()[0], action)
        self.command_actions["edit_image"] = action
        self.edit_button = action
        batch = QAction("Edit checked images…", self)
        batch.triggered.connect(self.edit_batch)
        self.menus["Process"].addSeparator()
        self.menus["Process"].addAction(batch)
        self.command_actions["edit_batch"] = batch
        example = self.help_menu.addAction("Open example project")
        from .runtime import root

        example.triggered.connect(
            lambda: self.open_project_path(root() / "examples/editing-demo.pixelforge")
        )
        guides = self.help_menu.addMenu("User guides")
        for name in ("gui", "batch", "cli"):
            action = guides.addAction(name.upper() + " guide")
            action.triggered.connect(lambda checked=False, n=name: self.open_guide(n))
        self.status.setText(
            "Save a project to preserve images, edits and comparisons; export images for printing."
        )
        for widget in (self.factor, self.limit, self.preset, self.optimize):
            signal = (
                getattr(widget, "valueChanged", None)
                or getattr(widget, "currentIndexChanged", None)
                or widget.toggled
            )
            signal.connect(self.mark_project_dirty)
        for checkbox in self.method_checks.values():
            checkbox.toggled.connect(self.mark_project_dirty)

    def open_guide(self, name):
        from .runtime import root

        path = root() / "docs" / (name + ".md")
        if path.is_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        else:
            QDesktopServices.openUrl(
                QUrl("https://github.com/cipherfall-tcg/pixel-forge/blob/main/docs/" + name + ".md")
            )

    def confirm_project_close(self):
        if not self.project_dirty:
            return True
        choice = QMessageBox.question(
            self,
            "Save project changes?",
            "Save the workspace, editing drafts and comparisons before continuing?",
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )
        if choice == QMessageBox.StandardButton.Cancel:
            return False
        if choice == QMessageBox.StandardButton.Save:
            return self.save_project()
        return True

    def project_settings(self):
        return dict(
            factor=self.factor.value(),
            limit=self.limit.value(),
            preset=self.preset.currentText(),
            optimize=self.optimize.isChecked(),
            methods=[k for k, c in self.method_checks.items() if c.isChecked()],
            background=self.background.currentText(),
            blind=self.blind.isChecked(),
        )

    def save_project_as(self):
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Save project",
            str(self.project_path or "artwork.pixelforge"),
            "Pixel Forge projects (*.pixelforge)",
        )
        if not path:
            return False
        if not path.lower().endswith(".pixelforge"):
            path += ".pixelforge"
        return self.write_project(path)

    def save_project(self):
        return (
            self.write_project(self.project_path) if self.project_path else self.save_project_as()
        )

    def write_project(self, path):
        if self.process or self.queue:
            QMessageBox.information(
                self,
                "Processing in progress",
                "Finish or cancel pending processing before saving the project.",
            )
            return False
        try:
            self.workspace.shortlist_only = self.shortlist_only.isChecked()
            for key, workspace in self.workspaces.items():
                workspace.checked = self.file_items[key].checkState() == Qt.CheckState.Checked
            projects.save_project(
                path, list(self.workspaces.values()), self.workspace.id, self.project_settings()
            )
            self.project_path = Path(path)
            self.project_dirty = False
            self.setWindowModified(False)
            self.status.setText("Project saved: " + str(path))
            return True
        except Exception as error:
            QMessageBox.warning(self, "Project could not be saved", str(error))
            return False

    def reset_project(self):
        self.cancel()
        self.restoring_project = True
        for workspace in self.workspaces.values():
            workspace.temp.cleanup()
        if self.workspace.id not in self.workspaces:
            self.workspace.temp.cleanup()
        self.workspaces = {}
        self.file_items = {}
        self.files.clear()
        self.workspace = Workspace()
        self.rebuild_workspace()
        self.project_path = None
        self.restoring_project = False
        self.project_dirty = False
        self.setWindowModified(False)
        self.update_batch_controls()

    def new_project(self):
        if self.confirm_project_close():
            self.reset_project()

    def open_project(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open project", "", "Pixel Forge projects (*.pixelforge)"
        )
        if path:
            self.open_project_path(path)

    def open_project_path(self, path):
        if not self.confirm_project_close():
            return False
        try:
            documents, active, settings = projects.load_project(path)
        except Exception as error:
            QMessageBox.warning(self, "Project could not be opened", str(error))
            return False
        self.reset_project()
        self.restoring_project = True
        try:
            for workspace in documents:
                self.workspaces[workspace.id] = workspace
                item = QListWidgetItem(workspace.source.name)
                item.setData(Qt.ItemDataRole.UserRole, workspace.id)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(
                    Qt.CheckState.Checked if workspace.checked else Qt.CheckState.Unchecked
                )
                self.file_items[workspace.id] = item
                self.files.addItem(item)
                self.update_file(workspace)
            if active:
                self.activate_workspace(active)
            self.factor.setValue(float(settings.get("factor", 4)))
            self.limit.setValue(int(settings.get("limit", 16)))
            self.preset.setCurrentText(settings.get("preset", "detail"))
            self.optimize.setChecked(bool(settings.get("optimize")))
            for key, check in self.method_checks.items():
                check.setChecked(key in settings.get("methods", self.method_checks))
            self.background.setCurrentText(settings.get("background", "Black"))
            self.blind.setChecked(bool(settings.get("blind", False)))
            if self.comparison:
                self.show_pair()
            self.project_path = Path(path)
            self.project_dirty = False
            self.setWindowModified(False)
            self.status.setText("Project restored. Interrupted processing has not been restarted.")
            self.update_batch_controls()
            return True
        finally:
            self.restoring_project = False

    def editable_image(self, node):
        try:
            return editing.load(node.path, max_mp=self.limit.value())
        except ValueError as error:
            if node.path.suffix.lower() != ".svg" or "raster dimensions" not in str(error):
                raise
            width, ok = QInputDialog.getInt(
                self,
                "Rasterize SVG for editing",
                "Width in pixels (aspect ratio preserved)",
                node.size[0],
                1,
                32768,
            )
            if not ok:
                return None
            return editing.load(
                node.path,
                size=(width, max(1, round(width * node.size[1] / node.size[0]))),
                max_mp=self.limit.value(),
            )

    def edit_image(self):
        dialog = None
        if self.process or self.queue:
            self.status.setText("Finish or cancel processing before editing.")
            return
        node = self.session.nodes.get(self.session.selected)
        if not node:
            return
        try:
            image = self.editable_image(node)
            if image is None:
                return
            dialog = EditorDialog(
                image,
                self,
                state=self.workspace.editor_drafts.get(node.id),
                max_mp=self.limit.value(),
            )
            if not dialog.exec():
                return
            self.workspace.editor_drafts[node.id] = dialog.document.state()
            self.mark_project_dirty()
            if dialog.applied:
                folder = Path(self.temp.name) / uuid.uuid4().hex
                folder.mkdir()
                target = folder / (
                    node.path.stem + ".edited" + (".svg" if dialog.output_svg else ".png")
                )
                if dialog.output_svg:
                    data = artwork.pixel_perfect(dialog.result)
                    if node.path.suffix.lower() == ".svg":
                        old = ET.fromstring(node.path.read_bytes())
                        new = ET.fromstring(data)
                        from .pixel_svg import decode

                        source_grid = decode(node.path.read_bytes())
                        if source_grid is not None:
                            width = (
                                float(old.attrib["width"]) * dialog.result.width / source_grid.width
                            )
                            height = (
                                float(old.attrib["height"])
                                * dialog.result.height
                                / source_grid.height
                            )
                            editing.check_size((round(width), round(height)), self.limit.value())
                            new.set("width", format(width, "g"))
                            new.set("height", format(height, "g"))
                        data = ET.tostring(new, encoding="utf-8", xml_declaration=True)
                    target.write_bytes(data)
                else:
                    dialog.result.save(target)
                self.enqueue(
                    dict(kind="inspect", source=str(target), preview=str(folder / "thumbnail.png")),
                    dict(
                        kind="edit",
                        parent=node.id,
                        method="pixel_edit",
                        label="Edited pixels",
                        params={"source_grid": list(image.size)},
                        draft_source=node.id,
                    ),
                )
            else:
                self.workspace.editor_drafts[node.id] = dialog.document.state()
            self.mark_project_dirty()
        except Exception as error:
            QMessageBox.warning(self, "Could not edit image", str(error))
        finally:
            if dialog is not None:
                dialog.temp.cleanup()
                dialog.deleteLater()

    def edit_batch(self):
        dialog = None
        if self.process or self.queue:
            return
        selected = self.selected_workspaces()
        if not selected:
            self.status.setText("Check images in the Files panel first.")
            return
        node = self.session.nodes.get(self.session.input)
        if not node:
            return
        try:
            image = editing.load(
                node.path,
                size=node.size if node.path.suffix.lower() == ".svg" else None,
                max_mp=self.limit.value(),
            )
            if image is None:
                return
            dialog = BatchEditDialog(image, self, max_mp=self.limit.value())
            if not dialog.exec():
                return
            self.queue_edit_batch(
                selected, dialog.operation, dialog.params, dialog.rasterize.isChecked()
            )
        except Exception as error:
            QMessageBox.warning(self, "Batch edit could not start", str(error))
        finally:
            if dialog is not None:
                dialog.temp.cleanup()
                dialog.deleteLater()

    def queue_edit_batch(self, workspaces, operation, params, rasterize=False):
        skipped = []
        from .pixel_svg import decode

        for workspace in workspaces:
            node = workspace.session.nodes.get(workspace.session.input)
            if node is None:
                continue
            size = None
            if node.path.suffix.lower() == ".svg" and decode(node.path.read_bytes()) is None:
                if not rasterize:
                    skipped.append(workspace.source.name + ": enable SVG rasterization")
                    continue
                size = node.size
            folder = Path(workspace.temp.name) / uuid.uuid4().hex
            folder.mkdir()
            target = folder / (node.path.stem + "." + operation.replace("_", "-") + ".png")
            request = dict(
                kind="edit",
                source=str(node.path),
                target=str(target),
                operation=operation,
                params=params,
                raster_size=size,
                max_mp=self.limit.value(),
                preview=str(folder / "thumbnail.png"),
            )
            context = dict(
                kind="edit",
                workspace=workspace.id,
                parent=node.id,
                method=operation,
                label=operation.replace("_", " ").title(),
                params=params,
            )
            self.enqueue(request, context)
        if skipped:
            QMessageBox.information(self, "Skipped inputs", "\n".join(skipped))

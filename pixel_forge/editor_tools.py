"""Canvas commands with native clipboard support and focused keyboard shortcuts."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QApplication, QGridLayout, QGroupBox, QLabel, QPushButton

from . import editing, pixel_tools, text_layers


class EditorToolsMixin:
    def build_selection_controls(self, side):
        group = QGroupBox("Pixel selection and transforms")
        layout = QGridLayout(group)
        self.canvas_actions = {}
        commands = [
            ("copy", "Copy", self.copy_selection, QKeySequence.StandardKey.Copy),
            ("cut", "Cut", self.cut_selection, QKeySequence.StandardKey.Cut),
            ("paste", "Paste", self.paste_selection, QKeySequence.StandardKey.Paste),
            ("delete", "Clear pixels", self.delete_selection, QKeySequence.StandardKey.Delete),
            ("select_all", "Select all", self.select_all, QKeySequence.StandardKey.SelectAll),
            ("deselect", "Deselect", self.deselect, "Escape"),
            (
                "flip_horizontal",
                "Flip horizontal",
                lambda: self.transform_artwork("flip_horizontal"),
                None,
            ),
            (
                "flip_vertical",
                "Flip vertical",
                lambda: self.transform_artwork("flip_vertical"),
                None,
            ),
            ("rotate_ccw", "Rotate left", lambda: self.transform_artwork("rotate_ccw"), None),
            ("rotate_cw", "Rotate right", lambda: self.transform_artwork("rotate_cw"), None),
        ]
        for index, (key, title, callback, shortcut) in enumerate(commands):
            action = QAction(title, self.canvas)
            if key.startswith("rotate_"):
                action.setToolTip("Rotate selected pixels, or the whole canvas, by 90 degrees.")
            action.triggered.connect(callback)
            if shortcut:
                action.setShortcut(shortcut)
                action.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
                self.canvas.addAction(action)
            self.canvas_actions[key] = action
            button = QPushButton(title)
            button.setToolTip(action.toolTip())
            button.clicked.connect(action.trigger)
            action.changed.connect(lambda a=action, b=button: b.setEnabled(a.isEnabled()))
            layout.addWidget(button, index // 2, index % 2)
        hint = QLabel(
            "Select: drag a region; drag inside it to move. Arrows move 1 px; Shift moves 10.\n"
            "Transforms affect selected pixels, or the whole canvas and text layers when deselected."
        )
        hint.setWordWrap(True)
        layout.addWidget(hint, len(commands) // 2, 0, 1, 2)
        side.addWidget(group)
        self.canvas.selection_changed.connect(self.update_canvas_actions)
        QApplication.clipboard().dataChanged.connect(self.update_canvas_actions)

    def canvas_editable(self):
        return not (
            self.process
            or self.preview is not None
            or self.before.isChecked()
            or self.canvas.before is not None
            or self.canvas.anchor is not None
        )

    def update_canvas_actions(self):
        if not hasattr(self, "canvas_actions"):
            return
        ready = self.canvas_editable()
        if hasattr(self, "text_panel"):
            self.text_panel.setEnabled(ready)
            self.add_text_button.setEnabled(ready)
        selected = self.canvas.selection is not None
        for key, action in self.canvas_actions.items():
            enabled = ready
            if key in ("copy", "cut", "delete"):
                enabled = ready and selected
            elif key == "paste":
                mime = QApplication.clipboard().mimeData()
                enabled = ready and mime is not None and mime.hasImage()
            elif key == "deselect":
                enabled = (ready and selected) or self.canvas.anchor is not None
            action.setEnabled(enabled)

    def tool_changed(self, tool):
        self.canvas.set_tool(tool)
        self.brush_size.setEnabled(tool in ("Pencil", "Eraser", "Line", "Rectangle"))
        self.filled_shape.setEnabled(tool == "Rectangle")
        if tool in ("Select", "Move selection"):
            self.status.setText(
                "Drag to select; drag inside a selection to move pixels. Arrow keys nudge."
            )
        self.canvas.setFocus()

    def copy_selection(self):
        if not self.canvas_editable() or self.canvas.selection is None:
            return False
        rect = pixel_tools.bounds(self.canvas.selection, self.document.image.size)
        QApplication.clipboard().setImage(text_layers.qimage(self.document.image.crop(rect)))
        self.status.setText("Selected pixels copied, including transparency.")
        self.canvas.setFocus()
        return True

    def cut_selection(self):
        if self.copy_selection():
            self.delete_selection()

    def delete_selection(self):
        if not self.canvas_editable() or self.canvas.selection is None:
            return
        image = self.document.image.copy()
        image.paste((0, 0, 0, 0), pixel_tools.bounds(self.canvas.selection, image.size))
        self.document.replace(image)
        self.changed()
        self.status.setText("Selected pixels cleared. Text layers stay separate.")
        self.canvas.setFocus()

    def paste_selection(self):
        if not self.canvas_editable():
            return
        image = QApplication.clipboard().image()
        if image.isNull():
            self.status.setText("The clipboard does not contain an image.")
            return
        try:
            editing.check_size((image.width(), image.height()), self.max_mp)
            patch = text_layers.pillow(image)
            position = self.canvas.selection[:2] if self.canvas.selection else (0, 0)
            result, selected = pixel_tools.paste(self.document.image, patch, position)
            self.document.replace(result)
            self.canvas.selection = selected
            self.tools.setCurrentText("Move selection")
            self.changed()
            clipped = patch.size != (selected[2] - selected[0], selected[3] - selected[1])
            self.status.setText(
                "Pasted pixels. Drag the selection to move it."
                + (" Image clipped to the canvas." if clipped else "")
            )
            self.canvas.setFocus()
        except ValueError as error:
            self.status.setText(str(error))

    def transform_artwork(self, operation):
        if not self.canvas_editable():
            return
        try:
            image, selected = pixel_tools.transform(
                self.document.image, operation, self.canvas.selection
            )
            editing.check_size(image.size, self.max_mp)
            layers = self.document.text_layers
            if self.canvas.selection is None:
                layers = pixel_tools.transform_layers(layers, operation, self.document.image.size)
            self.document.replace(image, layers=layers)
            self.canvas.selection = selected
            self.text_panel.sync()
            self.changed()
            self.status.setText(
                "Transformed selected pixels."
                if selected
                else "Transformed canvas and editable text layers."
            )
            self.canvas.setFocus()
        except ValueError as error:
            self.status.setText(str(error))

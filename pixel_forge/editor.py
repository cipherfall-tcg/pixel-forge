"""Dedicated pixel editor and reusable broad-operation controls."""

import json
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from PySide6.QtCore import QAbstractTableModel, QModelIndex, QProcess, QRectF, Qt, Signal
from PySide6.QtGui import QAction, QColor, QImage, QKeySequence, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QSplitter,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from . import editing, pixel_tools, text_layers
from .edit_document import EditDocument
from .editor_tools import EditorToolsMixin
from .progress_ui import ProgressDetails, WorkerFeedback
from .runtime import worker_command
from .widgets import AnimatedProgressBar


def qimage(image):
    image = image.convert("RGBA")
    return QImage(image.tobytes(), image.width, image.height, QImage.Format.Format_RGBA8888).copy()


class PixelCanvas(QWidget):
    changed = Signal()
    sampled = Signal(object)
    inspected = Signal(str)
    selection_changed = Signal()

    def __init__(self, document):
        super().__init__()
        self.document = document
        self.zoom = 12
        self.grid = True
        self.tool = "Pencil"
        self.brush_size = 1
        self.filled_rectangle = False
        self.gesture_tool = None
        self.gesture_selection = None
        self.ink = (0, 0, 0, 255)
        self.selection = None
        self.before = None
        self.anchor = None
        self.last = None
        self.before_view = False
        self.preview_image = None
        self.pan_last = None
        self.print_guides = None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.refresh()

    def refresh(self):
        self.bitmap = qimage(
            self.document.original
            if self.before_view
            else (
                text_layers.render(self.preview_image, self.document.text_layers)
                if self.preview_image is not None
                else self.document.composite()
            )
        )
        self.resize(round(self.bitmap.width() * self.zoom), round(self.bitmap.height() * self.zoom))
        self.update()

    def mask(self):
        if self.selection is None:
            return None
        mask = Image.new("L", self.document.image.size)
        x0, y0, x1, y1 = self.selection
        ImageDraw.Draw(mask).rectangle((x0, y0, x1 - 1, y1 - 1), fill=255)
        return mask

    def paintEvent(self, event):
        painter = QPainter(self)
        tile = 12
        bounds = event.rect()
        for y in range(bounds.top() // tile * tile, bounds.bottom() + tile, tile):
            for x in range(bounds.left() // tile * tile, bounds.right() + tile, tile):
                painter.fillRect(
                    x,
                    y,
                    tile,
                    tile,
                    QColor("#253247" if (x // tile + y // tile) % 2 else "#48536a"),
                )
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        painter.drawImage(QRectF(0, 0, self.width(), self.height()), self.bitmap)
        if self.grid and self.zoom >= 8:
            painter.setPen(QPen(QColor(90, 160, 185, 100), 1))
            rect = event.rect()
            for x in range(
                max(0, int(rect.left() / self.zoom)),
                min(self.bitmap.width(), int(rect.right() / self.zoom) + 1) + 1,
            ):
                painter.drawLine(int(x * self.zoom), rect.top(), int(x * self.zoom), rect.bottom())
            for y in range(
                max(0, int(rect.top() / self.zoom)),
                min(self.bitmap.height(), int(rect.bottom() / self.zoom) + 1) + 1,
            ):
                painter.drawLine(rect.left(), int(y * self.zoom), rect.right(), int(y * self.zoom))
        if self.selection:
            a, b, c, d = self.selection
            painter.setPen(QPen(QColor("#ffcf67"), 2, Qt.PenStyle.DashLine))
            painter.drawRect(
                QRectF(a * self.zoom, b * self.zoom, (c - a) * self.zoom, (d - b) * self.zoom)
            )
        if self.print_guides is not None:
            from .printing import paint_guides, placement

            painter.save()
            placed = placement(
                self.document.image.size,
                QRectF(0, 0, *self.print_guides.outer_mm),
                self.print_guides.fit,
            )
            ratio = self.width() / placed.width()
            painter.translate(-placed.x() * ratio, -placed.y() * ratio)
            painter.scale(ratio, ratio)
            paint_guides(painter, self.print_guides, ratio)
            painter.restore()

    def pixel(self, event):
        x = int(event.position().x() / self.zoom)
        y = int(event.position().y() / self.zoom)
        return max(0, min(self.document.image.width - 1, x)), max(
            0, min(self.document.image.height - 1, y)
        )

    def set_tool(self, tool):
        self.cancel_gesture()
        self.tool = tool

    def draw(self, point):
        ink = (0, 0, 0, 0) if self.gesture_tool == "Eraser" else self.ink
        self.document.image = pixel_tools.draw(
            self.document.image,
            self.last or point,
            point,
            ink,
            self.brush_size,
            selection=self.selection,
        )
        self.last = point
        self.refresh()

    def preview_gesture(self, point):
        if self.gesture_tool == "Move selection":
            self.document.image, self.selection = pixel_tools.move(
                self.before,
                self.gesture_selection,
                point[0] - self.anchor[0],
                point[1] - self.anchor[1],
            )
            self.selection_changed.emit()
        elif self.gesture_tool in ("Line", "Rectangle"):
            self.document.image = pixel_tools.draw(
                self.before,
                self.anchor,
                point,
                self.ink,
                self.brush_size,
                rectangle=self.gesture_tool == "Rectangle",
                filled=self.filled_rectangle,
                selection=self.gesture_selection,
            )
        self.refresh()

    def cancel_gesture(self):
        if self.anchor is None and self.before is None:
            return False
        if self.before is not None:
            self.document.image = self.before
        self.selection = self.gesture_selection
        self.before = self.anchor = self.last = self.gesture_tool = None
        self.refresh()
        self.selection_changed.emit()
        return True

    def mousePressEvent(self, event):
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        if event.button() == Qt.MouseButton.MiddleButton:
            self.pan_last = event.globalPosition()
            return
        if event.button() != Qt.MouseButton.LeftButton or self.before_view:
            return
        point = self.pixel(event)
        if self.tool == "Eyedropper":
            self.sampled.emit(self.document.image.getpixel(point))
            return
        self.gesture_selection = self.selection
        inside = self.selection is not None and (
            self.selection[0] <= point[0] < self.selection[2]
            and self.selection[1] <= point[1] < self.selection[3]
        )
        if self.tool == "Move selection" and not inside:
            self.inspected.emit("Select pixels first, then drag inside the selection.")
            return
        self.anchor = point
        self.gesture_tool = (
            "Move selection" if inside and self.tool in ("Select", "Move selection") else self.tool
        )
        if self.gesture_tool == "Select":
            self.selection = (*point, point[0] + 1, point[1] + 1)
            self.selection_changed.emit()
            self.update()
            return
        self.before = self.document.image.copy()
        self.last = None
        if self.gesture_tool == "Fill":
            mask = editing.matching(self.document.image, self.document.image.getpixel(point), 0)
            if self.document.image.getpixel(point)[3] == 0:
                mask = np.asarray(self.document.image)[..., 3] == 0
            if self.mask() is not None:
                mask &= np.asarray(self.mask()) > 0
            mask = editing.connected(mask, [point])
            array = np.array(self.document.image)
            array[mask] = self.ink
            self.document.image = Image.fromarray(array)
            self.refresh()
        elif self.gesture_tool in ("Pencil", "Eraser"):
            self.draw(point)
        else:
            self.preview_gesture(point)
        self.selection_changed.emit()

    def mouseMoveEvent(self, event):
        if self.pan_last is not None and event.buttons() & Qt.MouseButton.MiddleButton:
            delta = event.globalPosition() - self.pan_last
            scroll = self.parentWidget().parentWidget()
            if isinstance(scroll, QScrollArea):
                scroll.horizontalScrollBar().setValue(
                    scroll.horizontalScrollBar().value() - int(delta.x())
                )
                scroll.verticalScrollBar().setValue(
                    scroll.verticalScrollBar().value() - int(delta.y())
                )
            self.pan_last = event.globalPosition()
            return
        point = self.pixel(event)
        self.inspected.emit(
            f"x {point[0]} · y {point[1]} · RGBA {self.document.image.getpixel(point)}"
        )
        if (
            event.buttons() & Qt.MouseButton.LeftButton
            and not self.before_view
            and self.anchor is not None
        ):
            if self.gesture_tool == "Select":
                x, y = self.anchor
                a, b = point
                self.selection = (min(x, a), min(y, b), max(x, a) + 1, max(y, b) + 1)
                self.selection_changed.emit()
                self.update()
            elif self.gesture_tool in ("Pencil", "Eraser"):
                self.draw(point)
            elif self.gesture_tool != "Fill":
                self.preview_gesture(point)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.MiddleButton:
            self.pan_last = None
            return
        if event.button() != Qt.MouseButton.LeftButton:
            return
        if self.gesture_tool == "Select" and self.anchor is not None:
            x, y = self.anchor
            a, b = self.pixel(event)
            self.selection = (min(x, a), min(y, b), max(x, a) + 1, max(y, b) + 1)
        if self.before is not None:
            point = self.pixel(event)
            if self.gesture_tool in ("Line", "Rectangle", "Move selection"):
                self.preview_gesture(point)
            elif self.gesture_tool in ("Pencil", "Eraser"):
                self.draw(point)
            self.document.commit(self.before)
            self.before = None
            self.changed.emit()
        self.anchor = self.last = self.gesture_tool = None
        self.selection_changed.emit()

    def keyPressEvent(self, event):
        directions = {
            Qt.Key.Key_Left: (-1, 0),
            Qt.Key.Key_Right: (1, 0),
            Qt.Key.Key_Up: (0, -1),
            Qt.Key.Key_Down: (0, 1),
        }
        if (
            event.key() in directions
            and self.selection
            and not self.before_view
            and self.before is None
        ):
            if not event.modifiers() & (
                Qt.KeyboardModifier.ControlModifier
                | Qt.KeyboardModifier.AltModifier
                | Qt.KeyboardModifier.MetaModifier
            ):
                dx, dy = directions[event.key()]
                step = 10 if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1
                image, self.selection = pixel_tools.move(
                    self.document.image, self.selection, dx * step, dy * step
                )
                self.document.replace(image)
                self.changed.emit()
                self.selection_changed.emit()
                event.accept()
                return
        super().keyPressEvent(event)


class PaletteModel(QAbstractTableModel):
    def __init__(self, image, entries=None):
        super().__init__()
        self.entries = editing.palette(image) if entries is None else entries
        self.mapping = {e["color"]: e["color"] for e in self.entries}
        self.keep = set()

    def rowCount(self, parent=QModelIndex()):
        return len(self.entries)

    def columnCount(self, parent=QModelIndex()):
        return 5

    def headerData(self, section, orientation, role):
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return ["Source color", "Pixels", "Coverage", "Keep", "Replacement"][section]

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        entry = self.entries[index.row()]
        c = index.column()
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole):
            return [
                entry["color"],
                str(entry["count"]),
                f"{entry['coverage']:.2%}",
                "",
                self.mapping[entry["color"]],
            ][c]
        if role == Qt.ItemDataRole.DecorationRole and c in (0, 4):
            return QColor(entry["color"] if c == 0 else self.mapping[entry["color"]])
        if role == Qt.ItemDataRole.CheckStateRole and c == 3:
            return Qt.CheckState.Checked if entry["color"] in self.keep else Qt.CheckState.Unchecked

    def flags(self, index):
        flags = super().flags(index)
        if index.column() == 3:
            flags |= Qt.ItemFlag.ItemIsUserCheckable
        if index.column() == 4:
            flags |= Qt.ItemFlag.ItemIsEditable
        return flags

    def setData(self, index, value, role):
        key = self.entries[index.row()]["color"]
        if index.column() == 3 and role == Qt.ItemDataRole.CheckStateRole:
            if getattr(value, "value", value) == Qt.CheckState.Checked.value:
                self.keep.add(key)
                self.mapping[key] = key
            else:
                self.keep.discard(key)
        elif index.column() == 4 and role == Qt.ItemDataRole.EditRole:
            try:
                self.mapping[key] = key if key in self.keep else editing.hex_color(value)
            except ValueError:
                return False
        else:
            return False
        self.dataChanged.emit(self.index(index.row(), 0), self.index(index.row(), 4))
        return True


class PaletteDialog(QDialog):
    def __init__(self, image, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Palette reduction")
        self.resize(790, 580)
        self.image = image
        self.process = None
        self.temp = tempfile.TemporaryDirectory(prefix="pixel-forge-palette-")
        self.model = PaletteModel(image, entries=[])
        layout = QVBoxLayout(self)
        self.info = QLabel(
            "Lock colors to keep, suggest merges, then edit replacement colors. Fully transparent pixels are ignored."
        )
        if self.model.entries and self.model.entries[0].get("total_colors", 0) > len(
            self.model.entries
        ):
            self.info.setText(
                "Showing the 65,536 most frequent colors. Rarer colors will snap to the nearest retained color."
            )
        self.info.setWordWrap(True)
        layout.addWidget(self.info)
        self.progress_details = ProgressDetails()
        layout.addWidget(self.progress_details)
        row = QHBoxLayout()
        self.count = QSpinBox()
        self.count.setRange(1, 256)
        self.count.setValue(16)
        row.addWidget(QLabel("Target colors"))
        row.addWidget(self.count)
        suggest = QPushButton("Suggest merges")
        suggest.clicked.connect(self.suggest)
        row.addWidget(suggest)
        export = QPushButton("Export mapping…")
        export.clicked.connect(self.export_mapping)
        row.addWidget(export)
        load = QPushButton("Load mapping…")
        load.clicked.connect(self.load_mapping)
        row.addWidget(load)
        layout.addLayout(row)
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.doubleClicked.connect(self.pick_replacement)
        layout.addWidget(self.table)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.buttons = buttons
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.start_palette("palette_analyze")

    def start_palette(self, kind):
        if self.process:
            return
        folder = Path(self.temp.name)
        source = folder / "source.png"
        if not source.exists():
            self.image.save(source)
        target = folder / "result.json"
        request = dict(
            kind=kind,
            source=str(source),
            target=str(target),
            count=self.count.value(),
            keep=list(self.model.keep),
            max_mp=128,
        )
        process = QProcess(self)
        self.process = process
        command = worker_command()
        process.setProgram(command[0])
        process.setArguments(command[1:])
        WorkerFeedback(
            process,
            request,
            self.progress_details,
            "Palette analysis" if kind == "palette_analyze" else "Palette merge suggestions",
        )
        process.started.connect(
            lambda: (process.write(json.dumps(request).encode()), process.closeWriteChannel())
        )
        process.finished.connect(
            lambda code, status: self.palette_finished(process, target, kind, code)
        )
        process.errorOccurred.connect(lambda error: self.palette_failed(process, error))
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(False)
        self.info.setText("Analyzing palette… Cancel closes this operation.")
        process.start()

    def palette_failed(self, process, error):
        if error == QProcess.ProcessError.FailedToStart and self.process is process:
            process.feedback.stop("Failed")
            self.info.setText(process.errorString())
            self.process = None
            process.deleteLater()

    def palette_finished(self, process, target, kind, code):
        if self.process is not process:
            return
        try:
            process.feedback.result(code)
            data = json.loads(target.read_text())
            if kind == "palette_analyze":
                self.model.beginResetModel()
                self.model.entries = data
                self.model.mapping = {e["color"]: e["color"] for e in data}
                self.model.endResetModel()
                self.info.setText(
                    "Lock Keep colors, then suggest merges. Double-click replacements to choose colors."
                )
                if data and data[0].get("total_colors", 0) > len(data):
                    self.info.setText(
                        "Showing the 65,536 most frequent colors; rarer colors snap to retained colors."
                    )
            else:
                self.model.mapping = data
                self.model.layoutChanged.emit()
                self.info.setText(
                    f"Suggested {len(set(data.values()))} colors. Preview before applying."
                )
            self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(True)
        except Exception as error:
            self.progress_details.finish("Failed")
            self.info.setText(str(error))
        self.process = None
        process.deleteLater()

    def done(self, result):
        if self.process:
            process, self.process = self.process, None
            process.feedback.stop()
            process.kill()
            process.waitForFinished(3000)
            process.deleteLater()
        super().done(result)

    def suggest(self):
        self.start_palette("palette_suggest")

    def pick_replacement(self, index):
        if index.column() != 4:
            return
        key = self.model.entries[index.row()]["color"]
        result = QColorDialog.getColor(QColor(self.model.mapping[key]), self, "Replacement color")
        if result.isValid():
            self.model.setData(index, result.name(), Qt.ItemDataRole.EditRole)

    def export_mapping(self):
        if self.process:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export palette mapping", "palette.json", "JSON (*.json)"
        )
        if path:
            Path(path).write_text(json.dumps(self.model.mapping, indent=2) + "\n")

    def load_mapping(self):
        if self.process:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Load palette mapping", "", "JSON (*.json)")
        if not path:
            return
        try:
            mapping = json.loads(Path(path).read_text())
            mapping = {editing.hex_color(k): editing.hex_color(v) for k, v in mapping.items()}
            for key in self.model.mapping:
                self.model.mapping[key] = key if key in self.model.keep else mapping.get(key, key)
            self.model.layoutChanged.emit()
        except Exception as error:
            self.info.setText(str(error))


class OperationControls(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.mapping = None
        form = QFormLayout(self)
        self.form = form
        self.color_rows = {}
        self.operation = QComboBox()
        for operation in editing.OPERATIONS:
            if operation != "crop":
                self.operation.addItem(operation.replace("_", " ").title(), operation)
        form.addRow("Operation", self.operation)
        self.color = QLineEdit("#000000")
        self.replacement = QLineEdit("#ffffff")
        for title, field in [("Color", self.color), ("Replacement", self.replacement)]:
            holder = QWidget()
            row = QHBoxLayout(holder)
            row.setContentsMargins(0, 0, 0, 0)
            self.color_rows[field] = holder
            row.addWidget(field)
            pick = QPushButton("Pick…")
            pick.clicked.connect(lambda checked=False, f=field: self.pick(f))
            row.addWidget(pick)
            form.addRow(title, holder)
        self.width = QSpinBox()
        self.width.setRange(1, 32)
        form.addRow("Outline width", self.width)
        self.tolerance = QSpinBox()
        self.tolerance.setRange(0, 100)
        form.addRow("Tolerance (ΔE)", self.tolerance)
        self.count = QSpinBox()
        self.count.setRange(1, 256)
        self.count.setValue(16)
        form.addRow("Palette colors", self.count)
        self.padding = QSpinBox()
        self.padding.setRange(0, 4096)
        self.padding.setValue(1)
        form.addRow("Padding (px)", self.padding)
        self.all_matching = QCheckBox("All matching regions")
        self.all_matching.setToolTip(
            "Remove matching colors everywhere, including enclosed regions"
        )
        form.addRow(self.all_matching)
        self.expand = QCheckBox("Expand canvas for outline")
        self.expand.setChecked(True)
        form.addRow(self.expand)
        self.replace_alpha = QCheckBox("Replace alpha during color swap")
        form.addRow(self.replace_alpha)
        self.palette_button = QPushButton("Review palette / load mapping…")
        form.addRow(self.palette_button)
        self.count.valueChanged.connect(lambda value: setattr(self, "mapping", None))
        self.operation.currentIndexChanged.connect(self.update_fields)
        self.update_fields()

    def update_fields(self):
        op = self.operation.currentData()
        if op == "pad" and self.color.text() == "#000000":
            self.color.setText("#00000000")
        self.form.setRowVisible(self.color_rows[self.color], op not in ("reduce_palette", "trim"))
        for widget, enabled in [
            (self.width, "outline" in op),
            (self.tolerance, op in ("remove_outline", "remove_background", "color_swap")),
            (self.replacement, op == "color_swap"),
            (self.count, op == "reduce_palette"),
            (self.padding, op == "pad"),
            (self.all_matching, op == "remove_background"),
            (self.expand, op == "add_outline"),
            (self.replace_alpha, op == "color_swap"),
            (self.palette_button, op == "reduce_palette"),
        ]:
            widget.setEnabled(enabled)
            self.form.setRowVisible(self.color_rows.get(widget, widget), enabled)

    def pick(self, field):
        try:
            initial = QColor(*editing.color(field.text()))
        except ValueError:
            initial = QColor(0, 0, 0)
        value = QColorDialog.getColor(
            initial,
            self,
            "Choose color",
            QColorDialog.ColorDialogOption.ShowAlphaChannel,
        )
        if value.isValid():
            field.setText(editing.hex_color(value.getRgb(), True))

    def params(self):
        params = dict(
            color=editing.hex_color(editing.color(self.color.text()), True),
            replacement=editing.hex_color(editing.color(self.replacement.text()), True),
            width=self.width.value(),
            tolerance=self.tolerance.value(),
            count=self.count.value(),
            padding=self.padding.value(),
            all_matching=self.all_matching.isChecked(),
            expand=self.expand.isChecked(),
            replace_alpha=self.replace_alpha.isChecked(),
        )
        if self.mapping is not None:
            params["mapping"] = self.mapping
        return params


class EditorDialog(EditorToolsMixin, QDialog):
    draft_changed = Signal()

    def __init__(self, image, parent=None, *, state=None, max_mp=16):
        super().__init__(parent)
        self.setWindowTitle("Pixel Forge · Edit image")
        self.resize(1240, 850)
        self.document = EditDocument.restore(state) if state else EditDocument(image)
        self.max_mp = max_mp
        self.applied = False
        self.output_svg = False
        self.result = None
        self.process = None
        self.temp = tempfile.TemporaryDirectory(prefix="pixel-forge-editor-")
        self.preview = None
        self.preview_params = None
        layout = QVBoxLayout(self)
        tool_row = QHBoxLayout()
        row = QHBoxLayout()
        self.tools = QComboBox()
        self.tools.addItems(
            [
                "Pencil",
                "Eraser",
                "Line",
                "Rectangle",
                "Eyedropper",
                "Fill",
                "Select",
                "Move selection",
            ]
        )
        tool_row.addWidget(QLabel("Tool"))
        tool_row.addWidget(self.tools)
        self.brush_size = QSpinBox()
        self.brush_size.setRange(1, 128)
        self.brush_size.setSuffix(" px")
        self.brush_size.setAccessibleName("Brush and stroke size")
        tool_row.addWidget(QLabel("Brush / stroke"))
        tool_row.addWidget(self.brush_size)
        self.filled_shape = QCheckBox("Filled rectangle")
        self.filled_shape.setEnabled(False)
        tool_row.addWidget(self.filled_shape)
        tool_row.addStretch()
        layout.addLayout(tool_row)
        self.ink = QPushButton("Ink color…")
        self.ink.clicked.connect(self.pick_ink)
        row.addWidget(self.ink)
        self.opacity = QSlider(Qt.Orientation.Horizontal)
        self.opacity.setRange(0, 255)
        self.opacity.setValue(255)
        self.opacity.setMaximumWidth(120)
        row.addWidget(QLabel("Alpha"))
        row.addWidget(self.opacity)
        self.alpha_label = QLabel("255")
        row.addWidget(self.alpha_label)
        self.zoom = QSpinBox()
        self.zoom.setRange(25, 6400)
        self.zoom.setSingleStep(100)
        self.zoom.setSuffix("%")
        self.zoom.setValue(min(1200, max(25, int(650 / max(self.document.image.size) * 100))))
        row.addWidget(QLabel("Zoom"))
        row.addWidget(self.zoom)
        self.grid = QCheckBox("Grid")
        self.grid.setChecked(True)
        row.addWidget(self.grid)
        self.before = QCheckBox("Before")
        row.addWidget(self.before)
        layout.addLayout(row)
        split = QSplitter()
        self.canvas = PixelCanvas(self.document)
        self.scroll = QScrollArea()
        self.scroll.setWidget(self.canvas)
        split.addWidget(self.scroll)
        panel = QWidget()
        side = QVBoxLayout(panel)
        self.operations = OperationControls()
        self.build_selection_controls(side)
        from .text_ui import TextLayerPanel

        self.text_panel = TextLayerPanel(self.document)
        self.text_toggle = QPushButton("Edit text layers")
        self.text_toggle.setCheckable(True)
        self.text_toggle.setChecked(bool(self.document.text_layers))
        self.text_toggle.toggled.connect(self.text_panel.setVisible)
        self.text_panel.setVisible(bool(self.document.text_layers))
        side.addWidget(self.text_toggle)
        self.add_text_button = QPushButton("Add text layer")
        self.add_text_button.clicked.connect(self.text_panel.add)
        side.addWidget(self.add_text_button)
        side.addWidget(self.text_panel)
        self.text_panel.changed.connect(self.text_changed)
        self.guides = QCheckBox("Show print guides")
        self.guides.setToolTip(
            "Preview trim and safe-area boundaries from the current print export settings."
        )
        self.guides.toggled.connect(self.toggle_print_guides)
        side.addWidget(self.guides)
        side.addWidget(self.operations)
        self.operations.palette_button.clicked.connect(self.palette)
        self.preview_button = QPushButton("Preview operation")
        self.preview_button.clicked.connect(self.preview_operation)
        side.addWidget(self.preview_button)
        self.processing = AnimatedProgressBar()
        self.processing.setRange(0, 1)
        self.processing.setValue(0)
        side.addWidget(self.processing)
        self.progress_details = ProgressDetails()
        side.addWidget(self.progress_details)
        self.apply_operation = QPushButton("Apply preview")
        self.apply_operation.setEnabled(False)
        self.apply_operation.clicked.connect(self.accept_preview)
        side.addWidget(self.apply_operation)
        self.cancel_preview = QPushButton("Discard preview / cancel work")
        self.cancel_preview.clicked.connect(self.discard_preview)
        side.addWidget(self.cancel_preview)
        for title, callback in [
            ("Crop to selection", self.crop),
            ("Trim transparency", lambda: self.local_operation("trim", {})),
        ]:
            button = QPushButton(title)
            button.clicked.connect(callback)
            side.addWidget(button)
        self.svg = QCheckBox("Apply as Pixelpure SVG")
        side.addWidget(self.svg)
        side.addStretch()
        panel_scroll = QScrollArea()
        panel_scroll.setWidgetResizable(True)
        panel_scroll.setWidget(panel)
        split.addWidget(panel_scroll)
        split.setSizes([850, 350])
        layout.addWidget(split, 1)
        bottom = QHBoxLayout()
        self.undo_button = QPushButton("Undo")
        self.redo_button = QPushButton("Redo")
        self.undo_button.clicked.connect(self.undo)
        self.redo_button.clicked.connect(self.redo)
        bottom.addWidget(self.undo_button)
        bottom.addWidget(self.redo_button)
        self.status = QLabel("Paint exact pixels; eyedropper samples RGBA.")
        self.status.setWordWrap(True)
        self.text_panel.error.connect(self.status.setText)
        bottom.addWidget(self.status, 1)
        self.apply = QPushButton("Apply as new variant")
        self.apply.clicked.connect(self.finish)
        bottom.addWidget(self.apply)
        keep = QPushButton("Keep draft and close")
        keep.clicked.connect(self.keep_draft)
        bottom.addWidget(keep)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        bottom.addWidget(cancel)
        layout.addLayout(bottom)
        self.tools.currentTextChanged.connect(self.tool_changed)
        self.brush_size.valueChanged.connect(
            lambda value: setattr(self.canvas, "brush_size", value)
        )
        self.filled_shape.toggled.connect(
            lambda value: setattr(self.canvas, "filled_rectangle", value)
        )
        self.canvas.sampled.connect(self.set_ink)
        self.canvas.inspected.connect(self.status.setText)
        self.canvas.changed.connect(self.changed)
        self.opacity.valueChanged.connect(self.alpha_changed)
        self.zoom.valueChanged.connect(self.zoom_changed)
        self.grid.toggled.connect(
            lambda value: (setattr(self.canvas, "grid", value), self.canvas.update())
        )
        self.before.toggled.connect(
            lambda value: (
                self.canvas.cancel_gesture(),
                setattr(self.canvas, "before_view", value),
                self.canvas.refresh(),
                self.update_canvas_actions(),
            )
        )
        for shortcut, callback in [
            (QKeySequence.StandardKey.Undo, self.undo),
            (QKeySequence.StandardKey.Redo, self.redo),
        ]:
            action = QAction(self.canvas)
            action.setShortcut(shortcut)
            action.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
            action.triggered.connect(callback)
            self.canvas.addAction(action)
        self.set_ink((0, 0, 0, 255))
        self.zoom_changed(self.zoom.value())
        self.changed()

    def set_ink(self, rgba):
        self.canvas.ink = tuple(rgba)
        self.opacity.setValue(rgba[3])
        self.alpha_label.setText(str(rgba[3]))
        self.ink.setText(editing.hex_color(rgba, True))
        self.ink.setStyleSheet(f"border:2px solid {editing.hex_color(rgba)}")
        self.operations.color.setText(editing.hex_color(rgba, True))

    def alpha_changed(self, value):
        self.canvas.ink = self.canvas.ink[:3] + (value,)
        self.alpha_label.setText(str(value))
        self.ink.setText(editing.hex_color(self.canvas.ink, True))

    def pick_ink(self):
        picked = QColorDialog.getColor(
            QColor(*self.canvas.ink),
            self,
            "Ink color",
            QColorDialog.ColorDialogOption.ShowAlphaChannel,
        )
        if picked.isValid():
            self.set_ink(picked.getRgb())

    def zoom_changed(self, value):
        self.canvas.zoom = value / 100
        self.canvas.refresh()

    def deselect(self):
        if self.canvas.cancel_gesture():
            return
        self.canvas.selection = None
        self.canvas.update()
        self.canvas.selection_changed.emit()

    def select_all(self):
        self.canvas.selection = (0, 0, *self.document.image.size)
        self.canvas.update()
        self.canvas.selection_changed.emit()

    def changed(self):
        self.canvas.refresh()
        self.undo_button.setEnabled(bool(self.document.undo_stack))
        self.redo_button.setEnabled(bool(self.document.redo_stack))
        if self.document.history_trimmed:
            self.status.setText("Oldest undo records were discarded at the 256 MiB limit.")
        self.operations.mapping = None
        self.update_canvas_actions()
        self.draft_changed.emit()

    def text_changed(self):
        if self.document.text_layers:
            self.text_toggle.setChecked(True)
        self.changed()

    def toggle_print_guides(self, checked):
        from .printing import PrintSpec

        self.canvas.print_guides = (
            PrintSpec.from_dict(getattr(self.parent(), "print_settings", {})) if checked else None
        )
        self.canvas.update()

    def undo(self):
        if self.canvas.cancel_gesture():
            return
        if self.process or self.preview is not None:
            return
        self.document.undo()
        self.text_panel.sync()
        self.deselect()
        self.changed()

    def redo(self):
        if self.canvas.cancel_gesture():
            return
        if self.process or self.preview is not None:
            return
        self.document.redo()
        self.text_panel.sync()
        self.deselect()
        self.changed()

    def local_operation(self, operation, params):
        if not self.canvas_editable():
            return
        try:
            image = editing.apply(self.document.image, operation, params, max_mp=self.max_mp)
            self.document.replace(image, layers=self.operation_layers(operation, params))
            self.text_panel.sync()
            self.deselect()
            self.changed()
        except Exception as error:
            self.status.setText(str(error))

    def crop(self):
        if self.canvas.selection:
            self.local_operation("crop", {"bounds": self.canvas.selection})
        else:
            self.status.setText("Draw a rectangular selection first.")

    def operation_layers(self, operation, params):
        dx = dy = 0
        if operation == "crop":
            dx, dy = (-params["bounds"][0], -params["bounds"][1])
        elif operation == "trim":
            box = self.document.image.getchannel("A").getbbox()
            if box:
                dx, dy = -box[0], -box[1]
        elif operation == "pad":
            dx = dy = int(params.get("padding", 1))
        elif operation == "add_outline" and params.get("expand", True):
            dx = dy = int(params.get("width", 1))
        return text_layers.translated(self.document.text_layers, dx, dy)

    def palette(self):
        if self.process:
            return
        dialog = PaletteDialog(self.document.image, self)
        if dialog.exec():
            self.operations.count.setValue(dialog.count.value())
            self.operations.mapping = dialog.model.mapping
        dialog.temp.cleanup()
        dialog.deleteLater()

    def preview_operation(self):
        if self.process:
            return
        if self.preview is not None:
            self.discard_preview()
        try:
            params = self.operations.params()
        except ValueError as error:
            self.status.setText(str(error))
            return
        operation = self.operations.operation.currentData()
        if self.canvas.selection and operation in ("add_outline", "pad", "trim"):
            self.status.setText("Deselect before changing canvas dimensions.")
            return
        folder = Path(self.temp.name)
        source = folder / "input.png"
        target = folder / "preview.png"
        self.document.image.save(source)
        target.unlink(missing_ok=True)
        process = QProcess(self)
        self.process = process
        command = worker_command()
        process.setProgram(command[0])
        process.setArguments(command[1:])
        request = dict(
            kind="edit",
            operation=operation,
            source=str(source),
            target=str(target),
            params=params,
            max_mp=self.max_mp,
        )
        WorkerFeedback(
            process, request, self.progress_details, "Preview · " + operation.replace("_", " ")
        )
        process.started.connect(
            lambda: (process.write(json.dumps(request).encode()), process.closeWriteChannel())
        )
        process.finished.connect(lambda code, status: self.preview_finished(process, target, code))
        process.errorOccurred.connect(lambda error: self.preview_failed(process, error))
        self.preview_params = (operation, params)
        self.canvas.setEnabled(False)
        self.text_panel.setEnabled(False)
        self.preview_button.setEnabled(False)
        self.apply.setEnabled(False)
        self.processing.setValue(0)
        self.processing.set_active(True)
        self.update_canvas_actions()
        self.status.setText("Processing preview… Cancel is available.")
        process.start()

    def preview_failed(self, process, error):
        if error == QProcess.ProcessError.FailedToStart and self.process is process:
            process.feedback.stop("Failed")
            self.status.setText(process.errorString())
            self.release_process(process)

    def release_process(self, process):
        self.processing.set_active(False)
        self.process = None
        process.deleteLater()
        self.preview_button.setEnabled(True)
        self.canvas.setEnabled(True)
        self.apply.setEnabled(True)
        self.text_panel.setEnabled(self.preview is None)
        self.update_canvas_actions()

    def preview_finished(self, process, target, code):
        if self.process is not process:
            return
        try:
            process.feedback.result(code)
            with Image.open(target) as image:
                self.preview = image.convert("RGBA")
            if self.canvas.mask() is not None:
                self.preview = Image.composite(
                    self.preview, self.document.image, self.canvas.mask()
                )
            self.canvas.preview_image = self.preview
            self.canvas.refresh()
            self.apply_operation.setEnabled(True)
            self.processing.setValue(1)
            self.canvas.setEnabled(False)
            self.status.setText(
                "Preview only. Apply preview to commit this operation, or discard it."
            )
        except Exception as error:
            self.progress_details.finish("Failed")
            self.status.setText(str(error))
            self.preview = None
        self.release_process(process)
        if self.preview is not None:
            self.canvas.setEnabled(False)

    def discard_preview(self):
        self.processing.set_active(False)
        if self.process:
            process = self.process
            self.process = None
            process.feedback.stop()
            try:
                import psutil

                root = psutil.Process(process.processId())
                for child in root.children(recursive=True):
                    child.kill()
                root.kill()
            except (psutil.Error, ProcessLookupError):
                process.kill()
            process.waitForFinished(3000)
            process.deleteLater()
        self.preview = None
        self.canvas.preview_image = None
        self.apply_operation.setEnabled(False)
        self.preview_button.setEnabled(True)
        self.apply.setEnabled(True)
        self.canvas.setEnabled(True)
        self.canvas.refresh()
        self.text_panel.setEnabled(True)
        self.update_canvas_actions()

    def accept_preview(self):
        if self.preview is None:
            return
        operation, params = self.preview_params
        self.document.replace(self.preview, layers=self.operation_layers(operation, params))
        self.text_panel.sync()
        self.preview = None
        self.canvas.preview_image = None
        self.apply_operation.setEnabled(False)
        self.canvas.setEnabled(True)
        self.text_panel.setEnabled(True)
        self.deselect()
        self.changed()
        self.status.setText("Operation applied. Undo is available.")

    def finish(self):
        if self.canvas.anchor is not None or self.canvas.before is not None:
            self.status.setText("Finish or cancel the canvas gesture first.")
            return
        if self.process:
            return
        if self.preview is not None:
            self.status.setText("Apply or discard the operation preview first.")
            return
        self.applied = True
        self.output_svg = self.svg.isChecked()
        self.result = self.document.composite()
        self.accept()

    def keep_draft(self):
        if self.process:
            return
        self.canvas.cancel_gesture()
        self.discard_preview()
        self.applied = False
        self.accept()

    def reject(self):
        self.canvas.cancel_gesture()
        if self.process:
            self.discard_preview()
        if self.document.dirty:
            choice = QMessageBox.question(
                self,
                "Discard editing draft?",
                "Discard edits from this editing session?",
                QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if choice != QMessageBox.StandardButton.Discard:
                return
        self.discard_preview()
        super().reject()

    def done(self, result):
        self.canvas.cancel_gesture()
        if self.process:
            self.discard_preview()
        super().done(result)


class SamplePreview(QLabel):
    sampled = Signal(object)

    def show_image(self, image):
        self.sample_image = image.convert("RGBA").copy()
        self.setPixmap(
            QPixmap.fromImage(qimage(image)).scaled(460, 550, Qt.AspectRatioMode.KeepAspectRatio)
        )
        self.setToolTip("Click a pixel to sample its RGBA color")

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton or self.pixmap() is None:
            return
        pixmap = self.pixmap()
        x = event.position().x() - (self.width() - pixmap.width()) / 2
        y = event.position().y() - (self.height() - pixmap.height()) / 2
        if 0 <= x < pixmap.width() and 0 <= y < pixmap.height():
            point = (
                min(self.sample_image.width - 1, int(x * self.sample_image.width / pixmap.width())),
                min(
                    self.sample_image.height - 1,
                    int(y * self.sample_image.height / pixmap.height()),
                ),
            )
            self.sampled.emit(self.sample_image.getpixel(point))


class BatchEditDialog(QDialog):
    """Preview one shared operation on a representative image before queueing it."""

    def __init__(self, image, parent=None, max_mp=16):
        super().__init__(parent)
        self.setWindowTitle("Batch editing · preview settings")
        self.resize(900, 700)
        self.image = image
        self.max_mp = max_mp
        self.process = None
        self.preview_key = None
        self.temp = tempfile.TemporaryDirectory(prefix="pixel-forge-batch-preview-")
        layout = QHBoxLayout(self)
        self.picture = SamplePreview()
        self.picture.setMinimumSize(300, 300)
        self.picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.picture.show_image(image)
        layout.addWidget(self.picture, 1)
        panel = QWidget()
        side = QVBoxLayout(panel)
        self.controls = OperationControls()
        side.addWidget(self.controls)
        self.picture.sampled.connect(
            lambda rgba: self.controls.color.setText(editing.hex_color(rgba, True))
        )
        self.controls.palette_button.clicked.connect(self.palette)
        self.info = QLabel(
            "Preview on this image first. The same parameters and palette mapping will be applied to every checked image."
        )
        self.info.setWordWrap(True)
        side.addWidget(self.info)
        self.progress_details = ProgressDetails()
        side.addWidget(self.progress_details)
        self.rasterize = QCheckBox("Rasterize general SVG inputs")
        side.addWidget(self.rasterize)
        preview = QPushButton("Preview on current image")
        preview.clicked.connect(self.preview)
        side.addWidget(preview)
        self.queue_button = QPushButton("Apply to checked images")
        self.queue_button.clicked.connect(self.finish)
        side.addWidget(self.queue_button)
        close = QPushButton("Cancel")
        close.clicked.connect(self.reject)
        side.addWidget(close)
        side.addStretch()
        layout.addWidget(panel)

    def palette(self):
        dialog = PaletteDialog(self.image, self)
        if dialog.exec():
            self.controls.count.setValue(dialog.count.value())
            self.controls.mapping = dialog.model.mapping
        dialog.temp.cleanup()
        dialog.deleteLater()

    def preview(self):
        if self.process:
            return
        try:
            params = self.controls.params()
            op = self.controls.operation.currentData()
        except Exception as error:
            self.info.setText(str(error))
            return
        folder = Path(self.temp.name)
        source = folder / "input.png"
        source_image = self.image
        source_image.save(source)
        target = folder / "preview.png"
        target.unlink(missing_ok=True)
        self.preview_key = json.dumps([op, params], sort_keys=True)
        request = dict(
            kind="edit",
            source=str(source),
            target=str(target),
            operation=op,
            params=params,
            max_mp=self.max_mp,
        )
        process = QProcess(self)
        self.process = process
        command = worker_command()
        process.setProgram(command[0])
        process.setArguments(command[1:])
        WorkerFeedback(
            process, request, self.progress_details, "Batch preview · " + op.replace("_", " ")
        )
        process.started.connect(
            lambda: (process.write(json.dumps(request).encode()), process.closeWriteChannel())
        )
        process.finished.connect(lambda code, status: self.finished_preview(process, target, code))
        process.errorOccurred.connect(lambda error: self.failed_preview(process, error))
        self.queue_button.setEnabled(False)
        self.info.setText("Processing preview…")
        process.start()

    def failed_preview(self, process, error):
        if error == QProcess.ProcessError.FailedToStart and process is self.process:
            process.feedback.stop("Failed")
            self.info.setText(process.errorString())
            self.process = None
            process.deleteLater()
            self.preview_key = None
            self.queue_button.setEnabled(True)

    def finished_preview(self, process, target, code):
        if process is not self.process:
            return
        try:
            result = process.feedback.result(code)
            if self.preview_key != json.dumps(
                [self.controls.operation.currentData(), self.controls.params()], sort_keys=True
            ):
                raise ValueError(
                    "Settings changed while processing. Preview again before queueing."
                )
            if self.controls.operation.currentData() == "reduce_palette":
                self.controls.mapping = result["edit_params"]["mapping"]
            self.preview_key = json.dumps(
                [self.controls.operation.currentData(), self.controls.params()], sort_keys=True
            )
            with Image.open(target) as image:
                self.picture.show_image(image)
            self.info.setText(
                "Preview ready. Queue this operation for all checked images, or adjust the settings and preview again."
            )
        except Exception as error:
            self.preview_key = None
            self.progress_details.finish("Failed")
            self.info.setText(str(error))
        self.process = None
        process.deleteLater()
        self.queue_button.setEnabled(True)

    def finish(self):
        if self.process:
            return
        try:
            params = self.controls.params()
        except Exception as error:
            self.info.setText(str(error))
            return
        op = self.controls.operation.currentData()
        if json.dumps([op, params], sort_keys=True) != self.preview_key:
            self.info.setText("Preview these settings before applying them to the batch.")
            return
        self.operation = op
        self.params = params
        self.accept()

    def done(self, result):
        if self.process:
            process, self.process = self.process, None
            process.feedback.stop()
            process.kill()
            process.waitForFinished(3000)
            process.deleteLater()
        super().done(result)

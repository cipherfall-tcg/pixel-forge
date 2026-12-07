"""Non-destructive lettering controls shared with the pixel editor."""

import copy

from PySide6.QtCore import Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDoubleSpinBox,
    QFontComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from . import text_layers
from .editing import color, hex_color


class TextLayerPanel(QGroupBox):
    changed = Signal()
    error = Signal(str)

    def __init__(self, document, parent=None):
        super().__init__("Editable text layers", parent)
        self.document = document
        self.updating = False
        layout = QVBoxLayout(self)
        self.layers = QListWidget()
        self.layers.setMinimumWidth(100)
        self.layers.setMaximumHeight(100)
        self.layers.currentRowChanged.connect(self.load_fields)
        layout.addWidget(self.layers)
        buttons = QHBoxLayout()
        for index, (title, callback) in enumerate(
            (
                ("Add", self.add),
                ("Delete", self.remove),
                ("Raise", lambda: self.move(1)),
                ("Lower", lambda: self.move(-1)),
            )
        ):
            if index == 2:
                layout.addLayout(buttons)
                buttons = QHBoxLayout()
            button = QPushButton(title)
            button.clicked.connect(callback)
            buttons.addWidget(button)
        layout.addLayout(buttons)
        form = QFormLayout()
        self.text = QPlainTextEdit()
        self.text.setMinimumWidth(100)
        self.text.setMaximumHeight(80)
        self.text.textChanged.connect(self.update_layer)
        form.addRow("Text", self.text)
        self.font = QFontComboBox()
        self.font.setMinimumWidth(100)
        self.font.setMinimumContentsLength(10)
        self.font.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.font.currentFontChanged.connect(self.update_layer)
        form.addRow("Font", self.font)
        self.fields = {}
        for key, label, low, high in (
            ("size", "Size (px)", 1, 4096),
            ("x", "X (px)", -32768, 32768),
            ("y", "Y (px)", -32768, 32768),
            ("width", "Text box (px)", 1, 32768),
        ):
            field = QDoubleSpinBox()
            field.setRange(low, high)
            field.setDecimals(1)
            field.valueChanged.connect(self.update_layer)
            self.fields[key] = field
            form.addRow(label, field)
        self.align = QComboBox()
        self.align.addItems(["Left", "Center", "Right"])
        self.align.currentIndexChanged.connect(self.update_layer)
        form.addRow("Alignment", self.align)
        self.orientation = QComboBox()
        self.orientation.setMinimumContentsLength(12)
        self.orientation.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        for name, basis in (
            ("Normal", [1, 0, 0, 1]),
            ("90° clockwise", [0, 1, -1, 0]),
            ("180°", [-1, 0, 0, -1]),
            ("90° counterclockwise", [0, -1, 1, 0]),
            ("Mirror horizontal", [-1, 0, 0, 1]),
            ("Mirror vertical", [1, 0, 0, -1]),
            ("Mirror + 90° clockwise", [0, -1, -1, 0]),
            ("Mirror + 90° counterclockwise", [0, 1, 1, 0]),
        ):
            self.orientation.addItem(name, basis)
        self.orientation.currentIndexChanged.connect(self.update_layer)
        form.addRow("Orientation", self.orientation)
        self.color = QLineEdit("#ffffffff")
        self.color.editingFinished.connect(self.update_layer)
        color_row = QHBoxLayout()
        color_row.addWidget(self.color)
        pick = QPushButton("Pick…")
        pick.clicked.connect(self.pick_color)
        color_row.addWidget(pick)
        form.addRow("RGBA", color_row)
        self.styles = {}
        row = QHBoxLayout()
        for key in ("bold", "italic", "visible"):
            field = QCheckBox(key.title())
            field.toggled.connect(self.update_layer)
            self.styles[key] = field
            row.addWidget(field)
        form.addRow(row)
        layout.addLayout(form)
        self.sync()

    def sync(self, selected=None):
        selected = self.layers.currentRow() if selected is None else selected
        self.updating = True
        self.layers.clear()
        # Last layer paints on top; list order follows paint order.
        for layer in self.document.text_layers:
            self.layers.addItem(
                ("" if layer["visible"] else "[Hidden] ")
                + (layer["text"].splitlines() or ["Empty text"])[0][:60]
            )
        if self.document.text_layers:
            self.layers.setCurrentRow(max(0, min(selected, len(self.document.text_layers) - 1)))
        self.updating = False
        self.load_fields(self.layers.currentRow())

    def load_fields(self, index):
        if self.updating:
            return
        from PySide6.QtGui import QFont

        valid = 0 <= index < len(self.document.text_layers)
        for widget in [
            self.text,
            self.font,
            self.align,
            self.orientation,
            self.color,
            *self.fields.values(),
            *self.styles.values(),
        ]:
            widget.setEnabled(valid)
        if not valid:
            return
        self.updating = True
        layer = self.document.text_layers[index]
        self.text.setPlainText(layer["text"])
        self.font.setCurrentFont(QFont(layer["font"]))
        for key, widget in self.fields.items():
            widget.setValue(layer[key])
        self.color.setText(layer["color"])
        self.align.setCurrentText(layer["align"].title())
        self.orientation.setCurrentIndex(
            next(
                i
                for i in range(self.orientation.count())
                if self.orientation.itemData(i) == layer["basis"]
            )
        )
        for key, widget in self.styles.items():
            widget.setChecked(layer[key])
        self.updating = False

    def commit(self, layers, selected=None):
        try:
            self.document.set_text_layers(layers)
            self.sync(selected)
            self.changed.emit()
        except (ValueError, TypeError) as error:
            self.error.emit(str(error))

    def add(self):
        layers = copy.deepcopy(self.document.text_layers)
        layers.append(text_layers.new_layer(self.document.image.size))
        self.commit(layers, len(layers) - 1)

    def remove(self):
        index = self.layers.currentRow()
        if index >= 0:
            layers = copy.deepcopy(self.document.text_layers)
            layers.pop(index)
            self.commit(layers, index)

    def move(self, delta):
        index = self.layers.currentRow()
        target = index + delta
        if index >= 0 and 0 <= target < len(self.document.text_layers):
            layers = copy.deepcopy(self.document.text_layers)
            layers[index], layers[target] = layers[target], layers[index]
            self.commit(layers, target)

    def update_layer(self, *args):
        if self.updating:
            return
        index = self.layers.currentRow()
        if index < 0:
            return
        try:
            layers = copy.deepcopy(self.document.text_layers)
            layers[index].update(
                text=self.text.toPlainText(),
                font=self.font.currentFont().family(),
                color=hex_color(color(self.color.text()), True),
                align=self.align.currentText().lower(),
                basis=self.orientation.currentData(),
                **{key: widget.value() for key, widget in self.fields.items()},
                **{key: widget.isChecked() for key, widget in self.styles.items()},
            )
            self.document.set_text_layers(layers)
            # Do not rebuild the form while typing: keep the caret and selection.
            self.layers.item(index).setText(
                (layers[index]["text"].splitlines() or ["Empty text"])[0][:60]
            )
            self.changed.emit()
        except (ValueError, TypeError) as error:
            self.error.emit(str(error))

    def pick_color(self):
        try:
            initial = QColor(*color(self.color.text()))
        except (TypeError, ValueError):
            initial = QColor("white")
        picked = QColorDialog.getColor(
            initial, self, "Text color", QColorDialog.ColorDialogOption.ShowAlphaChannel
        )
        if picked.isValid():
            self.color.setText(hex_color(picked.getRgb(), True))
            self.update_layer()

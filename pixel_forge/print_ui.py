"""Print setup with a trim/bleed/safe-area preview and chosen-result batch scope."""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .printing import PrintSpec, paint_guides, raster


class PrintSettings(QWidget):
    def __init__(self, settings=None, parent=None):
        super().__init__(parent)
        spec = PrintSpec.from_dict(settings or {})
        self.fields = {}
        form = QFormLayout(self)
        for key, label, low, high in (
            ("width_mm", "Trim width (mm)", 1, 500),
            ("height_mm", "Trim height (mm)", 1, 500),
            ("bleed_mm", "Bleed each edge (mm)", 0, 20),
            ("safe_mm", "Safe inset from trim (mm)", 0, 100),
            ("margin_mm", "Page margin (mm)", 0, 100),
            ("gap_mm", "Card spacing (mm)", 0, 50),
        ):
            field = QDoubleSpinBox()
            field.setRange(low, high)
            field.setDecimals(2)
            field.setValue(getattr(spec, key))
            self.fields[key] = field
            form.addRow(label, field)
        self.dpi = QSpinBox()
        self.dpi.setRange(72, 1200)
        self.dpi.setValue(spec.dpi)
        form.addRow("DPI", self.dpi)
        self.fit = QComboBox()
        self.fit.addItem("Fill bleed area (crop edges)", "cover")
        self.fit.addItem("Fit whole image (transparent margins)", "contain")
        self.fit.setCurrentIndex(self.fit.findData(spec.fit))
        form.addRow("Artwork fit", self.fit)
        self.paper = QComboBox()
        self.paper.addItems(["A4", "Letter", "A3"])
        self.paper.setCurrentText(spec.paper)
        form.addRow("Proof paper", self.paper)
        self.flags = {}
        for key, label in (
            ("smooth", "Smooth artwork scaling"),
            ("landscape", "Landscape proof pages"),
            ("proof_guides", "Include trim / safe-area guides on PDF"),
        ):
            field = QCheckBox(label)
            field.setChecked(getattr(spec, key))
            self.flags[key] = field
            form.addRow(field)

    def spec(self):
        return PrintSpec(
            **{key: widget.value() for key, widget in self.fields.items()},
            dpi=self.dpi.value(),
            fit=self.fit.currentData(),
            paper=self.paper.currentText(),
            **{key: widget.isChecked() for key, widget in self.flags.items()},
        )


class PrintExportDialog(QDialog):
    def __init__(self, asset, settings=None, parent=None, *, max_mp=128):
        super().__init__(parent)
        self.setWindowTitle("Print-ready export")
        self.resize(850, 720)
        self.asset, self.max_mp = asset, max_mp
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        self.settings = PrintSettings(settings)
        row.addWidget(self.settings)
        preview_column = QVBoxLayout()
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumSize(300, 360)
        preview_column.addWidget(self.preview, 1)
        legend = QLabel(
            "Preview of selected variant\nCyan: trim - Gold: safe area\nOutside trim: bleed\nPNG exports omit guides."
        )
        legend.setWordWrap(True)
        preview_column.addWidget(legend)
        row.addLayout(preview_column, 1)
        layout.addLayout(row, 1)
        form = QFormLayout()
        self.scope = QComboBox()
        self.scope.addItem("Selected variant", "selected")
        self.scope.addItem("Chosen results for checked images", "checked")
        form.addRow("Images", self.scope)
        self.format = QComboBox()
        self.format.addItem("PNG with DPI metadata", "png")
        self.format.addItem("PDF proof sheet with crop marks", "pdf")
        form.addRow("Format", self.format)
        layout.addLayout(form)
        self.info = QLabel()
        self.info.setWordWrap(True)
        layout.addWidget(self.info)
        layout.addWidget(
            QLabel(
                "Use 100% / actual size when printing a proof. Fonts use installed system fonts."
            )
        )
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(120)
        self.timer.timeout.connect(self.refresh)
        for widget in self.findChildren(QDoubleSpinBox) + self.findChildren(QSpinBox):
            widget.valueChanged.connect(lambda *_: self.timer.start())
        for widget in self.findChildren(QComboBox):
            widget.currentIndexChanged.connect(lambda *_: self.timer.start())
        for widget in self.findChildren(QCheckBox):
            widget.toggled.connect(lambda *_: self.timer.start())
        self.refresh()

    def refresh(self):
        from .editing import check_size

        try:
            spec = self.settings.spec()
            check_size(spec.pixels, self.max_mp)
            width, height = spec.outer_mm
            ratio = min(340 / width, 420 / height)
            size = (max(1, round(width * ratio)), max(1, round(height * ratio)))
            image = raster(self.asset, spec, size=size)
            painter = QPainter(image)
            try:
                painter.scale(image.width() / width, image.height() / height)
                paint_guides(painter, spec, ratio)
            finally:
                painter.end()
            self.preview.setPixmap(QPixmap.fromImage(image))
            self.info.setText(
                f"Trim: {spec.width_mm:g} × {spec.height_mm:g} mm. "
                f"Including bleed: {width:g} × {height:g} mm. "
                f"PNG: {spec.pixels[0]} × {spec.pixels[1]} pixels at {spec.dpi} DPI."
            )
            if self.format.currentData() == "pdf":
                cols, rows = spec.grid()
                self.info.setText(
                    self.info.text() + f" Proof sheet: {cols} columns × {rows} rows per page."
                )
            self.buttons.button(QDialogButtonBox.StandardButton.Save).setEnabled(True)
        except (ValueError, OSError) as error:
            self.info.setText(str(error))
            self.buttons.button(QDialogButtonBox.StandardButton.Save).setEnabled(False)

    def accept(self):
        self.refresh()
        if self.buttons.button(QDialogButtonBox.StandardButton.Save).isEnabled():
            super().accept()

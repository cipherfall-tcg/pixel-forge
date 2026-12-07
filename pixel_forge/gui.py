"""Native desktop workspace. Copyright (C) 2026 Cipherfall; AGPL-3.0-or-later."""

import json
import shutil
import sys
import uuid
from collections import deque
from pathlib import Path

from PySide6.QtCore import QProcess, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QBrush,
    QColor,
    QFont,
    QImage,
    QImageReader,
    QKeySequence,
    QPainter,
    QPixmap,
    QTransform,
)
from PySide6.QtSvgWidgets import QGraphicsSvgItem
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGraphicsScene,
    QGraphicsView,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLayout,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSplitter,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from .methods import METHODS, dimensions, extension, parameters
from .model import Comparison, Node, Session, Workspace, unique_path
from .pixel_svg import decode as decode_pixel_svg
from .runtime import worker_command
from .theme import ACCENT, BACKGROUND, MUTED, TEXT
from .widgets import AnimatedProgressBar
from .workspace_editing import EditingProjectMixin
from .workspace_printing import PrintMixin
from .workspace_recipes import RecipeMixin


class ImageView(QGraphicsView):
    moved = Signal(object)
    loaded = Signal(object)

    def __init__(self, empty_title="Artwork preview", empty_hint="Add images in the Files panel"):
        super().__init__()
        self.empty_title = empty_title
        self.empty_hint = empty_hint
        self.setScene(QGraphicsScene(self))
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.width_pixels = 1
        self.scrollbars_connected = False
        self.setBackgroundBrush(QColor("#181d25"))
        self.setMinimumSize(180, 180)

    def load(self, node):
        self.scene().clear()
        if node.path.suffix.lower() == ".svg":
            pixels = decode_pixel_svg(node.path.read_bytes())
            if pixels is not None:
                pixels = pixels.convert("RGBA")
                image = QImage(
                    pixels.tobytes(), pixels.width, pixels.height, QImage.Format.Format_RGBA8888
                ).copy()
                item = self.scene().addPixmap(QPixmap.fromImage(image))
            else:
                item = QGraphicsSvgItem(str(node.path))
        else:
            reader = QImageReader(str(node.path))
            reader.setAutoTransform(True)
            item = self.scene().addPixmap(QPixmap.fromImage(reader.read()))
        if isinstance(item, QGraphicsSvgItem):
            self.scene().addItem(item)
        bounds = item.boundingRect()
        if bounds.width() <= 0:
            return
        self.width_pixels = node.size[0]
        item.setScale(1000 / bounds.width())
        self.scene().setSceneRect(QRectF(0, 0, 1000, bounds.height() * 1000 / bounds.width()))
        self.fit()
        self.loaded.emit(node)

    def clear_message(self, title, hint=""):
        self.scene().clear()
        self.empty_title, self.empty_hint = title, hint
        self.viewport().update()

    def fit(self):
        self.fitInView(self.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def native(self):
        self.setTransform(QTransform.fromScale(self.width_pixels / 1000, self.width_pixels / 1000))
        self.moved.emit(self)

    def wheelEvent(self, event):
        factor = 1.25 if event.angleDelta().y() > 0 else 0.8
        if 0.005 < self.transform().m11() * factor < 1000:
            self.scale(factor, factor)
            self.moved.emit(self)
        event.accept()

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        if event.buttons():
            self.moved.emit(self)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.scene().items():
            return
        painter = QPainter(self.viewport())
        painter.fillRect(self.viewport().rect(), QColor(BACKGROUND))
        center = self.viewport().rect().center()
        painter.setPen(QColor("#146577"))
        painter.setBrush(QColor("#0b3546"))
        painter.drawRoundedRect(QRectF(center.x() - 23, center.y() - 68, 46, 46), 10, 10)
        painter.setPen(QColor(ACCENT))
        painter.drawText(
            QRectF(center.x() - 23, center.y() - 68, 46, 46),
            Qt.AlignmentFlag.AlignCenter,
            "✓" if self.empty_title == "Complete!" else "◇",
        )
        font = QFont(self.font())
        font.setPointSize(13)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor(TEXT))
        painter.drawText(
            QRectF(8, center.y() - 8, self.viewport().width() - 16, 28),
            Qt.AlignmentFlag.AlignCenter,
            self.empty_title,
        )
        font.setPointSize(10)
        font.setWeight(QFont.Weight.Normal)
        painter.setFont(font)
        painter.setPen(QColor(MUTED))
        painter.drawText(
            QRectF(8, center.y() + 23, self.viewport().width() - 16, 38),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
            self.empty_hint,
        )
        painter.end()

    def background(self, name):
        if name == "Checkerboard":
            pixmap = QPixmap(24, 24)
            pixmap.fill(QColor("#666666"))
            painter = QPainter(pixmap)
            painter.fillRect(0, 0, 12, 12, QColor("#aaaaaa"))
            painter.fillRect(12, 12, 12, 12, QColor("#aaaaaa"))
            painter.end()
            self.setBackgroundBrush(QBrush(pixmap))
        else:
            self.setBackgroundBrush(
                QColor({"Black": "#000000", "White": "#ffffff", "Gray": "#888888"}[name])
            )


class FileDropButton(QPushButton):
    files_added = Signal(list)

    def __init__(self):
        super().__init__("＋ Add images\nDrop files here")
        self.setObjectName("fileDropZone")
        self.setAcceptDrops(True)
        self.setToolTip("Load PNG, JPEG or SVG files here; comparison panes are for viewing")

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() and any(u.isLocalFile() for u in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.files_added.emit(paths)
            event.acceptProposedAction()


class Window(PrintMixin, RecipeMixin, EditingProjectMixin, QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"Cipherfall Pixel Forge {__version__}[*]")
        self.resize(1440, 940)
        self.setAcceptDrops(False)
        self.project_init()
        self.workspace = Workspace()
        self.workspaces = {}
        self.file_items = {}
        self.queue = deque()
        self.process = None
        self.current = None
        self.syncing = False
        self.tree_items = {}
        self.jobs_total = 0
        self.jobs_done = 0
        self._build()
        from .update_ui import UpdateController

        self.updates = UpdateController(self)
        app = QApplication.instance()
        if app.platformName() != "offscreen" and app.primaryScreen():
            bounds = app.primaryScreen().availableGeometry()
            self.resize(min(1440, bounds.width() - 40), min(940, bounds.height() - 60))

    @property
    def temp(self):
        return self.workspace.temp

    @temp.setter
    def temp(self, value):
        self.workspace.temp = value

    @property
    def session(self):
        return self.workspace.session

    @session.setter
    def session(self, value):
        self.workspace.session = value

    @property
    def comparison(self):
        return self.workspace.comparison

    @comparison.setter
    def comparison(self, value):
        self.workspace.comparison = value

    @property
    def swapped(self):
        return self.workspace.swapped

    @swapped.setter
    def swapped(self, value):
        self.workspace.swapped = value

    @property
    def comparison_baseline(self):
        return self.workspace.comparison_baseline

    @comparison_baseline.setter
    def comparison_baseline(self, value):
        self.workspace.comparison_baseline = value

    @property
    def round_results(self):
        return self.workspace.round_results

    @round_results.setter
    def round_results(self, value):
        self.workspace.round_results = value

    @property
    def round_input(self):
        return self.workspace.round_input

    @round_input.setter
    def round_input(self, value):
        self.workspace.round_input = value

    @property
    def failed(self):
        return self.workspace.failed

    @failed.setter
    def failed(self, value):
        self.workspace.failed = value

    @property
    def exported(self):
        return self.workspace.exported

    @exported.setter
    def exported(self, value):
        self.workspace.exported = value

    def _build(self):
        from .theme import VariantDelegate, apply, logo

        apply(self)

        def label(text, role=None, name=None):
            widget = QLabel(text)
            if role:
                widget.setProperty("role", role)
            if name:
                widget.setObjectName(name)
            widget.setTextFormat(Qt.TextFormat.PlainText)
            return widget

        def button(text, callback, tone=None):
            widget = QPushButton(text)
            widget.clicked.connect(callback)
            if tone:
                widget.setProperty("tone", tone)
            return widget

        self.command_actions = {}
        self.menus = {
            name: self.menuBar().addMenu(name)
            for name in ("File", "Edit", "View", "Process", "Compare", "Help")
        }
        self.help_menu = self.menus["Help"]

        def command(menu, key, text, callback, shortcut=None):
            action = QAction(text, self)
            if shortcut:
                action.setShortcut(shortcut)
            action.triggered.connect(callback)
            self.menus[menu].addAction(action)
            self.command_actions[key] = action
            return action

        open_action = command(
            "File", "open", "Open images…", self.open_dialog, QKeySequence.StandardKey.Open
        )
        self.menus["File"].addSeparator()
        export_action = command(
            "File", "export", "Export selected image…", self.save_image, "Ctrl+E"
        )
        command("File", "png", "Export selected as PNG…", self.export_png, "Ctrl+Shift+E")
        command("File", "shortlist_export", "Export shortlist…", self.export_shortlist)
        batch_exports = self.menus["File"].addMenu("Batch export")
        for key, title, callback in [
            ("batch_export", "Export chosen results for checked files…", self.save_chosen_outputs),
            (
                "batch_shortlists",
                "Export shortlists for checked files…",
                self.export_batch_shortlists,
            ),
        ]:
            action = QAction(title, self)
            action.triggered.connect(callback)
            batch_exports.addAction(action)
            self.command_actions[key] = action
        self.menus["File"].addSeparator()
        command("File", "close", "Close image", self.remove_file, QKeySequence.StandardKey.Close)
        command("File", "close_all", "Close all images", self.clear_files)
        self.menus["File"].addSeparator()
        command("File", "quit", "Quit Pixel Forge", self.close, QKeySequence.StandardKey.Quit)
        command("Edit", "undo", "Undo comparison", self.undo, QKeySequence.StandardKey.Undo)
        self.menus["Edit"].addSeparator()
        command("Edit", "recipe", "Copy processing recipe", self.copy_recipe, "Ctrl+Shift+C")
        command("Edit", "shortlist", "Add to shortlist", self.toggle_shortlist)
        fit_action = command("View", "fit", "Fit to window", self.fit_views, "Ctrl+0")
        actual_action = command("View", "actual", "Actual size (100%)", self.native_views, "Ctrl+1")
        command(
            "Process",
            "generate",
            "Generate effects for current image",
            self.generate,
            "Ctrl+Return",
        )
        command("Process", "batch", "Generate effects for checked images", self.generate_batch)
        self.menus["Process"].addSeparator()
        command("Process", "use_input", "Use selected as next input", self.use_input)
        command("Process", "retry", "Retry failed effects", self.retry)
        command("Process", "cancel", "Cancel processing", self.cancel)
        for key, title, callback, shortcut in [
            ("prefer_a", "Prefer A", lambda: self.choose("a"), "A"),
            ("prefer_b", "Prefer B", lambda: self.choose("b"), "B"),
            ("tie", "Tie", lambda: self.choose("tie"), "T"),
            ("skip", "Skip", lambda: self.choose("skip"), "S"),
            ("swap", "Swap A/B", self.swap, None),
        ]:
            command("Compare", key, title, callback, shortcut)
        self.menus["Compare"].addSeparator()
        command("Compare", "original", "Compare with original", self.compare_original)
        command("Compare", "previous", "Compare with previous step", self.compare_previous)
        self.menus["Compare"].addSeparator()
        self.blind = command("Compare", "blind", "Hide method labels", self.show_pair)
        self.blind.setCheckable(True)
        command("Help", "about", "About Pixel Forge", self.about)
        for menu in self.menus.values():
            menu.aboutToShow.connect(self.update_commands)

        toolbar = self.addToolBar("Main toolbar")
        toolbar.setMovable(False)
        toolbar.setFloatable(False)
        mark = QLabel()
        mark.setPixmap(logo().pixmap(26, 26))
        toolbar.addWidget(mark)
        toolbar.addWidget(label("PIXEL FORGE", name="brand"))
        toolbar.addSeparator()
        toolbar.addAction(open_action)
        toolbar.widgetForAction(open_action).setObjectName("openImageButton")
        toolbar.addAction(export_action)
        toolbar.addSeparator()
        toolbar.addAction(fit_action)
        toolbar.addAction(actual_action)
        self.background = QComboBox()
        self.background.setToolTip("Preview background — does not change exported images")
        self.background.addItems(["Black", "White", "Gray", "Checkerboard"])
        self.background.currentTextChanged.connect(self.change_background)

        splitter = QSplitter()
        splitter.setObjectName("workspace")
        splitter.setChildrenCollapsible(False)
        self.setCentralWidget(splitter)
        left = QWidget()
        left.setObjectName("sidebar")
        left.setMinimumWidth(240)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(16, 20, 12, 16)
        left_layout.setSpacing(10)
        left_layout.addWidget(label("FILES", "eyebrow"))
        self.drop_zone = FileDropButton()
        self.drop_zone.clicked.connect(self.open_dialog)
        self.drop_zone.files_added.connect(self.load_images)
        left_layout.addWidget(self.drop_zone)
        self.files = QListWidget()
        self.files.setObjectName("fileBrowser")
        self.files.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.files.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.files.setIconSize(QSize(36, 36))
        self.files.setMinimumHeight(90)
        self.files.setMaximumHeight(220)
        self.files.currentItemChanged.connect(self.select_file)
        self.files.itemChanged.connect(self.update_batch_controls)
        left_layout.addWidget(self.files, 1)
        file_actions = QHBoxLayout()
        self.remove_button = button("Close image", self.remove_file, "quiet")
        self.clear_button = button("Close all", self.clear_files, "quiet")
        file_actions.addWidget(self.remove_button)
        file_actions.addWidget(self.clear_button)
        left_layout.addLayout(file_actions)
        left_layout.addWidget(label("SESSION", "eyebrow"))
        left_layout.addWidget(label("History", "heading"))
        hint = label("Return to any earlier result", "muted")
        hint.setWordWrap(True)
        left_layout.addWidget(hint)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(14)
        self.tree.setUniformRowHeights(True)
        self.tree.currentItemChanged.connect(self.select_tree)
        left_layout.addWidget(self.tree, 1)
        left_layout.addWidget(label("SELECTED RESULT", "eyebrow"))
        self.details = label(
            "Your image and processing details will appear here.", name="inspector"
        )
        self.details.setWordWrap(True)
        self.details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        left_layout.addWidget(self.details)
        splitter.addWidget(left)

        middle = QWidget()
        middle.setObjectName("workspace")
        middle_layout = QVBoxLayout(middle)
        middle_layout.setContentsMargins(18, 20, 18, 16)
        middle_layout.setSpacing(12)
        middle_layout.addWidget(label("WORKSPACE", "eyebrow"))
        title_row = QHBoxLayout()
        title_row.addWidget(label("Compare & refine", "heading"))
        title_row.addStretch()
        title_row.addWidget(label("Background", "muted"))
        title_row.addWidget(self.background)
        middle_layout.addLayout(title_row)
        self.input_label = label("Add images in the Files panel to begin", name="inputName")
        self.input_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        middle_layout.addWidget(self.input_label)
        self.breadcrumb_widget = QWidget()
        self.breadcrumbs = QHBoxLayout(self.breadcrumb_widget)
        self.breadcrumbs.setContentsMargins(0, 0, 0, 0)
        self.breadcrumbs.setSpacing(4)
        self.breadcrumbs.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        self.breadcrumb_scroll = QScrollArea()
        self.breadcrumb_scroll.setWidgetResizable(True)
        self.breadcrumb_scroll.setFixedHeight(62)
        self.breadcrumb_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.breadcrumb_scroll.setWidget(self.breadcrumb_widget)
        middle_layout.addWidget(self.breadcrumb_scroll)
        self.pair_split = QSplitter()
        self.pair_split.setChildrenCollapsible(False)
        self.views = [
            ImageView("Your original artwork", "Add images in the Files panel on the left"),
            ImageView("Effect comparison", "Generate effects to begin your review"),
        ]
        self.view_labels = []
        self.view_meta = []
        self.prefer_buttons = []
        for index, view in enumerate(self.views):
            panel = QWidget()
            panel.setObjectName("previewCard")
            panel.setProperty("side", "a" if index == 0 else "b")
            layout = QVBoxLayout(panel)
            layout.setContentsMargins(10, 10, 10, 10)
            layout.setSpacing(10)
            header = QHBoxLayout()
            header.setSpacing(8)
            badge = label("A" if index == 0 else "B", name="badgeA" if index == 0 else "badgeB")
            header.addWidget(badge)
            name = label("Current input" if index == 0 else "Selected variant", "paneTitle")
            name.setMinimumWidth(0)
            name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            self.view_labels.append(name)
            header.addWidget(name, 1)
            meta = label("", "paneMeta")
            self.view_meta.append(meta)
            header.addWidget(meta)
            layout.addLayout(header)
            layout.addWidget(view, 1)
            prefer = button(
                "Prefer A  [A]" if index == 0 else "Prefer B  [B]",
                lambda checked=False, i=index: self.choose("a" if i == 0 else "b"),
                "choice",
            )
            prefer.setProperty("side", "a" if index == 0 else "b")
            self.prefer_buttons.append(prefer)
            layout.addWidget(prefer, 0, Qt.AlignmentFlag.AlignHCenter)
            self.pair_split.addWidget(panel)
            view.moved.connect(self.sync_views)
            view.loaded.connect(
                lambda node, i=index: self.view_meta[i].setText(
                    f"{node.size[0]} × {node.size[1]} · {node.path.suffix[1:].upper()}"
                )
            )
        middle_layout.addWidget(self.pair_split, 5)

        controls = QHBoxLayout()
        controls.setSpacing(7)
        for index, (text, action) in enumerate(
            [
                ("Tie  [T]", lambda: self.choose("tie")),
                ("Skip  [S]", lambda: self.choose("skip")),
                ("Undo", self.undo),
                ("Swap A/B", self.swap),
            ]
        ):
            item = button(text, action, "quiet")
            if index == 2:
                item.setToolTip("Undo comparison · Ctrl+Z")
            controls.addWidget(item)
        middle_layout.addLayout(controls)
        self.compare_label = label("Generate effects, then choose Prefer A or Prefer B.", "muted")
        middle_layout.addWidget(self.compare_label)
        variants_header = QHBoxLayout()
        variants_header.addWidget(label("Variants", "section"))
        self.candidate_count = label("0", name="versionCount")
        variants_header.addWidget(self.candidate_count)
        variants_header.addStretch()
        self.shortlist_only = QCheckBox("Shortlist only")
        self.shortlist_only.toggled.connect(self.refresh_candidates)
        variants_header.addWidget(self.shortlist_only)
        middle_layout.addLayout(variants_header)
        self.candidates = QListWidget()
        self.candidates.setViewMode(QListWidget.ViewMode.IconMode)
        self.candidates.setIconSize(QSize(132, 122))
        self.candidates.setGridSize(QSize(164, 184))
        self.candidates.setItemDelegate(VariantDelegate(self.candidates))
        self.candidates.setMouseTracking(True)
        self.candidates.setWordWrap(True)
        self.candidates.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.candidates.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.candidates.currentItemChanged.connect(self.select_candidate)
        middle_layout.addWidget(self.candidates, 3)
        selection_actions = QHBoxLayout()
        selection_actions.addWidget(label("Selected variant", "muted"))
        self.use_input_button = button("Use as next input", self.use_input)
        self.use_input_button.setToolTip("Start the next effect chain from this variant")
        selection_actions.addWidget(self.use_input_button)
        self.favorite_button = button("Add to shortlist", self.toggle_shortlist, "quiet")
        selection_actions.addWidget(self.favorite_button)
        selection_actions.addStretch()
        middle_layout.addLayout(selection_actions)
        splitter.addWidget(middle)

        right = QWidget()
        right.setObjectName("processPanel")
        right.setMinimumWidth(330)
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(16, 20, 16, 14)
        right_layout.setSpacing(7)
        right_layout.addWidget(label("PROCESS", "eyebrow"))
        right_layout.addWidget(label("Effects", "section"))
        config = QWidget()
        config_layout = QVBoxLayout(config)
        config_layout.setContentsMargins(0, 0, 0, 0)
        config_layout.setSpacing(10)
        settings = QGroupBox("Effect settings")
        settings.setObjectName("outputSettings")
        form = QFormLayout(settings)
        self.factor = QDoubleSpinBox()
        self.factor.setRange(0.1, 16)
        self.factor.setValue(4)
        self.factor.setSingleStep(0.5)
        form.addRow("Scale factor", self.factor)
        self.factor.valueChanged.connect(self.update_estimates)
        config_layout.addWidget(settings)

        effects = QGroupBox("Effects")
        effect_layout = QVBoxLayout(effects)
        effect_layout.setSpacing(2)
        toggles = QHBoxLayout()
        toggles.addWidget(label("Apply to current input", "muted"), 1)
        toggles.addWidget(button("All", lambda: self.set_effects(True), "quiet"))
        toggles.addWidget(button("None", lambda: self.set_effects(False), "quiet"))
        effect_layout.addLayout(toggles)
        self.method_checks = {}
        for heading, methods in [
            ("VECTOR", ["pixelpure", "smooth", "depixelization"]),
            ("SCALING", ["scale", "nearest_neighbor", "bicubic", "lanczos"]),
            ("PIXEL ART", ["scale2x", "scale4x", "hq2x", "hq4x", "xbrz"]),
        ]:
            accent = {"VECTOR": "cyan", "SCALING": "magenta", "PIXEL ART": "gold"}[heading]
            group_label = label(heading, "eyebrow")
            group_label.setProperty("accent", accent)
            group_label.setContentsMargins(0, 9, 0, 3)
            effect_layout.addWidget(group_label)
            for method_id in methods:
                method = next(m for m in METHODS if m.id == method_id)
                checkbox = QCheckBox(method.label)
                checkbox.setProperty("accent", accent)
                checkbox.setChecked(True)
                self.method_checks[method.id] = checkbox
                effect_layout.addWidget(checkbox)
        config_layout.addWidget(effects)
        advanced_button = QToolButton()
        advanced_button.setText("Advanced settings")
        advanced_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        advanced_button.setArrowType(Qt.ArrowType.RightArrow)
        advanced_button.setCheckable(True)
        advanced_button.setProperty("tone", "quiet")
        advanced = QWidget()
        advanced_form = QFormLayout(advanced)
        advanced_form.setContentsMargins(0, 3, 0, 3)
        self.limit = QSlider(Qt.Orientation.Horizontal)
        self.limit.setObjectName("megapixelLimit")
        self.limit.setRange(1, 128)
        self.limit.setValue(16)
        self.limit.setPageStep(8)
        self.limit.setAccessibleName("Maximum output megapixels")
        self.limit.setToolTip("Maximum output size: 1–128 megapixels. Arrow keys adjust by 1 MP.")
        self.limit_value = label("16 MP")
        self.limit_value.setMinimumWidth(58)
        self.limit_value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.limit.valueChanged.connect(lambda value: self.limit_value.setText(f"{value} MP"))
        limit_row = QWidget()
        limit_layout = QHBoxLayout(limit_row)
        limit_layout.setContentsMargins(0, 0, 0, 0)
        limit_layout.addWidget(self.limit, 1)
        limit_layout.addWidget(self.limit_value)
        advanced_form.addRow("Limit (MP)", limit_row)
        self.preset = QComboBox()
        self.preset.addItems(["detail", "soft"])
        advanced_form.addRow("Trace preset", self.preset)
        self.optimize = QCheckBox("Optimize depixelization")
        advanced_form.addRow(self.optimize)
        advanced.setVisible(False)
        advanced_button.toggled.connect(advanced.setVisible)
        advanced_button.toggled.connect(
            lambda checked: advanced_button.setArrowType(
                Qt.ArrowType.DownArrow if checked else Qt.ArrowType.RightArrow
            )
        )
        config_layout.addWidget(advanced_button)
        config_layout.addWidget(advanced)
        config_layout.addStretch()
        config_scroll = QScrollArea()
        config_scroll.setWidgetResizable(True)
        config_scroll.setWidget(config)
        right_layout.addWidget(config_scroll, 1)

        self.generate_button = button("Generate effects", self.generate, "primary")
        right_layout.addWidget(self.generate_button)
        self.batch_button = button("Generate for selected files (0)", self.generate_batch)
        self.batch_button.setObjectName("batchGenerate")
        self.batch_button.setEnabled(False)
        right_layout.addWidget(self.batch_button)
        self.progress = AnimatedProgressBar()
        self.progress.setValue(0)
        right_layout.addWidget(self.progress)
        self.cancel_button = button("Cancel processing", self.cancel, "quiet")
        self.cancel_button.setEnabled(False)
        right_layout.addWidget(self.cancel_button)
        right_layout.addSpacing(2)
        right_layout.addWidget(label("EXPORT", "eyebrow"))
        self.choose_output_button = button("Set as batch export result", self.choose_output)
        self.choose_output_button.setObjectName("chooseOutput")
        self.choose_output_button.setToolTip("Remember the selected variant for batch export")
        right_layout.addWidget(self.choose_output_button)
        self.save_button = QToolButton()
        self.save_button.setObjectName("saveButton")
        self.save_button.setDefaultAction(export_action)
        self.save_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.save_button.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.save_button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        save_menu = QMenu(self.save_button)
        for key in ("export", "png", "shortlist_export"):
            save_menu.addAction(self.command_actions[key])
        save_menu.addSeparator()
        save_menu.addMenu(batch_exports)
        self.save_button.setMenu(save_menu)
        right_layout.addWidget(self.save_button)
        self.status = label(
            "Local processing. Session history clears when you close.", name="status"
        )
        self.status.setWordWrap(True)
        right_layout.addWidget(self.status)
        splitter.addWidget(right)
        splitter.setSizes([220, 920, 300])
        self.install_edit_commands()
        self.install_recipe_commands()
        self.install_print_commands()
        toolbar.insertAction(fit_action, self.command_actions["edit_image"])
        self.change_background("Black")
        self.update_batch_controls()

    def about(self):
        QMessageBox.about(
            self,
            "About Pixel Forge",
            f"Pixel Forge {__version__}\nCipherfall artwork conversion and comparison studio.\n"
            "AGPL-3.0-or-later · Copyright 2026 Cipherfall",
        )

    def update_commands(self):
        if not hasattr(self, "generate_button"):
            return
        selected = self.session.selected in self.session.nodes
        busy = bool(self.process or self.queue)
        for key in ("export", "png", "recipe", "shortlist", "use_input", "original"):
            self.command_actions[key].setEnabled(selected)
        self.command_actions["previous"].setEnabled(
            selected and bool(self.session.nodes[self.session.selected].parent)
        )
        for key, widget in (
            ("generate", self.generate_button),
            ("batch", self.batch_button),
            ("cancel", self.cancel_button),
            ("close", self.remove_button),
            ("close_all", self.clear_button),
        ):
            self.command_actions[key].setEnabled(widget.isEnabled())
        for key in ("batch_export", "batch_shortlists"):
            self.command_actions[key].setEnabled(bool(self.selected_workspaces()) and not busy)
        self.command_actions["shortlist_export"].setEnabled(bool(self.session.shortlist))
        self.command_actions["retry"].setEnabled(bool(self.failed) and not busy)
        self.command_actions["undo"].setEnabled(bool(self.comparison and self.comparison.history))
        for key in ("tie", "skip", "swap"):
            self.command_actions[key].setEnabled(selected)
        for key, button in zip(("prefer_a", "prefer_b"), self.prefer_buttons):
            self.command_actions[key].setEnabled(button.isEnabled())
        shortlisted = self.session.selected in self.session.shortlist
        text = "Remove from shortlist" if shortlisted else "Add to shortlist"
        self.command_actions["shortlist"].setText(text)
        self.favorite_button.setText(text)
        self.favorite_button.setEnabled(selected)
        self.use_input_button.setEnabled(selected)
        self.choose_output_button.setEnabled(selected)
        if "edit_image" in self.command_actions:
            self.command_actions["edit_image"].setEnabled(selected and not busy)
            self.command_actions["edit_batch"].setEnabled(
                bool(self.selected_workspaces()) and selected and not busy
            )
        if "save_recipe" in self.command_actions:
            self.command_actions["save_recipe"].setEnabled(
                selected and bool(self.session.nodes[self.session.selected].parent) and not busy
            )
            self.command_actions["run_recipe"].setEnabled(
                self.session.input in self.session.nodes and not busy
            )
            self.command_actions["batch_recipe"].setEnabled(
                bool(self.selected_workspaces()) and not busy
            )
        if "print_export" in self.command_actions:
            self.command_actions["print_export"].setEnabled(selected and not busy)

    def set_effects(self, checked):
        for checkbox in self.method_checks.values():
            checkbox.setChecked(checked)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        files = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if files:
            self.load_images(files)
            event.acceptProposedAction()

    def open_dialog(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Add images",
            "",
            "Images (*.png *.jpg *.jpeg *.svg *.PNG *.JPG *.JPEG *.SVG)",
        )
        self.load_images(paths)

    def load_image(self, path):
        """Compatibility entry point: add one file without replacing other documents."""
        self.load_images([path])

    def load_images(self, paths):
        if len(paths) == 1 and Path(paths[0]).suffix.lower() == ".pixelforge":
            self.open_project_path(paths[0])
            return
        added = []
        errors = []
        for path in paths:
            source = Path(path)
            if source.suffix.lower() not in (".png", ".jpg", ".jpeg", ".svg"):
                errors.append(f"{source.name}: supported inputs are PNG, JPEG, generated SVG")
                continue
            workspace = Workspace(source=source.resolve())
            folder = Path(workspace.temp.name) / "original"
            folder.mkdir()
            target = folder / source.name
            try:
                shutil.copyfile(source, target)
            except OSError as exc:
                workspace.temp.cleanup()
                errors.append(f"{source.name}: {exc}")
                continue
            self.workspaces[workspace.id] = workspace
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, workspace.id)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked)
            self.file_items[workspace.id] = item
            self.files.blockSignals(True)
            self.files.addItem(item)
            self.files.blockSignals(False)
            self.update_file(workspace)
            added.append(workspace)
            self.enqueue(
                dict(
                    kind="inspect",
                    source=str(target),
                    preview=str(Path(workspace.temp.name) / "thumbnail.png"),
                ),
                dict(kind="import", workspace=workspace.id),
            )
        if added:
            self.activate_workspace(added[0].id)
        self.update_batch_controls()
        if errors:
            QMessageBox.information(self, "Files not added", "\n".join(errors))

    def selected_workspaces(self):
        return [
            ws
            for key, ws in self.workspaces.items()
            if self.file_items[key].checkState() == Qt.CheckState.Checked
        ]

    def update_batch_controls(self, *args):
        count = len(self.selected_workspaces())
        self.batch_button.setText(f"Generate for checked images ({count})")
        busy = bool(self.process or self.queue)
        self.batch_button.setEnabled(bool(count) and not busy)
        self.generate_button.setEnabled(bool(self.session.input) and not busy)
        self.cancel_button.setEnabled(busy)
        if not self.session.input:
            for button in self.prefer_buttons:
                button.setEnabled(False)
        self.remove_button.setEnabled(
            self.workspace.id in self.workspaces and not self.workspace_busy(self.workspace.id)
        )
        self.clear_button.setEnabled(bool(self.workspaces) and not busy)
        self.update_commands()

    def update_file(self, workspace):
        self.mark_project_dirty()
        from PySide6.QtGui import QIcon

        item = self.file_items.get(workspace.id)
        if item is None:
            return
        name = workspace.source.name
        chosen = " · ✓" if workspace.chosen else ""
        item.setText(f"{name}\n{workspace.status}{chosen}")
        output = workspace.session.nodes.get(workspace.chosen)
        item.setToolTip(
            str(workspace.source)
            + "\n"
            + workspace.status
            + ("\nChosen output: " + output.path.name if output else "")
        )
        if workspace.session.nodes:
            node = next(iter(workspace.session.nodes.values()))
            if node.preview:
                item.setIcon(QIcon(str(node.preview)))

    def select_file(self, current, previous):
        if current:
            self.activate_workspace(current.data(Qt.ItemDataRole.UserRole))

    def activate_workspace(self, workspace_id):
        workspace = self.workspaces.get(workspace_id)
        if workspace is None or workspace is self.workspace:
            return
        self.workspace.view_state = [
            (QTransform(v.transform()), v.mapToScene(v.viewport().rect().center()))
            for v in self.views
        ]
        self.workspace.shortlist_only = self.shortlist_only.isChecked()
        if self.workspace.source is None:
            self.workspace.temp.cleanup()
        self.workspace = workspace
        self.files.blockSignals(True)
        self.files.setCurrentItem(self.file_items[workspace_id])
        self.files.blockSignals(False)
        self.shortlist_only.blockSignals(True)
        self.shortlist_only.setChecked(workspace.shortlist_only)
        self.shortlist_only.blockSignals(False)
        self.rebuild_workspace()
        self.syncing = True
        for view, (transform, center) in zip(self.views, workspace.view_state):
            view.setTransform(transform)
            view.centerOn(center)
        self.syncing = False
        self.status.setText(workspace.source.name + ": " + workspace.status)
        self.update_batch_controls()

    def rebuild_workspace(self):
        self.tree.blockSignals(True)
        self.tree.clear()
        self.tree_items = {}
        for node in self.session.nodes.values():
            self.add_tree_node(node)
        self.tree.setCurrentItem(self.tree_items.get(self.session.selected))
        self.tree.blockSignals(False)
        self.update_input()
        self.refresh_candidates()
        self.choose_output_button.setText("Choose as output")
        if self.comparison:
            self.show_pair()
        elif self.session.selected:
            self.select_node(self.session.selected)
            self.compare_label.setText("Generate effects, then choose Prefer A or Prefer B.")
        else:
            for i, view in enumerate(self.views):
                view.scene().clear()
                view.viewport().update()
                self.view_labels[i].setText("Current input" if i == 0 else "Selected variant")
                self.view_meta[i].clear()
            self.details.setText("Your image and processing details will appear here.")
            self.compare_label.setText("Add images to begin.")

    def workspace_busy(self, workspace_id):
        contexts = [context for _, context in self.queue]
        if self.current:
            contexts.append(self.current[1])
        return any(
            c["workspace"] == workspace_id or workspace_id in c.get("dependent_workspaces", [])
            for c in contexts
        )

    def remove_file(self):
        self.remove_workspaces([self.workspace.id])

    def clear_files(self):
        self.remove_workspaces(list(self.workspaces))

    def remove_workspaces(self, ids):
        items = [self.workspaces[key] for key in ids if key in self.workspaces]
        if any(self.workspace_busy(ws.id) for ws in items):
            self.status.setText(
                "Finish or cancel pending work for these files before removing them."
            )
            return
        if not items:
            return
        if any(len(ws.session.nodes) > 1 for ws in items):
            if (
                QMessageBox.question(
                    self,
                    "Discard generated work?",
                    "Removing these files discards their temporary histories and choices. Save outputs first.",
                )
                != QMessageBox.StandardButton.Yes
            ):
                return
        active_removed = self.workspace in items
        self.files.blockSignals(True)
        for ws in items:
            item = self.file_items.pop(ws.id)
            self.files.takeItem(self.files.row(item))
            del self.workspaces[ws.id]
            ws.temp.cleanup()
        self.files.blockSignals(False)
        if active_removed:
            self.workspace = Workspace()
            if self.workspaces:
                self.activate_workspace(next(iter(self.workspaces)))
            else:
                self.rebuild_workspace()
        self.update_batch_controls()

    def enqueue(self, request, context):
        context.setdefault("workspace", self.workspace.id)
        if not self.process and not self.queue:
            self.jobs_total = self.jobs_done = 0
        self.jobs_total += 1
        self.progress.setRange(0, self.jobs_total)
        self.progress.setValue(self.jobs_done)
        self.progress.set_active(True)
        workspace = self.workspaces[context["workspace"]]
        workspace.status = "Queued"
        self.update_file(workspace)
        self.queue.append((request, context))
        self.generate_button.setEnabled(False)
        self.cancel_button.setEnabled(True)
        self.update_batch_controls()
        QTimer.singleShot(0, self.next_job)

    def next_job(self):
        if self.process:
            return
        if not self.queue:
            self.progress.set_active(False)
            self.update_batch_controls()
            return
        request, context = self.queue.popleft()
        workspace = self.workspaces[context["workspace"]]
        if context.get("recipe_run"):
            try:
                request = self.recipe_request(workspace, context)
            except (OSError, ValueError, KeyError) as error:
                self.fail_recipe(workspace, request, context, str(error))
                self.jobs_done += 1
                self.progress.setValue(self.jobs_done)
                self.update_file(workspace)
                self.status.setText(workspace.source.name + ": " + workspace.status)
                self.update_batch_controls()
                QTimer.singleShot(0, self.next_job)
                return
        self.current = (request, context)
        workspace.status = "Processing: " + context.get("label", request["kind"])
        if context.get("recipe_run"):
            workspace.status = (
                f"{context['recipe_name']} · step {context['recipe_step']}/{context['recipe_count']}"
                + " · "
                + context["label"]
            )
        self.update_file(workspace)
        self.status.setText(workspace.source.name + ": " + workspace.status)
        process = QProcess(self)
        self.process = process
        self.stdout = b""
        self.stderr = b""
        command = worker_command()
        process.setProgram(command[0])
        process.setArguments(command[1:])
        process.readyReadStandardOutput.connect(lambda: self.read_process(process, False))
        process.readyReadStandardError.connect(lambda: self.read_process(process, True))
        process.finished.connect(
            lambda code, status: self.finished(process, request, context, code)
        )
        process.errorOccurred.connect(lambda error: self.process_error(process, error))
        process.started.connect(
            lambda: (
                process.write(json.dumps(request).encode()),
                process.closeWriteChannel(),
            )
        )
        process.start()

    def process_error(self, process, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.stderr = process.errorString().encode()
            self.finished(process, *self.current, -1)

    def read_process(self, process, stderr):
        data = bytes(process.readAllStandardError() if stderr else process.readAllStandardOutput())
        if stderr:
            self.stderr += data
        else:
            self.stdout += data

    def finished(self, process, request, context, code):
        if self.process is not process:
            return
        workspace = self.workspaces[context["workspace"]]
        session = workspace.session
        self.read_process(process, False)
        self.read_process(process, True)
        try:
            if not self.stdout.strip():
                raise RuntimeError(
                    self.stderr.decode(errors="replace")[-1200:] or "Worker exited without a result"
                )
            result = json.loads(self.stdout.decode().strip().splitlines()[-1])
            if code or not result.get("ok"):
                raise ValueError(result.get("error", "Worker failed"))
            if context["kind"] == "export":
                workspace.status = context.get("label", "Image") + " exported: " + result["path"]
            else:
                node = Node(
                    Path(result["path"]),
                    context.get("label", "Original"),
                    tuple(result["size"]),
                    parent=context.get("parent"),
                    method=context.get("method", "original"),
                    params=result.get("edit_params", context.get("params", {})),
                    id=context.get("node_id", uuid.uuid4().hex),
                    preview=Path(result["preview"]),
                )
                session.add(node)
                if context["kind"] == "import":
                    session.input = node.id
                elif context.get("recipe_run"):
                    session.selected = node.id
                    session.rounds.setdefault(context["parent"], []).append(node.id)
                    workspace.round_results.append(node.id)
                    if context["recipe_step"] == context["recipe_count"]:
                        workspace.chosen = node.id
                else:
                    if context["kind"] == "edit":
                        if context.get("draft_source"):
                            workspace.editor_drafts.pop(context["draft_source"], None)
                        if context.get("layer_document"):
                            workspace.layer_documents[node.id] = context["layer_document"]
                        workspace.comparison = None
                        workspace.round_results = session.rounds.get(context["parent"], []).copy()
                        session.selected = node.id
                    if context.get("cache"):
                        session.cache[context["cache"]] = node.id
                    workspace.round_results.append(node.id)
                    pending = context.get("pending")
                    if pending and workspace.review:
                        workspace.review.resolve(pending, node.id)
                        workspace.pending.pop(pending, None)
                        workspace.pending_jobs.pop(pending, None)
                    session.rounds[context["parent"]] = workspace.round_results.copy()
                workspace.status = "Ready: " + node.label
                if workspace is self.workspace:
                    self.add_tree_node(node)
                    if context["kind"] in ("import", "edit", "recipe"):
                        self.update_input()
                        self.select_node(node.id)
        except Exception as exc:
            message = str(exc) or self.stderr.decode(errors="replace")[-800:]
            workspace.status = "Failed: " + context.get("label", request["kind"]) + " — " + message
            if context.get("recipe_run"):
                self.fail_recipe(workspace, request, context, message)
            elif context["kind"] in ("convert", "edit"):
                workspace.failed.append((request, context))
                pending = context.get("pending")
                if pending and workspace.review:
                    workspace.review.remove(pending)
                    workspace.pending.pop(pending, None)
        self.process = None
        self.current = None
        process.deleteLater()
        self.jobs_done += 1
        self.progress.setValue(self.jobs_done)
        remaining = any(c["workspace"] == workspace.id for _, c in self.queue)
        if not remaining:
            if context.get("recipe_run"):
                if not workspace.failed:
                    workspace.status = (
                        f"Recipe “{context['recipe_name']}” complete · ready for export"
                    )
            elif workspace.failed:
                workspace.status = f"{len(workspace.failed)} effects failed · retry available"
            elif context["kind"] == "convert":
                workspace.status = f"Ready · {len(workspace.round_results)} variants"
            elif context["kind"] == "import" and session.nodes:
                workspace.status = "Ready"
        self.update_file(workspace)
        self.update_batch_controls()
        self.status.setText(workspace.source.name + ": " + workspace.status)
        if workspace is self.workspace:
            self.refresh_candidates()
            if self.comparison:
                self.show_pair()
        QTimer.singleShot(0, self.next_job)

    def add_node(self, node):
        self.session.add(node)
        self.add_tree_node(node)

    def add_tree_node(self, node):
        parent = self.tree_items.get(node.parent)
        item = QTreeWidgetItem([node.label])
        item.setData(0, Qt.ItemDataRole.UserRole, node.id)
        if parent:
            parent.addChild(item)
            parent.setExpanded(True)
        else:
            self.tree.addTopLevelItem(item)
        self.tree_items[node.id] = item

    def select_tree(self, current, previous):
        if current:
            self.select_node(current.data(0, Qt.ItemDataRole.UserRole))

    def select_candidate(self, current, previous):
        if current:
            self.select_node(current.data(Qt.ItemDataRole.UserRole))

    def select_node(self, node_id):
        if node_id not in self.session.nodes:
            return
        self.mark_project_dirty()
        if self.comparison:
            self.comparison = None
            self.compare_label.setText(
                "Inspecting selection. Choose Prefer A or Prefer B to review this pair."
            )
        self.session.selected = node_id
        self.update_output_button()
        node = self.session.nodes[node_id]
        self.details.setText(
            f"{node.path.name}\n{node.size[0]} × {node.size[1]} · {node.path.suffix[1:].upper()} · {node.path.stat().st_size:,} bytes\n\n"
            + self.session.recipe(node_id)
        )
        if not self.comparison:
            root = self.session.nodes[self.session.input]
            self.swapped = False
            self.views[0].load(root)
            self.view_labels[0].setText(root.label)
            if node_id == self.session.input:
                self.views[1].clear_message(
                    "Ready to compare", "Generate effects, or press Prefer A to begin"
                )
                self.view_labels[1].setText("Next effect")
                self.view_meta[1].clear()
                self.prefer_buttons[0].setEnabled(True)
                self.prefer_buttons[1].setEnabled(False)
            else:
                self.views[1].load(node)
                self.view_labels[1].setText(node.label)
                for button in self.prefer_buttons:
                    button.setEnabled(True)
            self.update_breadcrumbs(node_id)
        self.update_commands()

    def update_breadcrumbs(self, node_id=None):
        while self.breadcrumbs.count():
            item = self.breadcrumbs.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        node_id = node_id or self.session.input
        chain = []
        while node_id:
            node = self.session.nodes[node_id]
            chain.append(node)
            node_id = node.parent
        chain.reverse()
        for i, node in enumerate(chain):
            if i:
                self.breadcrumbs.addWidget(QLabel("→"))
            button = QPushButton(node.label + (" (current)" if i == len(chain) - 1 else ""))
            button.setProperty("tone", "quiet")
            button.setToolTip(self.session.recipe(node.id))
            button.clicked.connect(lambda checked=False, key=node.id: self.jump_to(key))
            self.breadcrumbs.addWidget(button)
        self.breadcrumbs.addStretch()

    def jump_to(self, node_id):
        self.select_node(node_id)
        if not self.workspace_busy(self.workspace.id):
            self.use_input()
        else:
            self.status.setText(
                "Viewing history. Finish or cancel this file’s work to use it as input."
            )

    def use_input(self):
        if self.workspace_busy(self.workspace.id):
            self.status.setText("Cancel or finish pending work for this file first.")
            return
        if self.session.selected:
            self.session.input = self.session.selected
            match = next(
                (
                    (key, review)
                    for key, review in self.session.comparisons.items()
                    if key[0] == self.session.input
                ),
                (None, None),
            )
            self.workspace.review_key, self.workspace.review = match
            self.comparison = None
            self.round_results = self.session.rounds.get(self.session.input, []).copy()
            self.update_input()
            self.refresh_candidates()
            self.select_node(self.session.input)
            self.compare_label.setText("Input selected. Generate effects when ready.")

    def update_input(self):
        node = self.session.nodes.get(self.session.input)
        self.input_label.setText("Current input: " + (node.path.name if node else "none"))
        self.update_estimates()
        self.update_breadcrumbs()

    def update_estimates(self):
        node = self.session.nodes.get(self.session.input)
        if not node:
            return
        for method in METHODS:
            try:
                params = parameters(
                    method.id,
                    self.factor.value(),
                    self.optimize.isChecked(),
                    self.preset.currentText(),
                )
                size = dimensions(method.id, node.size, params)
                self.method_checks[method.id].setToolTip(
                    f"Estimated output: {size[0]} × {size[1]} ({size[0] * size[1] / 1e6:.1f} MP)"
                )
            except ValueError as exc:
                self.method_checks[method.id].setToolTip(str(exc))

    def generate(self):
        self.generate_workspaces([self.workspace])

    def generate_batch(self):
        self.generate_workspaces(self.selected_workspaces())

    def generate_workspaces(self, workspaces):
        if self.process or self.queue:
            return
        workspaces = [ws for ws in workspaces if ws.source is not None]
        skipped = []
        for workspace in workspaces:
            if not workspace.session.input:
                skipped.append(f"{workspace.source.name}: no usable input")
                continue
            skipped.extend(
                f"{workspace.source.name}: {reason}" for reason in self.queue_effects(workspace)
            )
        self.refresh_candidates()
        self.update_batch_controls()
        if skipped:
            QMessageBox.information(self, "Skipped effects", "\n".join(skipped))
        if not self.queue:
            self.progress.setRange(0, 1)
            self.progress.setValue(1)
            self.next_job()

    def queue_effects(self, workspace):
        session = workspace.session
        workspace.comparison = None
        workspace.review_paused = False
        workspace.round_input = session.input
        workspace.round_results = []
        workspace.failed = []
        node = session.nodes[workspace.round_input]
        skipped = []
        planned = []
        caches = []
        workspace.pending = {}
        workspace.pending_jobs = {}
        for method in METHODS:
            if not self.method_checks[method.id].isChecked():
                continue
            try:
                params = parameters(
                    method.id,
                    self.factor.value(),
                    self.optimize.isChecked(),
                    self.preset.currentText(),
                )
                size = dimensions(method.id, node.size, params)
                if size[0] * size[1] > self.limit.value() * 1_000_000:
                    raise ValueError(f"{size[0]} × {size[1]} exceeds limit")
                cache = Session.cache_key(node.path, method.id, params)
                caches.append(cache)
                if cache in session.cache:
                    workspace.round_results.append(session.cache[cache])
                    planned.append(session.cache[cache])
                    continue
                pending = "pending:" + cache
                planned.append(pending)
                workspace.pending[pending] = method.label
                folder = Path(workspace.temp.name) / uuid.uuid4().hex
                folder.mkdir()
                target = folder / (
                    node.path.stem + "." + method.token + extension(method.id, node.path)
                )
                request = dict(
                    kind="convert",
                    method=method.id,
                    source=str(node.path),
                    target=str(target),
                    params=params,
                    preview=str(folder / "thumbnail.png"),
                )
                context = dict(
                    kind="convert",
                    workspace=workspace.id,
                    method=method.id,
                    label=method.label,
                    parent=node.id,
                    params=params,
                    cache=cache,
                    pending=pending,
                )
                workspace.pending_jobs[pending] = (request, context)
                self.enqueue(request, context)
            except ValueError as exc:
                skipped.append(method.label + ": " + str(exc))
        key = (workspace.round_input, tuple(caches))
        if planned:
            review = session.comparisons.get(key)
            if review is None:
                review = Comparison(workspace.round_input, planned, exhaustive=True)
                session.comparisons[key] = review
            else:
                for candidate in planned:
                    if candidate not in review.pool:
                        review.pool.append(candidate)
                        review.queue.append(candidate)
            workspace.review = review
            workspace.review_key = key
            workspace.comparison = review
            workspace.comparison_baseline = session.shortlist - review.shortlist
            workspace.swapped = False
            if workspace is self.workspace:
                self.show_pair()
        else:
            workspace.review = None
        session.rounds[workspace.round_input] = workspace.round_results.copy()
        if not self.workspace_busy(workspace.id):
            workspace.status = (
                "Ready · cached results" if workspace.round_results else "No effects queued"
            )
            self.update_file(workspace)
        return skipped

    def refresh_candidates(self):
        self.mark_project_dirty()
        self.update_commands()
        from PySide6.QtGui import QIcon

        self.candidates.blockSignals(True)
        self.candidates.clear()
        ids = self.round_results or list(self.session.nodes)
        for node_id in dict.fromkeys(ids):
            node = self.session.nodes[node_id]
            if self.shortlist_only.isChecked() and node_id not in self.session.shortlist:
                continue
            star = "★ " if node_id in self.session.shortlist else ""
            item = QListWidgetItem(star + node.label + f"\n{node.size[0]} × {node.size[1]}")
            item.setData(Qt.ItemDataRole.UserRole, node_id)
            if node.preview:
                item.setIcon(QIcon(str(node.preview)))
            item.setToolTip(self.session.recipe(node_id))
            self.candidates.addItem(item)
        self.candidate_count.setText(str(self.candidates.count()))
        self.candidates.blockSignals(False)

    def start_comparison(self):
        self.workspace.review_paused = False
        if self.workspace.review:
            self.comparison = self.workspace.review
            self.show_pair()
            return
        if not self.session.input:
            self.status.setText("Add images in the Files panel first.")
            return
        if not self.round_results:
            if self.workspace_busy(self.workspace.id):
                self.status.setText("Preparing this image for comparison…")
                return
            self.queue_effects(self.workspace)
            return
        self.comparison = Comparison(self.session.input, self.round_results, exhaustive=True)
        self.workspace.review = self.comparison
        self.comparison_baseline = self.session.shortlist.copy()
        self.swapped = False
        self.show_pair()

    def pair_ids(self):
        if not self.comparison:
            return None
        pair = [self.comparison.champion, self.comparison.challenger]
        # A is the winner at completion; B is empty even if the pair was swapped.
        return list(reversed(pair)) if self.swapped and pair[1] else pair

    def show_pair(self, *args):
        self.mark_project_dirty()
        if not self.comparison:
            return
        challenger = self.comparison.challenger
        waiting = bool(challenger and challenger not in self.session.nodes)
        for i, node_id in enumerate(self.pair_ids()):
            if node_id in self.session.nodes:
                node = self.session.nodes[node_id]
                self.views[i].load(node)
                self.view_labels[i].setText(
                    "Hidden method" if self.blind.isChecked() else node.label
                )
            else:
                complete = node_id is None
                label = (
                    "Complete!"
                    if complete
                    else "Review paused"
                    if self.workspace.review_paused
                    else "Generating next challenger…"
                )
                hint = (
                    "Choose the winner as output, or use it as input for another round."
                    if complete
                    else "Press Prefer A/B to generate the next effect"
                    if self.workspace.review_paused
                    else self.workspace.pending.get(node_id, "Please wait")
                )
                self.views[i].clear_message(label, hint)
                self.view_labels[i].setText("Review complete" if complete else "Next effect")
                self.view_meta[i].clear()
        for button in self.prefer_buttons:
            button.setEnabled(
                bool(challenger) and (not waiting or not self.workspace_busy(self.workspace.id))
            )
        remaining = len(self.comparison.queue)
        self.compare_label.setText(
            "Generating the next effect. Your last choice is saved."
            if waiting
            else f"{remaining} comparisons remaining"
            if remaining
            else "Complete — winner selected."
            + (" Includes tied/skipped versions." if self.comparison.deferred else "")
        )
        self.session.selected = self.comparison.champion
        self.update_output_button()
        node = self.session.nodes[self.session.selected]
        self.details.setText(
            f"{node.path.name}\n{node.size[0]} × {node.size[1]} · "
            f"{node.path.suffix[1:].upper()} · {node.path.stat().st_size:,} bytes\n\n"
            + self.session.recipe(node.id)
        )
        self.update_breadcrumbs(node.id)
        if waiting:
            self.prioritize_challenger(challenger)

    def prioritize_challenger(self, pending):
        if self.workspace.review_paused:
            return
        for request, context in list(self.queue):
            if context.get("workspace") == self.workspace.id and context.get("pending") == pending:
                self.queue.remove((request, context))
                self.queue.appendleft((request, context))
                QTimer.singleShot(0, self.next_job)
                return
        if (
            self.current
            and self.current[1].get("pending") == pending
            and self.current[1].get("workspace") == self.workspace.id
        ):
            return
        job = self.workspace.pending_jobs.get(pending)
        if job:
            Path(job[0]["target"]).unlink(missing_ok=True)
            self.enqueue(*job)

    def prepare_visible_review(self):
        if self.comparison:
            if self.workspace.review and self.comparison is not self.workspace.review:
                others = [
                    n
                    for n in self.workspace.review.pool
                    if n != self.comparison.champion and n not in self.comparison.queue
                ]
                self.comparison.pool = list(dict.fromkeys([*self.comparison.pool, *others]))
                self.comparison.queue.extend(others)
                self.comparison.exhaustive = True
                self.workspace.review = self.comparison
                key = self.workspace.review_key
                if key and key[0] == self.session.input:
                    self.session.comparisons[key] = self.comparison
            return True
        selected = self.session.selected
        if selected and selected != self.session.input:
            others = self.workspace.review.pool if self.workspace.review else self.round_results
            self.comparison = Comparison(
                self.session.input,
                [selected, *[n for n in others if n not in (selected, self.session.input)]],
                exhaustive=True,
            )
            self.comparison_baseline = self.session.shortlist.copy()
            self.workspace.review = self.comparison
            key = self.workspace.review_key
            if key and key[0] == self.session.input:
                self.session.comparisons[key] = self.comparison
            return True
        self.start_comparison()
        return False

    def choose(self, choice):
        self.workspace.review_paused = False
        if not self.prepare_visible_review():
            return
        if not self.comparison.challenger:
            self.show_pair()
            return
        if self.comparison.challenger not in self.session.nodes:
            self.show_pair()
            return
        if choice in ("a", "b"):
            chosen = self.pair_ids()[0 if choice == "a" else 1]
            choice = "champion" if chosen == self.comparison.champion else "challenger"
        self.comparison.choose(choice)
        self.session.shortlist = self.comparison_baseline | self.comparison.shortlist
        self.swapped = False
        self.show_pair()
        self.refresh_candidates()

    def undo(self):
        if self.comparison:
            self.comparison.undo()
            self.session.shortlist = self.comparison_baseline | self.comparison.shortlist
            self.show_pair()
            self.refresh_candidates()

    def swap(self):
        if not self.prepare_visible_review():
            return
        self.swapped = not self.swapped
        self.show_pair()

    def toggle_shortlist(self):
        selected = self.session.selected
        if selected:
            if selected in self.session.shortlist:
                self.session.shortlist.remove(selected)
            else:
                self.session.shortlist.add(selected)
            if self.comparison:
                self.comparison_baseline = self.session.shortlist - self.comparison.shortlist
            self.refresh_candidates()

    def compare_original(self):
        if self.session.selected:
            root = next(iter(self.session.nodes))
            self.comparison = Comparison(root, [self.session.selected])
            self.comparison_baseline = self.session.shortlist.copy()
            self.show_pair()

    def compare_previous(self):
        node = self.session.nodes.get(self.session.selected)
        if node and node.parent:
            self.comparison = Comparison(node.parent, [node.id])
            self.comparison_baseline = self.session.shortlist.copy()
            self.show_pair()

    def sync_views(self, source):
        if self.syncing:
            return
        self.syncing = True
        other = self.views[1] if source is self.views[0] else self.views[0]
        other.setTransform(source.transform())
        other.centerOn(source.mapToScene(source.viewport().rect().center()))
        self.syncing = False

    def fit_views(self):
        for view in self.views:
            view.fit()

    def native_views(self):
        self.views[1].native()

    def change_background(self, name):
        for view in self.views:
            view.background(name)

    def update_output_button(self):
        chosen = (
            self.workspace.chosen == self.session.selected and self.workspace.chosen is not None
        )
        self.choose_output_button.setText(
            "Batch export result ✓" if chosen else "Set as batch export result"
        )
        self.update_commands()

    def choose_output(self):
        if self.session.selected:
            self.workspace.chosen = self.session.selected
            self.update_output_button()
            self.update_file(self.workspace)
            self.status.setText(
                "Output chosen: " + self.session.nodes[self.workspace.chosen].path.name
            )

    def save_chosen_outputs(self):
        self.export_batch("chosen")

    def export_batch_shortlists(self):
        self.export_batch("shortlist")

    def export_batch(self, mode):
        workspaces = self.selected_workspaces()
        if not workspaces:
            self.status.setText("Check files in the Files browser first.")
            return
        folder = QFileDialog.getExistingDirectory(self, "Export selected files")
        if folder:
            report = self.export_workspaces(workspaces, folder, mode)
            QMessageBox.information(self, "Batch export", report)
            self.status.setText(report)

    def export_workspaces(self, workspaces, folder, mode):
        saved = 0
        messages = []
        for workspace in workspaces:
            ids = (
                ([workspace.chosen] if workspace.chosen else [])
                if mode == "chosen"
                else [key for key in workspace.session.nodes if key in workspace.session.shortlist]
            )
            if not ids:
                messages.append(f"{workspace.source.name}: no {mode} output")
                continue
            try:
                destination = unique_path(Path(folder) / workspace.source.stem)
                destination.mkdir()
            except OSError as exc:
                messages.append(f"{workspace.source.name}: {exc}")
                continue
            for node_id in ids:
                node = workspace.session.nodes[node_id]
                try:
                    target = unique_path(destination / node.path.name)
                    # Exclusive creation also prevents a concurrent export from replacing files.
                    with target.open("xb") as output, node.path.open("rb") as source:
                        shutil.copyfileobj(source, output)
                    workspace.exported.add(node_id)
                    saved += 1
                except OSError as exc:
                    messages.append(f"{workspace.source.name}: {exc}")
        return f"Saved {saved} outputs." + ("\n" + "\n".join(messages) if messages else "")

    def save_image(self):
        node = self.session.nodes.get(self.session.selected)
        if not node:
            return
        target, _ = QFileDialog.getSaveFileName(
            self,
            "Export selected image",
            node.path.name,
            f"{node.path.suffix[1:].upper()} (*{node.path.suffix})",
        )
        if target:
            self.save_to(target)

    def save_to(self, target):
        node = self.session.nodes[self.session.selected]
        if Path(target).suffix.lower() != node.path.suffix.lower():
            target += node.path.suffix
        try:
            shutil.copyfile(node.path, target)
            self.exported.add(node.id)
            self.status.setText("Saved: " + target)
            return Path(target)
        except OSError as exc:
            self.status.setText(str(exc))
            return None

    def export_png(self):
        node = self.session.nodes.get(self.session.selected)
        if not node:
            return
        width, ok = QInputDialog.getInt(
            self,
            "PNG export",
            "Width in pixels (aspect ratio preserved)",
            node.size[0],
            1,
            32768,
        )
        if not ok:
            return
        if width * round(node.size[1] * width / node.size[0]) > self.limit.value() * 1_000_000:
            QMessageBox.warning(
                self,
                "Export too large",
                "Raise the MP limit or choose a smaller export width.",
            )
            return
        target, _ = QFileDialog.getSaveFileName(
            self, "Export PNG", node.path.stem + ".png", "PNG (*.png)"
        )
        if target:
            asset = self.print_asset(self.workspace, node)
            self.enqueue(
                dict(
                    kind="export-png",
                    source=asset["source"],
                    target=target,
                    width=width,
                    text_layers=asset.get("layers", []),
                    max_mp=self.limit.value(),
                ),
                dict(kind="export", label="PNG export"),
            )

    def export_shortlist(self):
        if not self.session.shortlist:
            return
        folder = QFileDialog.getExistingDirectory(self, "Export shortlist")
        if not folder:
            return
        for node_id in self.session.shortlist:
            node = self.session.nodes[node_id]
            target = Path(folder) / node.path.name
            if target.exists():
                target = target.with_name(target.stem + "." + node.id[:8] + target.suffix)
            shutil.copyfile(node.path, target)
            self.exported.add(node.id)
        self.status.setText("Shortlist exported to " + folder)

    def copy_recipe(self):
        if self.session.selected:
            QApplication.clipboard().setText(self.session.recipe(self.session.selected))

    def retry(self):
        if self.process:
            return
        failed = self.failed
        self.failed = []
        for request, context in failed:
            pending = context.get("pending")
            if pending and self.workspace.review:
                if pending not in self.workspace.review.pool:
                    self.workspace.review.pool.append(pending)
                    self.workspace.review.queue.append(pending)
                self.workspace.pending[pending] = context["label"]
            if request.get("target"):
                Path(request["target"]).unlink(missing_ok=True)
            self.enqueue(request, context)
            for tail_request, tail_context in context.pop("recipe_tail", []):
                self.enqueue(tail_request, tail_context)

    def cancel(self):
        self.progress.set_active(False)
        affected = {c["workspace"] for _, c in self.queue}
        recipe_workspaces = {c["workspace"] for _, c in self.queue if c.get("recipe_run")}
        if self.current:
            affected.add(self.current[1]["workspace"])
            if self.current[1].get("recipe_run"):
                recipe_workspaces.add(self.current[1]["workspace"])
        self.queue.clear()
        if self.process:
            process = self.process
            self.process = None
            try:
                import psutil

                root = psutil.Process(process.processId())
                for child in root.children(recursive=True):
                    try:
                        child.kill()
                    except psutil.Error:
                        pass
                root.kill()
            except (psutil.Error, ProcessLookupError):
                process.kill()
            process.waitForFinished(3000)
            process.deleteLater()
        self.current = None
        for key in affected:
            workspace = self.workspaces[key]
            if key not in recipe_workspaces and workspace.round_input in workspace.session.nodes:
                workspace.session.rounds[workspace.round_input] = workspace.round_results.copy()
            workspace.review_paused = True
            workspace.status = "Canceled · completed results kept"
            self.update_file(workspace)
        self.update_batch_controls()
        if self.comparison and self.comparison.challenger:
            for button in self.prefer_buttons:
                button.setEnabled(True)
        self.status.setText(
            "Canceled. Completed results are still available; Prefer A/B resumes the next comparison."
        )

    def closeEvent(self, event):
        if not self.skip_close_prompt and not self.confirm_project_close():
            event.ignore()
            return
        if self.updates.busy:
            QMessageBox.information(
                self,
                "Update in progress",
                "Wait for the update check or download to finish before closing Pixel Forge.",
            )
            event.ignore()
            return
        self.updates.cleanup()
        self.cancel()
        self.clear_recovery()
        for workspace in self.workspaces.values():
            workspace.temp.cleanup()
        if self.workspace.id not in self.workspaces:
            self.workspace.temp.cleanup()
        event.accept()


def main():
    if "--update-network-probe" in sys.argv:
        from .update_probe import main as probe

        return probe()
    if "--update-probe" in sys.argv:
        from .smoke_result import emit

        emit(dict(product="gui", version=__version__, frozen=bool(getattr(sys, "frozen", False))))
        return 0
    if "--self-test" in sys.argv:
        from .smoke import main as smoke_main

        return smoke_main()
    app = QApplication(sys.argv[:1])
    app.setApplicationName("Pixel Forge")
    app.setStyle("Fusion")
    window = Window()
    window.show()
    window.recover_project()
    paths = [p for p in sys.argv[1:] if not p.startswith("-psn_")]
    if paths:
        if len(paths) == 1 and Path(paths[0]).suffix.lower() == ".pixelforge":
            window.open_project_path(paths[0])
        else:
            window.load_images(paths)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

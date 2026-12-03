"""Native desktop workspace. Copyright (C) 2026 Cipherfall; AGPL-3.0-or-later."""

import json
import shutil
import sys
import tempfile
import uuid
from collections import deque
from pathlib import Path

from PySide6.QtCore import QProcess, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QBrush,
    QColor,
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
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from .methods import METHODS, dimensions, extension, parameters
from .model import Comparison, Node, Session
from .runtime import worker_command


class ImageView(QGraphicsView):
    moved = Signal(object)

    def __init__(self):
        super().__init__()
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


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"Cipherfall Pixel Forge {__version__}")
        self.resize(1440, 940)
        self.setAcceptDrops(True)
        self.temp = tempfile.TemporaryDirectory(prefix="pixel-forge-")
        self.session = Session()
        self.queue = deque()
        self.process = None
        self.current = None
        self.comparison = None
        self.swapped = False
        self.comparison_baseline = set()
        self.syncing = False
        self.tree_items = {}
        self.round_results = []
        self.round_input = None
        self.failed = []
        self.exported = set()
        self._build()
        app = QApplication.instance()
        if app.platformName() != "offscreen" and app.primaryScreen():
            bounds = app.primaryScreen().availableGeometry()
            self.resize(min(1440, bounds.width() - 40), min(940, bounds.height() - 60))

    def _build(self):
        open_action = QAction("Open image…", self)
        open_action.setShortcut(QKeySequence.StandardKey.Open)
        open_action.triggered.connect(self.open_dialog)
        self.menuBar().addMenu("File").addAction(open_action)
        toolbar = self.addToolBar("Workspace")
        toolbar.addAction(open_action)
        for title, callback in [
            ("Fit", self.fit_views),
            ("1:1 pixels", self.native_views),
            ("Compare original", self.compare_original),
            ("Compare previous", self.compare_previous),
        ]:
            action = toolbar.addAction(title)
            action.triggered.connect(callback)
        self.background = QComboBox()
        self.background.addItems(["Black", "White", "Gray", "Checkerboard"])
        self.background.currentTextChanged.connect(self.change_background)
        toolbar.addWidget(self.background)
        self.blind = QCheckBox("Hide method labels")
        self.blind.toggled.connect(self.show_pair)
        toolbar.addWidget(self.blind)
        splitter = QSplitter()
        self.setCentralWidget(splitter)
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.addWidget(QLabel("History — select any result"))
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Processing history"])
        self.tree.currentItemChanged.connect(self.select_tree)
        left_layout.addWidget(self.tree)
        self.shortlist_only = QCheckBox("Show shortlist only")
        self.shortlist_only.toggled.connect(self.refresh_candidates)
        left_layout.addWidget(self.shortlist_only)
        self.details = QLabel("Drop a PNG, JPEG, or generated SVG to begin.")
        self.details.setWordWrap(True)
        self.details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.details.setTextFormat(Qt.TextFormat.PlainText)
        left_layout.addWidget(self.details)
        splitter.addWidget(left)
        middle = QWidget()
        middle_layout = QVBoxLayout(middle)
        self.input_label = QLabel("Current input: none")
        middle_layout.addWidget(self.input_label)
        self.pair_split = QSplitter()
        self.views = [ImageView(), ImageView()]
        self.view_labels = []
        for view in self.views:
            panel = QWidget()
            layout = QVBoxLayout(panel)
            label = QLabel("")
            label.setTextFormat(Qt.TextFormat.PlainText)
            self.view_labels.append(label)
            layout.addWidget(label)
            layout.addWidget(view)
            self.pair_split.addWidget(panel)
            view.moved.connect(self.sync_views)
        middle_layout.addWidget(self.pair_split, 4)
        controls = QHBoxLayout()
        for text, action in [
            ("Prefer A [A]", lambda: self.choose("a")),
            ("Prefer B [B]", lambda: self.choose("b")),
            ("Tie [T]", lambda: self.choose("tie")),
            ("Skip [S]", lambda: self.choose("skip")),
            ("Undo [Ctrl+Z]", self.undo),
            ("Swap A/B", self.swap),
        ]:
            button = QPushButton(text)
            button.clicked.connect(action)
            controls.addWidget(button)
        middle_layout.addLayout(controls)
        self.compare_label = QLabel("Select a candidate to inspect it.")
        middle_layout.addWidget(self.compare_label)
        self.candidates = QListWidget()
        self.candidates.setViewMode(QListWidget.ViewMode.IconMode)
        self.candidates.setIconSize(QSize(130, 130))
        self.candidates.setGridSize(QSize(155, 175))
        self.candidates.setWordWrap(True)
        self.candidates.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.candidates.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.candidates.currentItemChanged.connect(self.select_candidate)
        middle_layout.addWidget(self.candidates, 2)
        splitter.addWidget(middle)
        right = QWidget()
        right_layout = QVBoxLayout(right)
        settings = QGroupBox("Effects — applied independently to current input")
        form = QFormLayout(settings)
        self.factor = QDoubleSpinBox()
        self.factor.setRange(0.1, 16)
        self.factor.setValue(4)
        self.factor.setSingleStep(0.5)
        form.addRow("Variable scale", self.factor)
        self.limit = QSpinBox()
        self.limit.setRange(1, 128)
        self.limit.setValue(16)
        form.addRow("Candidate limit (MP)", self.limit)
        self.preset = QComboBox()
        self.preset.addItems(["detail", "soft"])
        form.addRow("Trace preset", self.preset)
        self.optimize = QCheckBox("Optimize depixelization (slower)")
        form.addRow(self.optimize)
        self.method_checks = {}
        for method in METHODS:
            checkbox = QCheckBox(method.label)
            checkbox.setChecked(True)
            self.method_checks[method.id] = checkbox
            form.addRow(checkbox)
        self.factor.valueChanged.connect(self.update_estimates)
        right_layout.addWidget(settings)
        self.generate_button = QPushButton("Generate effects")
        self.generate_button.clicked.connect(self.generate)
        right_layout.addWidget(self.generate_button)
        self.cancel_button = QPushButton("Cancel pending work")
        self.cancel_button.clicked.connect(self.cancel)
        self.cancel_button.setEnabled(False)
        right_layout.addWidget(self.cancel_button)
        self.progress = QProgressBar()
        right_layout.addWidget(self.progress)
        for title, callback in [
            ("Start / resume A/B", self.start_comparison),
            ("Use selected as input", self.use_input),
            ("Toggle shortlist ★", self.toggle_shortlist),
            ("Save image…", self.save_image),
            ("Export PNG…", self.export_png),
            ("Export shortlist…", self.export_shortlist),
            ("Copy processing recipe", self.copy_recipe),
            ("Retry failed methods", self.retry),
        ]:
            button = QPushButton(title)
            button.clicked.connect(callback)
            right_layout.addWidget(button)
        self.status = QLabel("Session history is temporary. Export images before closing.")
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        right_layout.addWidget(self.status)
        right_layout.addStretch()
        right_scroll = QScrollArea()
        right_scroll.setWidgetResizable(True)
        right_scroll.setWidget(right)
        splitter.addWidget(right_scroll)
        splitter.setSizes([250, 880, 310])
        for key, callback in [
            ("A", lambda: self.choose("a")),
            ("B", lambda: self.choose("b")),
            ("T", lambda: self.choose("tie")),
            ("S", lambda: self.choose("skip")),
            ("Ctrl+Z", self.undo),
        ]:
            action = QAction(self)
            action.setShortcut(key)
            action.triggered.connect(callback)
            self.addAction(action)
        self.change_background("Black")

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        files = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if len(files) != 1:
            self.status.setText("Open one image at a time.")
            return
        self.load_image(files[0])
        event.acceptProposedAction()

    def open_dialog(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open image",
            "",
            "Images (*.png *.jpg *.jpeg *.svg *.PNG *.JPG *.JPEG *.SVG)",
        )
        if path:
            self.load_image(path)

    def load_image(self, path):
        source = Path(path)
        if source.suffix.lower() not in (".png", ".jpg", ".jpeg", ".svg"):
            self.status.setText("Supported inputs: PNG, JPEG, generated SVG.")
            return
        if (
            self.session.nodes
            and QMessageBox.question(
                self,
                "Replace session?",
                "Opening another image discards this temporary history. Export any images you want to keep first.",
            )
            != QMessageBox.StandardButton.Yes
        ):
            return
        self.cancel()
        self.temp.cleanup()
        self.temp = tempfile.TemporaryDirectory(prefix="pixel-forge-")
        self.session = Session()
        self.tree.clear()
        self.tree_items = {}
        self.candidates.clear()
        self.comparison = None
        self.round_results = []
        self.failed = []
        self.exported = set()
        for view in self.views:
            view.scene().clear()
        folder = Path(self.temp.name) / "original"
        folder.mkdir()
        target = folder / source.name
        try:
            shutil.copyfile(source, target)
        except OSError as exc:
            self.status.setText(str(exc))
            return
        self.enqueue(
            dict(
                kind="inspect",
                source=str(target),
                preview=str(folder / "thumbnail.png"),
            ),
            dict(kind="import"),
        )

    def enqueue(self, request, context):
        self.queue.append((request, context))
        self.generate_button.setEnabled(False)
        self.cancel_button.setEnabled(True)
        QTimer.singleShot(0, self.next_job)

    def next_job(self):
        if self.process:
            return
        if not self.queue:
            self.generate_button.setEnabled(True)
            self.cancel_button.setEnabled(False)
            if self.round_input is not None:
                self.session.rounds[self.round_input] = self.round_results.copy()
            self.progress.setValue(self.progress.maximum())
            return
        request, context = self.queue.popleft()
        self.current = (request, context)
        self.status.setText("Processing: " + context.get("label", request["kind"]))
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
                self.status.setText("PNG exported: " + result["path"])
            else:
                node = Node(
                    Path(result["path"]),
                    context.get("label", "Original"),
                    tuple(result["size"]),
                    parent=context.get("parent"),
                    method=context.get("method", "original"),
                    params=context.get("params", {}),
                    preview=Path(result["preview"]),
                )
                self.add_node(node)
                if context["kind"] == "import":
                    self.round_input = None
                    self.session.input = node.id
                    self.update_input()
                    self.select_node(node.id)
                else:
                    self.session.cache[context["cache"]] = node.id
                    self.round_results.append(node.id)
                self.status.setText("Ready: " + node.label)
        except Exception as exc:
            message = str(exc) or self.stderr.decode(errors="replace")[-800:]
            self.status.setText(
                "Failed: " + context.get("label", request["kind"]) + " — " + message
            )
            if context["kind"] == "convert":
                self.failed.append((request, context))
        self.process = None
        self.current = None
        process.deleteLater()
        self.progress.setValue(self.progress.value() + 1)
        self.refresh_candidates()
        QTimer.singleShot(0, self.next_job)

    def add_node(self, node):
        self.session.add(node)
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
        if self.comparison:
            self.comparison = None
            self.compare_label.setText(
                "Inspecting selection. Start A/B selection to compare the round."
            )
        self.session.selected = node_id
        node = self.session.nodes[node_id]
        self.details.setText(
            f"{node.path.name}\n{node.size[0]} × {node.size[1]} · {node.path.suffix[1:].upper()} · {node.path.stat().st_size:,} bytes\n\n"
            + self.session.recipe(node_id)
        )
        if not self.comparison:
            root = self.session.nodes[self.session.input]
            self.views[0].load(root)
            self.views[1].load(node)
            self.view_labels[0].setText("A: Current input")
            self.view_labels[1].setText("B: " + node.label)

    def use_input(self):
        if self.process or self.queue:
            self.status.setText("Cancel or finish pending work first.")
            return
        if self.session.selected:
            self.session.input = self.session.selected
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
        if not self.session.input or self.process:
            return
        self.comparison = None
        self.round_input = self.session.input
        self.round_results = []
        self.failed = []
        node = self.session.nodes[self.round_input]
        self.progress.setRange(0, len([c for c in self.method_checks.values() if c.isChecked()]))
        self.progress.setValue(0)
        skipped = []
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
                if cache in self.session.cache:
                    self.round_results.append(self.session.cache[cache])
                    self.progress.setValue(self.progress.value() + 1)
                    continue
                folder = Path(self.temp.name) / uuid.uuid4().hex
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
                    method=method.id,
                    label=method.label,
                    parent=node.id,
                    params=params,
                    cache=cache,
                )
                self.enqueue(request, context)
            except ValueError as exc:
                skipped.append(method.label + ": " + str(exc))
                self.progress.setValue(self.progress.value() + 1)
        self.refresh_candidates()
        if skipped:
            QMessageBox.information(self, "Skipped effects", "\n".join(skipped))
        if not self.queue:
            self.next_job()

    def refresh_candidates(self):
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
        self.candidates.blockSignals(False)

    def start_comparison(self):
        if self.process or self.queue:
            self.status.setText("Wait for generation, or cancel outstanding methods first.")
            return
        if not self.session.input or not self.round_results:
            return
        key = (self.session.input, tuple(dict.fromkeys(self.round_results)))
        if key not in self.session.comparisons:
            self.session.comparisons[key] = Comparison(self.session.input, list(key[1]))
        self.comparison = self.session.comparisons[key]
        baseline = self.session.comparison_baselines.setdefault(key, self.session.shortlist.copy())
        baseline.update(self.session.shortlist - self.comparison.shortlist)
        self.comparison_baseline = baseline.copy()
        self.swapped = False
        self.show_pair()

    def pair_ids(self):
        if not self.comparison:
            return None
        pair = [
            self.comparison.champion,
            self.comparison.challenger or self.comparison.champion,
        ]
        return list(reversed(pair)) if self.swapped else pair

    def show_pair(self, *args):
        if not self.comparison:
            return
        for i, node_id in enumerate(self.pair_ids()):
            node = self.session.nodes[node_id]
            self.views[i].load(node)
            self.view_labels[i].setText(
                ("A" if i == 0 else "B") + ("" if self.blind.isChecked() else ": " + node.label)
            )
        remaining = len(self.comparison.queue)
        self.compare_label.setText(
            f"{remaining} challengers remaining"
            if remaining
            else "Favorite selected. Use as input, shortlist, or save it."
        )
        self.session.selected = self.comparison.champion
        node = self.session.nodes[self.session.selected]
        self.details.setText(
            f"{node.path.name}\n{node.size[0]} × {node.size[1]} · "
            f"{node.path.suffix[1:].upper()} · {node.path.stat().st_size:,} bytes\n\n"
            + self.session.recipe(node.id)
        )

    def choose(self, choice):
        if not self.comparison or not self.comparison.challenger:
            return
        if choice in ("a", "b"):
            chosen = self.pair_ids()[0 if choice == "a" else 1]
            choice = "champion" if chosen == self.comparison.champion else "challenger"
        self.comparison.choose(choice)
        self.session.shortlist = self.comparison_baseline | self.comparison.shortlist
        self.show_pair()
        self.refresh_candidates()

    def undo(self):
        if self.comparison:
            self.comparison.undo()
            self.session.shortlist = self.comparison_baseline | self.comparison.shortlist
            self.show_pair()
            self.refresh_candidates()

    def swap(self):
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

    def save_image(self):
        node = self.session.nodes.get(self.session.selected)
        if not node:
            return
        target, _ = QFileDialog.getSaveFileName(
            self,
            "Save selected image",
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
            self.enqueue(
                dict(kind="export-png", source=str(node.path), target=target, width=width),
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
            Path(request["target"]).unlink(missing_ok=True)
            self.enqueue(request, context)

    def cancel(self):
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
        if self.round_input in self.session.nodes:
            self.session.rounds[self.round_input] = self.round_results.copy()
        self.generate_button.setEnabled(True)
        self.cancel_button.setEnabled(False)
        self.status.setText("Canceled. Completed results are still available.")

    def closeEvent(self, event):
        self.cancel()
        self.temp.cleanup()
        event.accept()


def main():
    if "--self-test" in sys.argv:
        from .smoke import main as smoke_main

        return smoke_main()
    app = QApplication(sys.argv[:1])
    app.setApplicationName("Pixel Forge")
    app.setStyle("Fusion")
    window = Window()
    window.show()
    if len(sys.argv) > 1 and Path(sys.argv[1]).is_file():
        window.load_image(sys.argv[1])
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

"""Cipherfall navy/cyan/magenta palette, matching mobile/src/constants/theme.ts."""

from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPalette
from PySide6.QtWidgets import QApplication, QStyle, QStyledItemDelegate

BACKGROUND = "#06070f"
PANEL = "#0b1220"
CARD = "#101c2d"
TEXT = "#d8eeff"
MUTED = "#9cb6d4"
ACCENT = "#00e5ff"
MAGENTA = "#cc00ff"
GOLD = "#ffbd2e"

STYLE = """
QPushButton#fileDropZone { border: 2px dashed #146577; background: #0b3546; padding: 10px; }
QMainWindow, QWidget#workspace { background: #06070f; }
QWidget { color: #d8eeff; }
QMenuBar { background: #06070f; color: #9cb6d4; padding: 2px 8px; }
QMenuBar::item:selected, QMenu::item:selected { background: #29384a; border-radius: 4px; }
QMenu { background: #101c2d; border: 1px solid #35445a; padding: 6px; }
QMenu::item { padding: 7px 24px 7px 12px; }
QToolBar { background: #0b1220; border: none; border-bottom: 1px solid #146577;
           spacing: 5px; padding: 10px 14px; }
QToolBar::separator { background: #344155; width: 1px; margin: 6px 9px; }
QToolBar QToolButton { background: transparent; border: 1px solid transparent;
                      border-radius: 6px; padding: 7px 9px; color: #b7d6ef; }
QToolBar QToolButton:hover { background: #253246; color: #ffffff; }
QToolBar QToolButton#openImageButton { color: #00e5ff; border: 1px solid #146577; }
QWidget#sidebar, QWidget#processPanel { background: #0b1220; }
QLabel { background: transparent; }
QLabel[role="eyebrow"] { color: #9cb6d4; font-size: 9pt; font-weight: 700; letter-spacing: 2px; }
QLabel[role="heading"] { color: #d8eeff; font-size: 18pt; font-weight: 650; }
QLabel[role="section"] { color: #d8eeff; font-size: 12pt; font-weight: 650; }
QLabel[role="muted"] { color: #9cb6d4; font-size: 10pt; }
QLabel#brand { color: #00e5ff; font-size: 12pt; font-weight: 750; letter-spacing: 2px; padding-right: 10px; }
QLabel#inputName { color: #9cb6d4; padding: 3px 0px; }
QLabel#versionCount { color: #00e5ff; background: #0b3546; border-radius: 9px; padding: 3px 8px; }
QLabel#inspector { color: #9cb6d4; background: #080e19; border: 1px solid #293649;
                    border-radius: 8px; padding: 12px; font-size: 10pt; }
QLabel#status { color: #9cb6d4; font-size: 10pt; padding: 9px 2px; }
QWidget#previewCard { background: #0b1220; border: 1px solid #2d3b4e; border-radius: 11px; }
QLabel#badgeA { color: #00e5ff; background: #0b3546; border-radius: 6px; padding: 4px 8px; font-weight: 700; }
QLabel#badgeB { color: #ed9dff; background: #30143f; border-radius: 6px; padding: 4px 8px; font-weight: 700; }
QLabel[role="paneTitle"] { color: #d8eeff; font-weight: 600; font-size: 11pt; }
QLabel[role="paneMeta"] { color: #9cb6d4; font-size: 10pt; }
QGraphicsView { border: none; background: #080b12; }
QTreeWidget { background: transparent; border: none; outline: none; font-size: 11pt; }
QTreeWidget::item { padding: 6px 4px; margin: 1px 0px; border-radius: 5px; }
QTreeWidget::item:hover { background: #223044; }
QTreeWidget::item:selected { background: #0b3546; color: #8df8ff; }
QListWidget#fileBrowser::item { padding: 5px 2px; border-radius: 5px; }
QListWidget#fileBrowser::item:selected { background: #0b3546; color: #8df8ff; }
QListWidget { background: transparent; border: none; outline: none; padding: 0px; }
QGroupBox { background: #101c2d; border: 1px solid #2c3a4e; border-radius: 8px;
            margin-top: 15px; padding: 14px 10px 10px 10px; }
QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top left;
                  left: 12px; color: #9fb1c9; padding: 0px 5px; font-weight: 600; }
QPushButton, QToolButton { font-size: 12pt; background: #263347; border: 1px solid #36465e;
    border-radius: 6px; padding: 8px 11px; color: #d8eeff; font-weight: 550; }
QPushButton:hover, QToolButton:hover { background: #31425a; border-color: #536984; }
QPushButton:pressed, QToolButton:pressed { background: #1c293a; }
QPushButton:focus, QToolButton:focus { border-color: #00e5ff; }
QPushButton:disabled, QToolButton:disabled { color: #556780; background: #1c2532; border-color: #293447; }
QPushButton[tone="primary"], QToolButton#saveButton { background: #00e5ff; color: #04131e;
    border-color: #00e5ff; font-weight: 700; padding: 10px; }
QPushButton[tone="primary"]:hover, QToolButton#saveButton:hover { background: #8df8ff; border-color: #8df8ff; }
QPushButton[tone="primary"]:disabled { background: #164351; color: #8aaeba; border-color: #164351; }
QPushButton[tone="choice"] { background: #0b3546; color: #8df8ff; border-color: #146577; }
QPushButton[tone="choice"]:disabled { background: #152433; color: #6d829c; border-color: #293b50; }
QPushButton[tone="choice"]:hover { background: #104859; border-color: #00e5ff; }
QPushButton[tone="quiet"], QToolButton[tone="quiet"] { background: transparent; border-color: transparent;
    color: #9cb6d4; font-weight: 400; padding: 6px 8px; }
QPushButton[tone="quiet"]:hover, QToolButton[tone="quiet"]:hover { background: #253246; color: #d8eeff; }
QPushButton[tone="quiet"]:disabled { color: #47576e; }
QToolButton#saveButton::menu-button { border-left: 1px solid #087d95; width: 25px; }
QToolButton#saveButton { padding-right: 30px; }
QCheckBox { font-size: 12pt; spacing: 8px; color: #b7d6ef; padding: 3px 0px; }
QTableView::indicator, QCheckBox::indicator { width: 20px; height: 20px; border: 1px solid #4a5e78;
                      border-radius: 4px; background: #080e19; }
QTableView::indicator:checked, QCheckBox::indicator:checked { background: #00e5ff; border: 1px solid #8df8ff; image: url("CHECK_IMAGE"); }
QCheckBox::indicator:hover { border-color: #00e5ff; }
QComboBox, QSpinBox, QDoubleSpinBox { background: #080e19; color: #d8eeff; border: 1px solid #35465f;
    border-radius: 5px; padding: 6px 8px; min-height: 18px; selection-background-color: #16546a; }
QComboBox { padding-right: 24px; }
QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover { border-color: #617b99; }
QComboBox QAbstractItemView { background: #101c2d; color: #d8eeff; selection-background-color: #13465c; }
QProgressBar { background: #263144; border: none; border-radius: 3px; min-height: 5px; max-height: 5px; }
QProgressBar#processingProgress, QProgressBar#downloadProgress { min-height: 24px; max-height: 24px; color: #e9f5ff;
    text-align: center; border: 1px solid #35465f; border-radius: 5px; }
QProgressBar#processingProgress::chunk { border-radius: 4px; background: #23536c; }
QSlider::groove:horizontal { height: 6px; background: #263144; border-radius: 3px; }
QSlider::sub-page:horizontal { background: #58cfff; border-radius: 3px; }
QSlider::handle:horizontal { background: #d8eeff; border: 2px solid #58cfff;
    width: 14px; margin: -6px 0; border-radius: 8px; }
QSlider::handle:horizontal:hover, QSlider::handle:horizontal:focus { background: #58cfff; }
QProgressBar::chunk { background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
    stop:0 #00e5ff, stop:1 #cc00ff); border-radius: 3px; }
QSplitter::handle { background: #06070f; width: 5px; height: 5px; }
QSplitter::handle:hover { background: #146577; }
QScrollArea { border: none; background: transparent; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 2px; }
QScrollBar::handle:vertical { background: #35465b; min-height: 28px; border-radius: 3px; }
QScrollBar::handle:vertical:hover { background: #536d87; }
QScrollBar:horizontal { background: transparent; height: 8px; margin: 2px; }
QScrollBar::handle:horizontal { background: #35465b; min-width: 28px; border-radius: 3px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0px; height: 0px; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }

/* Cipherfall studio: cyan creation, magenta comparison, gold output. */
QToolBar { background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
    stop:0 #0b3041, stop:0.55 #11182e, stop:1 #311c42);
    border-top: 2px solid #1d6e86; border-bottom: 1px solid #71408b; }
QLabel#studioBadge { color: #efb7ff; background: #3c2052; border: 1px solid #794496;
    border-radius: 8px; padding: 4px 8px; font-size: 8pt; font-weight: 700; letter-spacing: 1px; }
QWidget#sidebar { background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
    stop:0 #0c2533, stop:0.5 #0b1828, stop:1 #13172d); border-right: 1px solid #20536b; }
QWidget#processPanel { background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
    stop:0 #261932, stop:0.5 #131b30, stop:1 #122332); border-left: 1px solid #543265; }
QLabel[role="eyebrow"] { color: #62e9ff; }
QWidget#processPanel QLabel[role="eyebrow"] { color: #e1a0ff; }
QWidget#processPanel QLabel[role="eyebrow"][accent="cyan"] { color: #62e9ff; background: #102f3f;
    border-left: 3px solid #00e5ff; padding: 4px 7px; border-radius: 3px; }
QWidget#processPanel QLabel[role="eyebrow"][accent="magenta"] { color: #efb4ff; background: #30203f;
    border-left: 3px solid #d96bff; padding: 4px 7px; border-radius: 3px; }
QWidget#processPanel QLabel[role="eyebrow"][accent="gold"] { color: #ffda82; background: #332c25;
    border-left: 3px solid #ffbd2e; padding: 4px 7px; border-radius: 3px; }
QGroupBox { background: #121f34; border-color: #4b3c66; }
QGroupBox::title { color: #e3b9ff; }
QGroupBox#outputSettings { background: #112b3b; border-color: #28677d; }
QGroupBox#outputSettings::title { color: #7ceaff; }
QWidget#previewCard[side="a"] { border: 1px solid #266d83; border-top: 3px solid #00d4ed;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #102b3a, stop:0.3 #0b1220); }
QWidget#previewCard[side="b"] { border: 1px solid #714183; border-top: 3px solid #cc6aef;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #2d1c3b, stop:0.3 #0b1220); }
QPushButton[tone="choice"][side="b"] { color: #f1c1ff; background: #352044; border-color: #9650b1; }
QPushButton[tone="choice"][side="b"]:hover { background: #502961; border-color: #e0a1ff; }
QPushButton[tone="choice"][side="b"]:disabled { color: #94809e; background: #251e30; border-color: #4e365e; }
QPushButton[tone="primary"] { background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
    stop:0 #59edff, stop:0.5 #00d9f4, stop:1 #41a7ff); border-color: #75edff; }
QPushButton#batchGenerate { background: #352044; color: #f0beff; border-color: #805098; }
QPushButton#batchGenerate:hover { background: #4b2b5e; border-color: #d78bff; }
QPushButton#batchGenerate:disabled { background: #241c31; color: #9783ab; border-color: #4a355d; }
QToolButton#saveButton { background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
    stop:0 #ffe391, stop:0.5 #ffc54d, stop:1 #ffad57); color: #30200d; border-color: #ffda7c; }
QToolButton#saveButton:hover { background: #ffe5a5; border-color: #fff0c5; }
QToolButton#saveButton::menu-button { border-left-color: #c48730; }
QPushButton#chooseOutput { color: #efb9ff; background: #30203f; border-color: #86509a; }
QPushButton#chooseOutput:hover { background: #4b2b5c; border-color: #d397ef; }
QPushButton#favoriteButton { color: #ffcf64; background: #362c22; border-color: #7d6235; }
QPushButton#fileDropZone { background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
    stop:0 #123e50, stop:1 #17304a); border-color: #42bdd5; color: #b0f3ff; }
QCheckBox[accent="magenta"]::indicator:checked { background: #d58bfa; border-color: #f0bfff; }
QCheckBox[accent="gold"]::indicator:checked { background: #ffcf67; border-color: #ffe5a4; }
QSlider::sub-page:horizontal { background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
    stop:0 #00e5ff, stop:1 #d397ef); }
QProgressBar#processingProgress { border-color: #606185; background: #17263c; }
QProgressBar#processingProgress::chunk { background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
    stop:0 #115f74, stop:1 #60427e); }
QStatusBar { background: #111c30; color: #b5d8ee; border-top: 1px solid #265267; }

QToolTip { background: #263347; color: #d8eeff; border: 1px solid #526b86; padding: 6px; }
"""


def logo():
    return QIcon(str(Path(__file__).with_name("assets") / "icon.png"))


def apply(window):
    app = QApplication.instance()
    app.setStyle("Fusion")
    available = set(QFontDatabase.families())
    family = next(
        (
            name
            for name in ("Inter", "Segoe UI", "SF Pro Text", "Noto Sans", "DejaVu Sans")
            if name in available
        ),
        app.font().family(),
    )
    app.setFont(QFont(family, 11))
    palette = QPalette()
    for role, color in [
        (QPalette.ColorRole.Window, PANEL),
        (QPalette.ColorRole.WindowText, TEXT),
        (QPalette.ColorRole.Base, BACKGROUND),
        (QPalette.ColorRole.AlternateBase, CARD),
        (QPalette.ColorRole.Text, TEXT),
        (QPalette.ColorRole.Button, CARD),
        (QPalette.ColorRole.ButtonText, TEXT),
        (QPalette.ColorRole.Highlight, "#16546a"),
        (QPalette.ColorRole.HighlightedText, TEXT),
        (QPalette.ColorRole.ToolTipBase, CARD),
        (QPalette.ColorRole.ToolTipText, TEXT),
    ]:
        palette.setColor(role, QColor(color))
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor("#596c86"))
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor("#596c86"))
    app.setPalette(palette)
    asset = (Path(__file__).with_name("assets") / "check.svg").as_posix()
    window.setStyleSheet(STYLE.replace("CHECK_IMAGE", asset))
    app.setWindowIcon(logo())
    app.setDesktopFileName("org.cipherfall.pixel-forge")
    window.setWindowIcon(logo())


class VariantDelegate(QStyledItemDelegate):
    """Consistent thumbnail cards rather than differently sized native list icons."""

    def sizeHint(self, option, index):
        return QSize(164, 184)

    def paint(self, painter, option, index):
        painter.save()
        rect = QRectF(option.rect.adjusted(4, 4, -4, -4))
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QColor(ACCENT if selected else "#40536d" if hovered else "#2b394d"))
        painter.setBrush(QColor("#0b3546" if selected else "#223044" if hovered else CARD))
        painter.drawRoundedRect(rect, 9, 9)
        icon = index.data(Qt.ItemDataRole.DecorationRole)
        if icon:
            bounds = QRectF(rect.x() + 10, rect.y() + 10, rect.width() - 20, 122)
            icon.paint(painter, bounds.toRect(), Qt.AlignmentFlag.AlignCenter)
        lines = (index.data(Qt.ItemDataRole.DisplayRole) or "").split("\n")
        font = QFont(option.font)
        font.setPointSizeF(10)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor(GOLD if lines[0].startswith("★") else TEXT))
        label = painter.fontMetrics().elidedText(
            lines[0], Qt.TextElideMode.ElideRight, int(rect.width() - 18)
        )
        painter.drawText(
            QRectF(rect.x() + 9, rect.bottom() - 42, rect.width() - 18, 19),
            Qt.AlignmentFlag.AlignLeft,
            label,
        )
        font.setPointSizeF(9)
        font.setWeight(QFont.Weight.Normal)
        painter.setFont(font)
        painter.setPen(QColor(MUTED))
        painter.drawText(
            QRectF(rect.x() + 9, rect.bottom() - 22, rect.width() - 18, 16),
            Qt.AlignmentFlag.AlignLeft,
            lines[1] if len(lines) > 1 else "",
        )
        painter.restore()

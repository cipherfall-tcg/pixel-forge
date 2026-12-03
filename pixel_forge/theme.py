"""Native Qt studio styling; no external fonts or image assets required."""

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtWidgets import QApplication, QStyle, QStyledItemDelegate

BACKGROUND = "#10151d"
PANEL = "#171e29"
CARD = "#1d2735"
TEXT = "#e7eef8"
MUTED = "#8999b0"
ACCENT = "#65dfba"

STYLE = """
QMainWindow, QWidget#workspace { background: #10151d; }
QWidget { color: #e7eef8; }
QMenuBar { background: #10151d; color: #a4b2c5; padding: 2px 8px; }
QMenuBar::item:selected, QMenu::item:selected { background: #29384a; border-radius: 4px; }
QMenu { background: #1d2735; border: 1px solid #35445a; padding: 6px; }
QMenu::item { padding: 7px 24px 7px 12px; }
QToolBar { background: #151c26; border: none; border-bottom: 1px solid #2a3545;
           spacing: 5px; padding: 10px 14px; }
QToolBar::separator { background: #344155; width: 1px; margin: 6px 9px; }
QToolBar QToolButton { background: transparent; border: 1px solid transparent;
                      border-radius: 6px; padding: 7px 9px; color: #b7c6da; }
QToolBar QToolButton:hover { background: #253246; color: #ffffff; }
QToolBar QToolButton#openImageButton { color: #65dfba; border: 1px solid #395a54; }
QWidget#sidebar, QWidget#processPanel { background: #171e29; }
QLabel { background: transparent; }
QLabel[role="eyebrow"] { color: #6c829f; font-size: 9px; font-weight: 700; letter-spacing: 2px; }
QLabel[role="heading"] { color: #eef4fc; font-size: 21px; font-weight: 650; }
QLabel[role="section"] { color: #dce8f7; font-size: 14px; font-weight: 650; }
QLabel[role="muted"] { color: #8999b0; font-size: 11px; }
QLabel#brand { font-size: 14px; font-weight: 750; letter-spacing: 2px; padding-right: 10px; }
QLabel#inputName { color: #a6b7cc; padding: 3px 0px; }
QLabel#versionCount { color: #65dfba; background: #203c39; border-radius: 9px; padding: 3px 8px; }
QLabel#inspector { color: #a0b2ca; background: #111923; border: 1px solid #293649;
                    border-radius: 8px; padding: 12px; font-size: 11px; }
QLabel#status { color: #8398b3; font-size: 11px; padding: 9px 2px; }
QWidget#previewCard { background: #171e29; border: 1px solid #2d3b4e; border-radius: 11px; }
QLabel#badgeA { color: #65dfba; background: #214039; border-radius: 6px; padding: 4px 8px; font-weight: 700; }
QLabel#badgeB { color: #9bbdff; background: #27374f; border-radius: 6px; padding: 4px 8px; font-weight: 700; }
QLabel[role="paneTitle"] { color: #d7e3f3; font-weight: 600; font-size: 12px; }
QLabel[role="paneMeta"] { color: #7c90ad; font-size: 10px; }
QGraphicsView { border: none; background: #0b1017; }
QTreeWidget { background: transparent; border: none; outline: none; font-size: 12px; }
QTreeWidget::item { padding: 6px 4px; margin: 1px 0px; border-radius: 5px; }
QTreeWidget::item:hover { background: #223044; }
QTreeWidget::item:selected { background: #25423f; color: #93f1d2; }
QListWidget { background: transparent; border: none; outline: none; padding: 0px; }
QGroupBox { background: #1a2330; border: 1px solid #2c3a4e; border-radius: 8px;
            margin-top: 15px; padding: 14px 10px 10px 10px; }
QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top left;
                  left: 12px; color: #9fb1c9; padding: 0px 5px; font-weight: 600; }
QPushButton, QToolButton { background: #263347; border: 1px solid #36465e;
    border-radius: 6px; padding: 8px 11px; color: #cddbef; font-weight: 550; }
QPushButton:hover, QToolButton:hover { background: #31425a; border-color: #536984; }
QPushButton:pressed, QToolButton:pressed { background: #1c293a; }
QPushButton:focus, QToolButton:focus { border-color: #65dfba; }
QPushButton:disabled, QToolButton:disabled { color: #556780; background: #1c2532; border-color: #293447; }
QPushButton[tone="primary"], QToolButton#saveButton { background: #65dfba; color: #102b25;
    border-color: #65dfba; font-weight: 700; padding: 10px; }
QPushButton[tone="primary"]:hover, QToolButton#saveButton:hover { background: #8cecca; border-color: #8cecca; }
QPushButton[tone="primary"]:disabled { background: #284d43; color: #668c80; border-color: #284d43; }
QPushButton[tone="choice"] { background: #213b39; color: #90f0d1; border-color: #3e7566; }
QPushButton[tone="choice"]:hover { background: #2a5349; border-color: #65dfba; }
QPushButton[tone="quiet"], QToolButton[tone="quiet"] { background: transparent; border-color: transparent;
    color: #90a3be; font-weight: 400; padding: 6px 8px; }
QPushButton[tone="quiet"]:hover, QToolButton[tone="quiet"]:hover { background: #253246; color: #e7eef8; }
QPushButton[tone="quiet"]:disabled { color: #47576e; }
QToolButton#saveButton::menu-button { border-left: 1px solid #48b696; width: 25px; }
QToolButton#saveButton { padding-right: 30px; }
QCheckBox { spacing: 8px; color: #b0c0d6; padding: 3px 0px; }
QCheckBox::indicator { width: 14px; height: 14px; border: 1px solid #4a5e78;
                      border-radius: 4px; background: #111a26; }
QCheckBox::indicator:checked { background: #65dfba; border: 3px solid #28483e; }
QCheckBox::indicator:hover { border-color: #65dfba; }
QComboBox, QSpinBox, QDoubleSpinBox { background: #111a26; color: #d7e5f5; border: 1px solid #35465f;
    border-radius: 5px; padding: 6px 8px; min-height: 18px; selection-background-color: #365e56; }
QComboBox { padding-right: 24px; }
QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover { border-color: #617b99; }
QComboBox QAbstractItemView { background: #1d2735; color: #dce8f7; selection-background-color: #2e5149; }
QProgressBar { background: #263144; border: none; border-radius: 3px; min-height: 5px; max-height: 5px; }
QProgressBar::chunk { background: #65dfba; border-radius: 3px; }
QSplitter::handle { background: #10151d; width: 5px; height: 5px; }
QSplitter::handle:hover { background: #36524f; }
QScrollArea { border: none; background: transparent; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 2px; }
QScrollBar::handle:vertical { background: #35465b; min-height: 28px; border-radius: 3px; }
QScrollBar::handle:vertical:hover { background: #536d87; }
QScrollBar:horizontal { background: transparent; height: 8px; margin: 2px; }
QScrollBar::handle:horizontal { background: #35465b; min-width: 28px; border-radius: 3px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0px; height: 0px; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QToolTip { background: #263347; color: #e7eef8; border: 1px solid #526b86; padding: 6px; }
"""


def logo():
    pixmap = QPixmap(32, 32)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    for x, y, color in [
        (4, 4, ACCENT),
        (14, 4, ACCENT),
        (4, 14, ACCENT),
        (14, 14, "#376f65"),
        (4, 24, "#376f65"),
        (24, 4, "#376f65"),
    ]:
        painter.fillRect(x, y, 7, 7, QColor(color))
    painter.end()
    return QIcon(pixmap)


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
    app.setFont(QFont(family, 10))
    palette = QPalette()
    for role, color in [
        (QPalette.ColorRole.Window, PANEL),
        (QPalette.ColorRole.WindowText, TEXT),
        (QPalette.ColorRole.Base, BACKGROUND),
        (QPalette.ColorRole.AlternateBase, CARD),
        (QPalette.ColorRole.Text, TEXT),
        (QPalette.ColorRole.Button, CARD),
        (QPalette.ColorRole.ButtonText, TEXT),
        (QPalette.ColorRole.Highlight, "#31594e"),
        (QPalette.ColorRole.HighlightedText, TEXT),
        (QPalette.ColorRole.ToolTipBase, CARD),
        (QPalette.ColorRole.ToolTipText, TEXT),
    ]:
        palette.setColor(role, QColor(color))
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor("#596c86"))
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor("#596c86"))
    app.setPalette(palette)
    window.setStyleSheet(STYLE)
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
        painter.setBrush(QColor("#213b38" if selected else "#223044" if hovered else CARD))
        painter.drawRoundedRect(rect, 9, 9)
        icon = index.data(Qt.ItemDataRole.DecorationRole)
        if icon:
            bounds = QRectF(rect.x() + 10, rect.y() + 10, rect.width() - 20, 122)
            icon.paint(painter, bounds.toRect(), Qt.AlignmentFlag.AlignCenter)
        lines = (index.data(Qt.ItemDataRole.DisplayRole) or "").split("\n")
        font = QFont(option.font)
        font.setPointSizeF(9)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor("#f1c77b" if lines[0].startswith("★") else TEXT))
        label = painter.fontMetrics().elidedText(
            lines[0], Qt.TextElideMode.ElideRight, int(rect.width() - 18)
        )
        painter.drawText(
            QRectF(rect.x() + 9, rect.bottom() - 42, rect.width() - 18, 19),
            Qt.AlignmentFlag.AlignLeft,
            label,
        )
        font.setPointSizeF(8)
        font.setWeight(QFont.Weight.Normal)
        painter.setFont(font)
        painter.setPen(QColor(MUTED))
        painter.drawText(
            QRectF(rect.x() + 9, rect.bottom() - 22, rect.width() - 18, 16),
            Qt.AlignmentFlag.AlignLeft,
            lines[1] if len(lines) > 1 else "",
        )
        painter.restore()

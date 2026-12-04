"""Small desktop controls with clear limits and honest progress feedback."""

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QLinearGradient, QPainter
from PySide6.QtWidgets import QProgressBar


class AnimatedProgressBar(QProgressBar):
    """Completed-job percentage plus a moving activity highlight during a job.

    Conversion libraries do not expose per-pixel progress. The activity animation
    therefore indicates work without inventing a percentage for the current job.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("processingProgress")
        self.setTextVisible(True)
        self.setFormat("Ready · 0%")
        self.setToolTip(
            "Percentage of finished tasks. The moving highlight shows ongoing processing."
        )
        self.phase = 0.0
        self.timer = QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self.advance)

    def set_active(self, active):
        if active:
            self.setFormat("%p% · %v / %m tasks finished")
            self.timer.start()
        else:
            self.timer.stop()
        self.update()

    def advance(self):
        self.phase = (self.phase + 0.018) % 1.0
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.timer.isActive():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width = self.width() * 0.32
        left = (self.width() + width) * self.phase - width
        glow = QLinearGradient(left, 0, left + width, 0)
        glow.setColorAt(0, QColor(88, 207, 255, 0))
        glow.setColorAt(0.5, QColor(88, 207, 255, 240))
        glow.setColorAt(1, QColor(88, 207, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawRoundedRect(QRectF(left, self.height() - 4, width, 3), 1.5, 1.5)
